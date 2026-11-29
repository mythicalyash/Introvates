"""Startup workbook loader, frozen-baseline registry, and domain snapshot cache."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import datetime as dt
import hashlib
import json
import logging
import os
from pathlib import Path
import re
import tempfile
from threading import RLock
import time
from typing import Any, Literal

from engine.analytics import (
    AnalyticsAssumptions,
    ProcessAnalytics,
    analyze_traces,
)
from engine.conformance import (
    BaselineStats,
    CaseConformance,
    ConformanceAssumptions,
    apply_baseline,
    fit_baseline,
)
from engine.copilot import answer_copilot_question
from engine.ml_autoencoder import (
    SequenceAutoencoderArtifact,
    SequenceAutoencoderConfig,
    compute_ml_agreement_report,
    fit_sequence_autoencoder,
    score_traces_with_frozen_ae,
)
from ml_artifacts import load_ml_artifact, save_ml_artifact
from engine.optimize import OptimizationAssumptions
from engine.reconstruct import CaseTrace, reconstruct_log
from engine.sop_evolution import (
    AdoptedDesireRoute,
    RejectedGuardrail,
    apply_sop_adoption_overlay,
    compute_sop_diff_payload,
    conformance_class_counts,
    detect_desire_path_candidates,
    render_sop_changelog_markdown,
)
from engine.views import (
    ViewAssumptions,
    compute_radar_baseline_scores,
    compute_unseen_batch_view,
    extract_case_attributes_map,
    extract_known_activities,
)
from app.unseen_store import (
    delete_unseen_run_file,
    deserialize_ingestion_result,
    enforce_unseen_retention_limit,
    load_unseen_run_records,
    normalize_unseen_ids,
    resolve_default_unseen_dir,
    resolve_max_unseen_runs,
    save_unseen_run_json,
    serialize_ingestion_result,
)
from ingest import IngestionResult, SchemaDetectionError, ingest_file
from profile import DomainProfile, infer_missing_profile_fields, load_domain_profile

_MODULE_ROOT = Path(os.path.abspath(__file__))
DEFAULT_DATA_DIR = _MODULE_ROOT.parents[2] / "data"
DEFAULT_ML_ARTIFACT_DIR = _MODULE_ROOT.parents[1] / "artifacts" / "ml"
logger = logging.getLogger("innovedam.registry")


def resolve_default_data_dir() -> Path:
    """Resolve workbook directory from INNOVEDAM_DATA_DIR env var or workspace default."""
    env_dir = os.environ.get("INNOVEDAM_DATA_DIR", "").strip()
    return Path(env_dir) if env_dir else DEFAULT_DATA_DIR


def resolve_default_ml_dir() -> Path:
    """Resolve ML artifact cache directory from INNOVEDAM_ML_ARTIFACT_DIR env var or default."""
    env_dir = os.environ.get("INNOVEDAM_ML_ARTIFACT_DIR", "").strip()
    return Path(env_dir) if env_dir else DEFAULT_ML_ARTIFACT_DIR


def _default_ml_flag() -> bool:
    """Resolve ML feature flag from INNOVEDAM_ENABLE_ML_SECOND_OPINION env var (default enabled)."""
    raw = os.environ.get("INNOVEDAM_ENABLE_ML_SECOND_OPINION", "1").strip().lower()
    return raw not in {"0", "false", "no", "off"}


class DomainNotFoundError(LookupError):
    """Raised when a domain query is missing or unknown in the registry."""

    def __init__(self, domain: str | None, available_domains: list[str]) -> None:
        self.domain = domain
        self.available_domains = list(available_domains)
        msg = (
            "Query parameter 'domain' is required."
            if domain is None
            else f"Domain '{domain}' not found. Available domains: {', '.join(available_domains)}"
        )
        super().__init__(msg)


class CaseNotFoundError(LookupError):
    """Raised when a queried case identifier does not exist inside the selected domain."""

    def __init__(self, domain: str, case_id: str) -> None:
        self.domain = domain
        self.case_id = case_id
        super().__init__(f"Case '{case_id}' was not found in domain '{domain}'.")


class InvalidAssumptionsError(ValueError):
    """Raised when user-supplied assumptions violate domain vocabulary or value rules."""

    def __init__(
        self,
        message: str,
        *,
        unknown_activities: list[str] | None = None,
        valid_activities: list[str] | None = None,
    ) -> None:
        super().__init__(message)
        self.unknown_activities = unknown_activities or []
        self.valid_activities = valid_activities or []


class DataQualityError(ValueError):
    """Raised when ingested events fail data-quality checks, exposing QualitySummary."""

    def __init__(self, message: str, *, quality_summary: dict[str, Any]) -> None:
        super().__init__(message)
        self.quality_summary = quality_summary


def _utc_now_iso() -> str:
    """Return canonical ISO-8601 UTC timestamp (respecting optional deterministic override)."""
    fixed = os.environ.get("INNOVEDAM_DETERMINISTIC_TIMESTAMP", "").strip()
    if fixed:
        return fixed
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()


def _compute_analysis_id(
    domain_id: str,
    sop_digest: str | None,
    fitted_at_utc: str,
    assumptions: ViewAssumptions,
) -> str:
    """Compute deterministic SHA-256 analysis digest from domain, baseline, and assumptions."""
    canonical = json.dumps(
        {
            "domain_id": domain_id,
            "sop_digest": sop_digest,
            "fitted_at_utc": fitted_at_utc,
            "assumptions": assumptions.to_dict(),
        },
        sort_keys=True,
        ensure_ascii=False,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]


def _format_domain_display_name(domain_id: str) -> str:
    """Derive a clean readable dataset label dynamically from any domain_id."""
    stripped = re.sub(r"^PS\d+_\d+_", "", domain_id, flags=re.IGNORECASE)
    return re.sub(r"[_-]+", " ", stripped).strip() or domain_id


def _format_unseen_label(parent_domain: str, n_cases: int) -> str:
    """Build standard catalog label '<Domain> unseen run, <N> cases'."""
    return f"{_format_domain_display_name(parent_domain)} unseen run, {n_cases} cases"


def _baseline_version(baseline: BaselineStats) -> str:
    """Format stable baseline version identifier from schema version and SOP digest."""
    short_digest = (baseline.sop_digest or "none")[:12]
    return f"{baseline.schema_version}:{short_digest}"


@dataclass(frozen=True)
class DomainSnapshot:
    """Immutable cached analysis bundle for one public or unseen domain."""

    domain_id: str
    source_file: str
    profile: DomainProfile
    ingestion: IngestionResult
    traces: list[CaseTrace]
    case_attrs_map: dict[str, dict[str, Any]]
    known_activities: list[str]
    frozen_baseline: BaselineStats
    assumptions: ViewAssumptions
    conformances: list[CaseConformance]
    analytics: ProcessAnalytics
    analysis_id: str
    generated_at: str
    baseline_version: str
    label: str = ""
    is_unseen: bool = False
    parent_domain: str | None = None
    run_id: str | None = None
    created_at: str | None = None
    created_seq: int = 0
    parent_radar_baseline: dict[str, dict[str, Any]] | None = None

    def make_meta(self) -> dict[str, Any]:
        """Construct the standard ResponseMeta dict for this domain snapshot."""
        return {
            "domain": self.domain_id,
            "analysis_id": self.analysis_id,
            "generated_at": self.generated_at,
            "baseline_version": self.baseline_version,
            "n_cases": self.analytics.n_total_cases,
            "assumptions_used": self.assumptions.to_dict(),
        }


def _evaluate_with_frozen_baseline(
    *,
    domain_id: str,
    profile: DomainProfile,
    ingestion: IngestionResult,
    traces: list[CaseTrace],
    frozen_baseline: BaselineStats,
    assumptions: ViewAssumptions,
    mode: Literal["fit", "apply"] = "fit",
) -> tuple[list[CaseConformance], ProcessAnalytics, str]:
    """Run apply_baseline + analyze_traces without mutating frozen_baseline."""
    conf_cfg = ConformanceAssumptions(
        approval_activities=list(assumptions.approval_activities),
        allow_missing_approval_activities=assumptions.allow_missing_approval_activities,
        wait_delay_percentile=assumptions.wait_delay_percentile,
        min_transition_samples=assumptions.min_transition_samples,
        baseline_median_scope=assumptions.baseline_median_scope,
    )
    an_cfg = AnalyticsAssumptions(
        min_variant_share=assumptions.min_variant_share,
        min_transition_samples=assumptions.min_transition_samples,
    )
    conformances = apply_baseline(
        traces,
        frozen_baseline,
        profile,
        cases=ingestion.cases,
        assumptions=conf_cfg,
    )
    analytics = analyze_traces(
        traces,
        conformances,
        frozen_baseline,
        profile,
        events_df=ingestion.events,
        mode=mode,
        analytics_assumptions=an_cfg,
    )
    analysis_id = _compute_analysis_id(
        domain_id,
        profile.sop_digest,
        frozen_baseline.fitted_at_utc,
        assumptions,
    )
    return conformances, analytics, analysis_id


class DomainRegistry:
    """In-memory registry holding cached domain snapshots keyed by domain_id."""

    def __init__(
        self,
        data_dir: Path | None = None,
        *,
        enable_ml: bool | None = None,
        ml_artifact_dir: Path | None = None,
        unseen_dir: Path | None = None,
        max_unseen_runs: int | None = None,
    ) -> None:
        self._data_dir = Path(data_dir) if data_dir is not None else resolve_default_data_dir()
        self._ml_artifact_dir = (
            Path(ml_artifact_dir) if ml_artifact_dir is not None else resolve_default_ml_dir()
        )
        if unseen_dir is not None:
            self._unseen_dir = Path(unseen_dir)
        elif ml_artifact_dir is not None:
            self._unseen_dir = Path(ml_artifact_dir).parent / "unseen"
        else:
            self._unseen_dir = resolve_default_unseen_dir()
        self._max_unseen_runs = resolve_max_unseen_runs(max_unseen_runs)
        self._enable_ml = _default_ml_flag() if enable_ml is None else bool(enable_ml)
        self._lock = RLock()
        self._snapshots: dict[str, DomainSnapshot] = {}
        self._sop_state: dict[str, dict[str, Any]] = {}
        self._latest_unseen: dict[str, dict[str, Any]] = {}
        self._ml_artifacts: dict[str, SequenceAutoencoderArtifact] = {}
        self._ml_loaded_scores: dict[str, list[dict[str, Any]]] = {}
        self._ml_unseen_scores: dict[str, list[dict[str, Any]]] = {}
        self._next_unseen_seq: int = 1

    @property
    def ml_enabled(self) -> bool:
        return self._enable_ml

    @property
    def data_dir(self) -> Path:
        """Configured workbook directory path."""
        return self._data_dir

    def load_all(self) -> None:
        """Scan data_dir for workbooks, fit baselines once, and cache all domains."""
        workbooks = sorted(
            p for p in self._data_dir.glob("*.xlsx") if p.is_file() and not p.name.startswith("~$")
        )
        if not workbooks:
            raise FileNotFoundError(f"No .xlsx workbooks found in {self._data_dir}")

        loaded: dict[str, DomainSnapshot] = {}
        startup_ts = _utc_now_iso()

        for wb_path in workbooks:
            ing = ingest_file(wb_path)
            if ing.quality.counts.get("events", 0) == 0 or len(ing.events) == 0:
                raise DataQualityError(
                    f"Workbook '{wb_path.name}' produced zero valid events during ingestion.",
                    quality_summary=ing.quality.to_dict(),
                )
            raw_prof = ing.profile if ing.profile is not None else load_domain_profile(wb_path)
            prof = infer_missing_profile_fields(raw_prof, wb_path)
            domain_id = prof.domain_id or wb_path.stem
            traces = reconstruct_log(ing.events, prof, cases=ing.cases)
            frozen_bl = fit_baseline(traces, prof, fitted_at_utc=startup_ts)
            default_assumptions = ViewAssumptions()
            conformances, analytics, analysis_id = _evaluate_with_frozen_baseline(
                domain_id=domain_id,
                profile=prof,
                ingestion=ing,
                traces=traces,
                frozen_baseline=frozen_bl,
                assumptions=default_assumptions,
            )
            parent_radar = compute_radar_baseline_scores(
                traces,
                conformances,
                frozen_bl,
                events_df=ing.events,
            )
            loaded[domain_id] = DomainSnapshot(
                domain_id=domain_id,
                source_file=wb_path.name,
                profile=prof,
                ingestion=ing,
                traces=traces,
                case_attrs_map=extract_case_attributes_map(ing.cases, traces),
                known_activities=extract_known_activities(prof, traces),
                frozen_baseline=frozen_bl,
                assumptions=default_assumptions,
                conformances=conformances,
                analytics=analytics,
                analysis_id=analysis_id,
                generated_at=startup_ts,
                baseline_version=_baseline_version(frozen_bl),
                label=_format_domain_display_name(domain_id),
                is_unseen=False,
                parent_domain=None,
                run_id=None,
                created_at=startup_ts,
                parent_radar_baseline=parent_radar,
            )

        with self._lock:
            self._snapshots = {k: loaded[k] for k in sorted(loaded.keys())}
            self._sop_state = {}
            self._latest_unseen = {}
            self._ml_artifacts = {}
            self._ml_loaded_scores = {}
            self._ml_unseen_scores = {}
            for k, snap_item in self._snapshots.items():
                c_counts = conformance_class_counts(snap_item.conformances)
                v1_changelog = render_sop_changelog_markdown(
                    domain_id=k,
                    version=snap_item.profile.profile_version,
                    parent_version=None,
                    action="baseline",
                    timestamp_utc=startup_ts,
                    summary_text="Initial immutable SOP loaded from workbook rules.",
                    after_counts=c_counts,
                )
                self._sop_state[k] = {
                    "base_profile": snap_item.profile,
                    "active_version": snap_item.profile.profile_version,
                    "next_seq": 2,
                    "adopted_routes": [],
                    "guardrails": [],
                    "versions": [
                        {
                            "version": snap_item.profile.profile_version,
                            "parent_version": None,
                            "action": "baseline",
                            "created_at_utc": startup_ts,
                            "author": "system",
                            "reason": "Workbook baseline SOP",
                            "adopted_routes": [],
                            "guardrails": [],
                            "overlay_json": {
                                "version": snap_item.profile.profile_version,
                                "parent_version": None,
                                "adopted_routes": [],
                                "guardrails": [],
                            },
                            "changelog_md": v1_changelog,
                            "loaded_conformance_counts": c_counts,
                            "unseen_conformance_counts": None,
                            "combined_conformance_counts": c_counts,
                        }
                    ],
                }
                if self._enable_ml:
                    art_path = self._ml_artifact_dir / k / "ae_v1.json"
                    cfg = SequenceAutoencoderConfig()
                    loaded_art: SequenceAutoencoderArtifact | None = None
                    if art_path.exists():
                        try:
                            cand_art = load_ml_artifact(art_path)
                            if (
                                cand_art.config == cfg
                                and cand_art.training_summary.get("n_total_public_cases")
                                == len(snap_item.traces)
                            ):
                                loaded_art = cand_art
                        except Exception as exc:
                            logger.warning(
                                "Corrupt/incompatible ML artifact cache at %s (%s); refitting cleanly",
                                art_path,
                                type(exc).__name__,
                            )
                            loaded_art = None
                    if loaded_art is None:
                        loaded_art, ml_sc = fit_sequence_autoencoder(
                            snap_item.traces,
                            snap_item.conformances,
                            domain_id=k,
                            fitted_at_utc=startup_ts,
                            config=cfg,
                        )
                        save_ml_artifact(loaded_art, art_path)
                        logger.info(
                            "Fitted ML autoencoder domain=%s train_s=%.2f threshold=%.6f",
                            k,
                            loaded_art.training_summary.get("train_seconds_cpu", 0.0),
                            loaded_art.frozen_threshold,
                        )
                    else:
                        ml_sc = score_traces_with_frozen_ae(loaded_art, snap_item.traces)
                        logger.info("Loaded cached ML autoencoder domain=%s", k)
                    self._ml_artifacts[k] = loaded_art
                    self._ml_loaded_scores[k] = ml_sc

            # Rehydrate persisted unseen runs in strict frozen apply mode across restarts.
            enforce_unseen_retention_limit(self._unseen_dir, self._max_unseen_runs)
            max_seq = 0
            for rec in load_unseen_run_records(self._unseen_dir):
                rec_seq = int(rec.get("created_seq", 0) or 0)
                if rec_seq > max_seq:
                    max_seq = rec_seq
                p_dom = str(rec.get("parent_domain", ""))
                parent_snap = self._snapshots.get(p_dom)
                if parent_snap is None:
                    logger.warning(
                        "Skipping persisted unseen run %s: parent_domain '%s' not loaded",
                        rec.get("domain_id"),
                        p_dom,
                    )
                    continue
                try:
                    ing_re = deserialize_ingestion_result(rec, profile=parent_snap.profile)
                    raw_assump = rec.get("assumptions")
                    assump_obj = (
                        ViewAssumptions(**raw_assump)
                        if isinstance(raw_assump, dict)
                        else parent_snap.assumptions
                    )
                    unseen_snap = self._build_unseen_snapshot(
                        parent_snap=parent_snap,
                        ingestion=ing_re,
                        source_file=str(rec.get("source_file", ing_re.quality.source_file)),
                        run_id=str(rec.get("run_id") or normalize_unseen_ids(str(rec["domain_id"]))[0]),
                        created_at=str(rec.get("created_at") or startup_ts),
                        created_seq=rec_seq,
                        assumptions=assump_obj,
                    )
                    self._snapshots[unseen_snap.domain_id] = unseen_snap
                    self._latest_unseen[parent_snap.domain_id] = {
                        "domain_id": unseen_snap.domain_id,
                        "traces": unseen_snap.traces,
                        "cases": unseen_snap.ingestion.cases,
                        "conformances": unseen_snap.conformances,
                        "filename": unseen_snap.source_file,
                    }
                    if self._enable_ml and parent_snap.domain_id in self._ml_artifacts:
                        ml_scores = score_traces_with_frozen_ae(
                            self._ml_artifacts[parent_snap.domain_id], unseen_snap.traces
                        )
                        self._ml_loaded_scores[unseen_snap.domain_id] = ml_scores
                        self._ml_unseen_scores[parent_snap.domain_id] = ml_scores
                except Exception as exc:
                    logger.warning(
                        "Failed restoring persisted unseen run %s (%s)",
                        rec.get("domain_id"),
                        type(exc).__name__,
                    )
            self._next_unseen_seq = max_seq + 1

    def domain_ids(self) -> list[str]:
        """Return sorted list of loaded domain identifiers."""
        with self._lock:
            return sorted(self._snapshots.keys())

    def list_snapshots(self, domain: str | None = None) -> list[DomainSnapshot]:
        """Return all snapshots sorted by domain_id, or filter to a specific domain."""
        with self._lock:
            if domain is not None:
                snap = self._snapshots.get(domain)
                if snap is None:
                    raise DomainNotFoundError(domain, sorted(self._snapshots.keys()))
                return [snap]
            return [self._snapshots[k] for k in sorted(self._snapshots.keys())]

    def get_snapshot(self, domain: str | None) -> DomainSnapshot:
        """Retrieve a single domain snapshot or raise DomainNotFoundError."""
        with self._lock:
            keys = sorted(self._snapshots.keys())
            if not domain:
                raise DomainNotFoundError(None, keys)
            snap = self._snapshots.get(domain)
            if snap is None:
                raise DomainNotFoundError(domain, keys)
            return snap

    def assemble_global_meta(self, domain_filter: str | None = None) -> dict[str, Any]:
        """Construct ResponseMeta for domain catalog queries."""
        snaps = self.list_snapshots(domain_filter)
        if len(snaps) == 1 and domain_filter is not None:
            return snaps[0].make_meta()
        combined_payload = json.dumps(
            [(s.domain_id, s.analysis_id) for s in snaps],
            ensure_ascii=False,
        )
        agg_id = hashlib.sha256(combined_payload.encode("utf-8")).hexdigest()[:16]
        latest_ts = max((s.generated_at for s in snaps), default=_utc_now_iso())
        return {
            "domain": None,
            "analysis_id": agg_id,
            "generated_at": latest_ts,
            "baseline_version": "multi-domain",
            "n_cases": sum(s.analytics.n_total_cases for s in snaps),
            "assumptions_used": {
                s.domain_id: s.assumptions.to_dict() for s in snaps
            },
        }

    def update_assumptions(
        self,
        domain: str | None,
        updates: dict[str, Any],
        provided_fields: set[str],
    ) -> DomainSnapshot:
        """Apply updated user assumptions while strictly keeping frozen_baseline intact."""
        with self._lock:
            snap = self.get_snapshot(domain)
            curr = snap.assumptions

            known_by_norm = {
                " ".join(a.strip().split()).casefold(): a for a in snap.known_activities
            }

            if "approval_activities" in provided_fields:
                raw_apps = updates.get("approval_activities")
                if raw_apps is None:
                    raise InvalidAssumptionsError(
                        "Field 'approval_activities' cannot be null; pass [] to clear.",
                        valid_activities=snap.known_activities,
                    )
                unknown: list[str] = []
                canonical_apps: list[str] = []
                seen_apps: set[str] = set()
                for act in raw_apps:
                    norm_a = " ".join(str(act).strip().split()).casefold()
                    matched = known_by_norm.get(norm_a)
                    if matched is None:
                        unknown.append(str(act))
                    elif matched not in seen_apps:
                        seen_apps.add(matched)
                        canonical_apps.append(matched)
                if unknown:
                    raise InvalidAssumptionsError(
                        f"Unknown approval_activities for domain '{domain}': {', '.join(unknown)}.",
                        unknown_activities=unknown,
                        valid_activities=snap.known_activities,
                    )
                approval_activities = canonical_apps
            else:
                approval_activities = list(curr.approval_activities)

            for non_null_field in (
                "allow_missing_approval_activities",
                "wait_delay_percentile",
                "min_transition_samples",
                "baseline_median_scope",
                "min_variant_share",
            ):
                if non_null_field in provided_fields and updates.get(non_null_field) is None:
                    raise InvalidAssumptionsError(
                        f"Field '{non_null_field}' cannot be null.",
                        valid_activities=snap.known_activities,
                    )

            new_assumptions = ViewAssumptions(
                approval_activities=approval_activities,
                allow_missing_approval_activities=(
                    bool(updates["allow_missing_approval_activities"])
                    if "allow_missing_approval_activities" in provided_fields
                    else curr.allow_missing_approval_activities
                ),
                wait_delay_percentile=(
                    updates["wait_delay_percentile"]
                    if "wait_delay_percentile" in provided_fields
                    else curr.wait_delay_percentile
                ),
                min_transition_samples=(
                    int(updates["min_transition_samples"])
                    if "min_transition_samples" in provided_fields
                    else curr.min_transition_samples
                ),
                baseline_median_scope=(
                    updates["baseline_median_scope"]
                    if "baseline_median_scope" in provided_fields
                    else curr.baseline_median_scope
                ),
                min_variant_share=(
                    float(updates["min_variant_share"])
                    if "min_variant_share" in provided_fields
                    else curr.min_variant_share
                ),
                hourly_cost_rate=(
                    updates["hourly_cost_rate"]
                    if "hourly_cost_rate" in provided_fields
                    else (
                        updates["cost_rate_per_hour"]
                        if "cost_rate_per_hour" in provided_fields
                        else curr.hourly_cost_rate
                    )
                ),
                cost_rate_per_hour=(
                    updates["cost_rate_per_hour"]
                    if "cost_rate_per_hour" in provided_fields
                    else (
                        updates["hourly_cost_rate"]
                        if "hourly_cost_rate" in provided_fields
                        else curr.cost_rate_per_hour
                    )
                ),
                cases_per_year=(
                    updates["cases_per_year"]
                    if "cases_per_year" in provided_fields
                    else curr.cases_per_year
                ),
                automation_speedup_pct=(
                    float(updates["automation_speedup_pct"])
                    if "automation_speedup_pct" in provided_fields and updates["automation_speedup_pct"] is not None
                    else curr.automation_speedup_pct
                ),
                sla_target_minutes=(
                    updates["sla_target_minutes"]
                    if "sla_target_minutes" in provided_fields
                    else curr.sla_target_minutes
                ),
            )

            conformances, analytics, analysis_id = _evaluate_with_frozen_baseline(
                domain_id=snap.domain_id,
                profile=snap.profile,
                ingestion=snap.ingestion,
                traces=snap.traces,
                frozen_baseline=snap.frozen_baseline,
                assumptions=new_assumptions,
                mode="apply" if snap.is_unseen else "fit",
            )
            updated = DomainSnapshot(
                domain_id=snap.domain_id,
                source_file=snap.source_file,
                profile=snap.profile,
                ingestion=snap.ingestion,
                traces=snap.traces,
                case_attrs_map=snap.case_attrs_map,
                known_activities=snap.known_activities,
                frozen_baseline=snap.frozen_baseline,
                assumptions=new_assumptions,
                conformances=conformances,
                analytics=analytics,
                analysis_id=analysis_id,
                generated_at=_utc_now_iso(),
                baseline_version=snap.baseline_version,
                label=snap.label,
                is_unseen=snap.is_unseen,
                parent_domain=snap.parent_domain,
                run_id=snap.run_id,
                created_at=snap.created_at,
                created_seq=snap.created_seq,
                parent_radar_baseline=snap.parent_radar_baseline,
            )
            self._snapshots[snap.domain_id] = updated
            if updated.is_unseen:
                self._persist_unseen_snapshot(updated)
            return updated

    def _parent_domain_id(self, snap: DomainSnapshot) -> str:
        """Resolve public parent domain_id for SOP overlays and frozen ML artifacts."""
        return snap.parent_domain if (snap.is_unseen and snap.parent_domain) else snap.domain_id

    def _build_unseen_snapshot(
        self,
        *,
        parent_snap: DomainSnapshot,
        ingestion: IngestionResult,
        source_file: str,
        run_id: str,
        created_at: str,
        created_seq: int = 0,
        assumptions: ViewAssumptions,
    ) -> DomainSnapshot:
        """Reconstruct and evaluate an unseen batch strictly in APPLY mode with parent frozen baseline."""
        unseen_domain_id = f"unseen-{run_id}"
        traces = reconstruct_log(ingestion.events, parent_snap.profile, cases=ingestion.cases)
        conformances, analytics, analysis_id = _evaluate_with_frozen_baseline(
            domain_id=unseen_domain_id,
            profile=parent_snap.profile,
            ingestion=ingestion,
            traces=traces,
            frozen_baseline=parent_snap.frozen_baseline,
            assumptions=assumptions,
            mode="apply",
        )
        return DomainSnapshot(
            domain_id=unseen_domain_id,
            source_file=source_file,
            profile=parent_snap.profile,
            ingestion=ingestion,
            traces=traces,
            case_attrs_map=extract_case_attributes_map(ingestion.cases, traces),
            known_activities=extract_known_activities(parent_snap.profile, traces),
            frozen_baseline=parent_snap.frozen_baseline,
            assumptions=assumptions,
            conformances=conformances,
            analytics=analytics,
            analysis_id=analysis_id,
            generated_at=created_at,
            baseline_version=parent_snap.baseline_version,
            label=_format_unseen_label(parent_snap.domain_id, len(traces)),
            is_unseen=True,
            parent_domain=parent_snap.domain_id,
            run_id=run_id,
            created_at=created_at,
            created_seq=created_seq,
            parent_radar_baseline=parent_snap.parent_radar_baseline,
        )

    def _persist_unseen_snapshot(self, unseen_snap: DomainSnapshot) -> None:
        """Persist an unseen snapshot cleanly as JSON to disk."""
        payload = {
            "run_id": unseen_snap.run_id,
            "domain_id": unseen_snap.domain_id,
            "parent_domain": unseen_snap.parent_domain,
            "label": unseen_snap.label,
            "created_at": unseen_snap.created_at,
            "created_seq": unseen_snap.created_seq,
            "source_file": unseen_snap.source_file,
            "n_cases": len(unseen_snap.traces),
            "baseline_version": unseen_snap.baseline_version,
            "is_unseen": True,
            "assumptions": unseen_snap.assumptions.to_dict(),
            **serialize_ingestion_result(unseen_snap.ingestion),
        }
        save_unseen_run_json(self._unseen_dir, payload)

    def run_unseen_batch(
        self,
        domain: str | None,
        *,
        file_bytes: bytes,
        filename: str,
        sheet_name: str | None = None,
        column_mapping: dict[str, str] | None = None,
        source_timezone: str | None = None,
    ) -> dict[str, Any]:
        """Evaluate, register, and persist an unseen .xlsx/.csv batch against the frozen parent baseline."""
        requested_snap = self.get_snapshot(domain)
        snap = self.get_snapshot(self._parent_domain_id(requested_snap))
        raw_name = Path(filename or "upload.csv").name
        suffix = Path(raw_name).suffix.casefold()
        if suffix not in {".xlsx", ".csv"}:
            raise InvalidAssumptionsError(
                f"Unsupported upload suffix {suffix!r}; expected '.xlsx' or '.csv'.",
                valid_activities=snap.known_activities,
            )

        t0 = time.perf_counter()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir) / f"batch{suffix}"
            tmp_path.write_bytes(file_bytes)
            try:
                ing = ingest_file(
                    tmp_path,
                    profile=snap.profile,
                    sheet_name=sheet_name,
                    column_mapping=column_mapping,
                    source_timezone=source_timezone,
                )
            except (SchemaDetectionError, DataQualityError):
                raise
            except Exception as exc:
                raise DataQualityError(
                    f"Unable to parse uploaded file '{raw_name}': {exc}",
                    quality_summary={
                        "source_file": raw_name,
                        "file_format": suffix.lstrip("."),
                        "domain_id": snap.domain_id,
                        "timezone_used": source_timezone or "UTC",
                        "timezone_source": "fallback",
                        "sheet_selected": sheet_name or "",
                        "cases_sheet_selected": None,
                        "resource_sheet_selected": None,
                        "column_mapping": {},
                        "detection_confidence": {},
                        "detection_reasons": {},
                        "tie_break_rule": "N/A",
                        "counts": {"events": 0, "quarantined_rows": 0},
                        "dropped_duplicate_row_refs": [],
                        "quarantined_rows": [],
                        "warnings": [f"Parse error: {exc}"],
                    },
                ) from exc

        if ing.quality.counts.get("events", 0) == 0 or len(ing.events) == 0:
            raise DataQualityError(
                f"Uploaded file '{raw_name}' produced zero valid events.",
                quality_summary=ing.quality.to_dict(),
            )

        file_digest = hashlib.sha256(file_bytes).hexdigest()[:12]
        run_sig = json.dumps(
            {
                "parent_domain": snap.domain_id,
                "baseline_analysis_id": snap.analysis_id,
                "file_digest": file_digest,
                "sheet_name": sheet_name or "",
                "source_timezone": source_timezone or "",
                "column_mapping": column_mapping or {},
            },
            sort_keys=True,
            ensure_ascii=False,
        )
        run_id = hashlib.sha256(run_sig.encode("utf-8")).hexdigest()[:12]
        created_at = _utc_now_iso()

        unseen_snap = self._build_unseen_snapshot(
            parent_snap=snap,
            ingestion=ing,
            source_file=raw_name,
            run_id=run_id,
            created_at=created_at,
            assumptions=snap.assumptions,
        )
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        view_payload = compute_unseen_batch_view(
            unseen_snap.traces,
            unseen_snap.conformances,
            ing.quality.to_dict(),
            snap.frozen_baseline,
            snap.assumptions,
            processing_ms=elapsed_ms,
        )

        # Deterministic digest capturing domain, frozen baseline, assumptions, and uploaded file hash.
        batch_sig = json.dumps(
            {
                "domain_id": snap.domain_id,
                "baseline_analysis_id": snap.analysis_id,
                "file_digest": file_digest,
                "n_cases": len(unseen_snap.traces),
            },
            sort_keys=True,
            ensure_ascii=False,
        )
        batch_analysis_id = hashlib.sha256(batch_sig.encode("utf-8")).hexdigest()[:16]
        meta = snap.make_meta()
        meta["analysis_id"] = batch_analysis_id
        meta["generated_at"] = created_at
        meta["n_cases"] = len(unseen_snap.traces)

        with self._lock:
            seq_num = self._next_unseen_seq
            self._next_unseen_seq += 1
            unseen_snap = DomainSnapshot(
                domain_id=unseen_snap.domain_id,
                source_file=unseen_snap.source_file,
                profile=unseen_snap.profile,
                ingestion=unseen_snap.ingestion,
                traces=unseen_snap.traces,
                case_attrs_map=unseen_snap.case_attrs_map,
                known_activities=unseen_snap.known_activities,
                frozen_baseline=unseen_snap.frozen_baseline,
                assumptions=unseen_snap.assumptions,
                conformances=unseen_snap.conformances,
                analytics=unseen_snap.analytics,
                analysis_id=unseen_snap.analysis_id,
                generated_at=unseen_snap.generated_at,
                baseline_version=unseen_snap.baseline_version,
                label=unseen_snap.label,
                is_unseen=True,
                parent_domain=unseen_snap.parent_domain,
                run_id=unseen_snap.run_id,
                created_at=unseen_snap.created_at,
                created_seq=seq_num,
                parent_radar_baseline=unseen_snap.parent_radar_baseline,
            )
            self._snapshots[unseen_snap.domain_id] = unseen_snap
            self._latest_unseen[snap.domain_id] = {
                "domain_id": unseen_snap.domain_id,
                "traces": unseen_snap.traces,
                "cases": unseen_snap.ingestion.cases,
                "conformances": unseen_snap.conformances,
                "filename": raw_name,
            }
            if self._enable_ml and snap.domain_id in self._ml_artifacts:
                # Apply frozen ML model strictly in eval mode without ever refitting on unseen traces.
                ml_scores = score_traces_with_frozen_ae(
                    self._ml_artifacts[snap.domain_id], unseen_snap.traces
                )
                self._ml_loaded_scores[unseen_snap.domain_id] = ml_scores
                self._ml_unseen_scores[snap.domain_id] = ml_scores

            self._persist_unseen_snapshot(unseen_snap)
            evicted = enforce_unseen_retention_limit(self._unseen_dir, self._max_unseen_runs)
            for ev_did in evicted:
                ev_snap = self._snapshots.pop(ev_did, None)
                self._ml_loaded_scores.pop(ev_did, None)
                if ev_snap is not None and ev_snap.parent_domain:
                    latest = self._latest_unseen.get(ev_snap.parent_domain)
                    if latest is not None and latest.get("domain_id") == ev_did:
                        self._latest_unseen.pop(ev_snap.parent_domain, None)
                        self._ml_unseen_scores.pop(ev_snap.parent_domain, None)

        return {
            "meta": meta,
            "run_id": run_id,
            "domain_id": unseen_snap.domain_id,
            "label": unseen_snap.label,
            "parent_domain": snap.domain_id,
            "created_at": created_at,
            "n_cases": len(unseen_snap.traces),
            "baseline_version": snap.baseline_version,
            "is_unseen": True,
            **view_payload,
        }

    def delete_unseen_run(self, run_id: str) -> dict[str, Any]:
        """Remove a persisted unseen run from memory and disk."""
        norm_run_id, unseen_did = normalize_unseen_ids(run_id)
        with self._lock:
            snap = self._snapshots.get(unseen_did)
            if snap is None or not snap.is_unseen:
                raise DomainNotFoundError(unseen_did, sorted(self._snapshots.keys()))

            self._snapshots.pop(unseen_did, None)
            self._ml_loaded_scores.pop(unseen_did, None)
            if snap.parent_domain:
                latest = self._latest_unseen.get(snap.parent_domain)
                if latest is not None and latest.get("domain_id") == unseen_did:
                    self._latest_unseen.pop(snap.parent_domain, None)
                    self._ml_unseen_scores.pop(snap.parent_domain, None)

            delete_unseen_run_file(self._unseen_dir, unseen_did)
            remaining = sum(1 for s in self._snapshots.values() if s.is_unseen)
            return {
                "deleted": True,
                "run_id": norm_run_id,
                "domain_id": unseen_did,
                "remaining_unseen_runs": remaining,
            }

    def _evaluate_unseen_for_profile(
        self,
        domain_id: str,
        profile: DomainProfile,
        snap: DomainSnapshot,
    ) -> list[CaseConformance] | None:
        unseen = self._latest_unseen.get(domain_id)
        if unseen is None:
            return None
        conf_cfg = ConformanceAssumptions(
            approval_activities=list(snap.assumptions.approval_activities),
            allow_missing_approval_activities=snap.assumptions.allow_missing_approval_activities,
            wait_delay_percentile=snap.assumptions.wait_delay_percentile,
            min_transition_samples=snap.assumptions.min_transition_samples,
            baseline_median_scope=snap.assumptions.baseline_median_scope,
        )
        new_u_confs = apply_baseline(
            unseen["traces"],
            snap.frozen_baseline,
            profile,
            cases=unseen["cases"],
            assumptions=conf_cfg,
        )
        unseen["conformances"] = new_u_confs
        return new_u_confs

    def _combined_pool(
        self,
        domain_id: str,
        scope: str,
    ) -> tuple[DomainSnapshot, list[CaseTrace], list[CaseConformance], list[CaseConformance] | None]:
        snap = self.get_snapshot(domain_id)
        unseen = self._latest_unseen.get(domain_id)
        if scope == "loaded" or unseen is None:
            return snap, list(snap.traces), list(snap.conformances), (
                list(unseen["conformances"]) if unseen is not None else None
            )
        if scope == "unseen":
            return snap, list(unseen["traces"]), list(unseen["conformances"]), list(unseen["conformances"])
        # combined: include all loaded cases + unseen batch cases (deduped by case_id preferring unseen if overlap)
        unseen_cids = {t.case_id for t in unseen["traces"]}
        traces_comb = [t for t in snap.traces if t.case_id not in unseen_cids] + list(unseen["traces"])
        confs_comb = [c for c in snap.conformances if c.case_id not in unseen_cids] + list(
            unseen["conformances"]
        )
        return snap, traces_comb, confs_comb, list(unseen["conformances"])

    def _combined_counts(
        self,
        loaded_confs: list[CaseConformance],
        unseen_confs: list[CaseConformance] | None,
    ) -> tuple[dict[str, int], dict[str, int] | None, dict[str, int]]:
        l_cnt = conformance_class_counts(loaded_confs)
        if unseen_confs is None:
            return l_cnt, None, l_cnt
        u_cnt = conformance_class_counts(unseen_confs)
        comb_cnt = {k: l_cnt[k] + u_cnt[k] for k in l_cnt}
        return l_cnt, u_cnt, comb_cnt

    def _refresh_domain_overlay(
        self,
        domain_id: str,
        adopted_routes: list[AdoptedDesireRoute],
        version_label: str,
    ) -> tuple[DomainSnapshot, list[CaseConformance] | None]:
        snap = self.get_snapshot(domain_id)
        base_id = self._parent_domain_id(snap)
        parent_snap = self.get_snapshot(base_id)
        sop_st = self._sop_state[base_id]
        new_profile = apply_sop_adoption_overlay(
            sop_st["base_profile"],
            adopted_routes,
            version_label=version_label,
        )
        conformances, analytics, analysis_id = _evaluate_with_frozen_baseline(
            domain_id=parent_snap.domain_id,
            profile=new_profile,
            ingestion=parent_snap.ingestion,
            traces=parent_snap.traces,
            frozen_baseline=parent_snap.frozen_baseline,
            assumptions=parent_snap.assumptions,
            mode="fit",
        )
        new_snap = DomainSnapshot(
            domain_id=parent_snap.domain_id,
            source_file=parent_snap.source_file,
            profile=new_profile,
            ingestion=parent_snap.ingestion,
            traces=parent_snap.traces,
            case_attrs_map=parent_snap.case_attrs_map,
            known_activities=extract_known_activities(new_profile, parent_snap.traces),
            frozen_baseline=parent_snap.frozen_baseline,
            assumptions=parent_snap.assumptions,
            conformances=conformances,
            analytics=analytics,
            analysis_id=analysis_id,
            generated_at=_utc_now_iso(),
            baseline_version=parent_snap.baseline_version,
            label=parent_snap.label,
            is_unseen=False,
            parent_domain=None,
            run_id=None,
            created_at=parent_snap.created_at,
            parent_radar_baseline=compute_radar_baseline_scores(
                parent_snap.traces,
                conformances,
                parent_snap.frozen_baseline,
                events_df=parent_snap.ingestion.events,
            ),
        )
        self._snapshots[base_id] = new_snap
        for uid, u_snap in list(self._snapshots.items()):
            if u_snap.is_unseen and u_snap.parent_domain == base_id:
                u_confs, u_analytics, u_aid = _evaluate_with_frozen_baseline(
                    domain_id=uid,
                    profile=new_profile,
                    ingestion=u_snap.ingestion,
                    traces=u_snap.traces,
                    frozen_baseline=new_snap.frozen_baseline,
                    assumptions=u_snap.assumptions,
                    mode="apply",
                )
                self._snapshots[uid] = DomainSnapshot(
                    domain_id=uid,
                    source_file=u_snap.source_file,
                    profile=new_profile,
                    ingestion=u_snap.ingestion,
                    traces=u_snap.traces,
                    case_attrs_map=u_snap.case_attrs_map,
                    known_activities=extract_known_activities(new_profile, u_snap.traces),
                    frozen_baseline=new_snap.frozen_baseline,
                    assumptions=u_snap.assumptions,
                    conformances=u_confs,
                    analytics=u_analytics,
                    analysis_id=u_aid,
                    generated_at=u_snap.generated_at,
                    baseline_version=u_snap.baseline_version,
                    label=u_snap.label,
                    is_unseen=True,
                    parent_domain=base_id,
                    run_id=u_snap.run_id,
                    created_at=u_snap.created_at,
                    created_seq=u_snap.created_seq,
                    parent_radar_baseline=new_snap.parent_radar_baseline,
                )
        unseen_confs = self._evaluate_unseen_for_profile(base_id, new_profile, new_snap)
        return new_snap, unseen_confs

    def get_sop_candidates(
        self,
        domain: str | None,
        *,
        scope: str = "combined",
    ) -> dict[str, Any]:
        """Detect unauthorized-but-compliant faster variants for a domain."""
        with self._lock:
            req_snap = self.get_snapshot(domain)
            base_id = self._parent_domain_id(req_snap)
            eff_scope = "unseen" if req_snap.is_unseen else scope
            if req_snap.is_unseen:
                snap = req_snap
                traces_pool = list(req_snap.traces)
                confs_pool = list(req_snap.conformances)
            else:
                snap, traces_pool, confs_pool, _ = self._combined_pool(base_id, eff_scope)
            sop_st = self._sop_state[base_id]
            result = detect_desire_path_candidates(
                traces_pool,
                confs_pool,
                snap.frozen_baseline,
                snap.profile,
                min_variant_share=snap.assumptions.min_variant_share,
                rejected_guardrails=list(sop_st["guardrails"]),
                optimization_assumptions=extract_optimization_assumptions(snap),
            )
            return {
                "meta": snap.make_meta(),
                "scope": eff_scope,
                "active_sop_version": sop_st["active_version"],
                **result,
            }

    def adopt_sop_candidate(
        self,
        domain: str | None,
        *,
        candidate_id: str,
        reason: str | None = None,
        author: str | None = None,
    ) -> dict[str, Any]:
        """Promote an eligible desire-path candidate into a new SOP v(n+1) overlay."""
        with self._lock:
            req_snap = self.get_snapshot(domain)
            base_id = self._parent_domain_id(req_snap)
            snap, traces_pool, confs_pool, prev_unseen = self._combined_pool(base_id, "combined")
            sop_st = self._sop_state[base_id]
            prev_ver = sop_st["active_version"]

            cands_res = detect_desire_path_candidates(
                traces_pool,
                confs_pool,
                snap.frozen_baseline,
                snap.profile,
                min_variant_share=snap.assumptions.min_variant_share,
                rejected_guardrails=list(sop_st["guardrails"]),
                optimization_assumptions=extract_optimization_assumptions(snap),
            )
            all_eligible = cands_res["candidates"] + cands_res["rejected_candidates"]
            cand = next((c for c in all_eligible if c["candidate_id"] == candidate_id), None)
            if cand is None:
                if any(c["candidate_id"] == candidate_id for c in cands_res["below_threshold_candidates"]):
                    raise InvalidAssumptionsError(
                        f"Candidate '{candidate_id}' is below derived support threshold ({cands_res['min_support_threshold']}).",
                        valid_activities=snap.known_activities,
                    )
                raise InvalidAssumptionsError(
                    f"Candidate '{candidate_id}' not found or ineligible (skipped mandatory controls/rework excluded).",
                    valid_activities=snap.known_activities,
                )

            l_before, u_before, comb_before = self._combined_counts(snap.conformances, prev_unseen)
            seq = sop_st["next_seq"]
            sop_st["next_seq"] = seq + 1
            next_ver = f"v{seq}"
            now_utc = _utc_now_iso()

            new_route = AdoptedDesireRoute(
                candidate_id=candidate_id,
                route_name=f"Desire_Path_{candidate_id}",
                path=list(cand["path"]),
                adopted_in_version=next_ver,
                adopted_at_utc=now_utc,
                n_supporting_cases=int(cand["frequency"]),
                median_minutes_saved=float(cand["median_minutes_saved_per_case"]),
                total_minutes_saved=float(cand["cases_x_minutes_saved"]),
                reason=reason,
                author=author,
                supporting_case_ids=list(cand["evidence"]["all_case_ids"]),
                supporting_event_ids=list(cand["evidence"]["event_ids"]),
            )
            new_adopted = [r for r in sop_st["adopted_routes"] if r.candidate_id != candidate_id]
            new_adopted.append(new_route)
            new_guardrails = [g for g in sop_st["guardrails"] if g.candidate_id != candidate_id]

            sop_st["adopted_routes"] = new_adopted
            sop_st["guardrails"] = new_guardrails
            sop_st["active_version"] = next_ver

            new_snap, unseen_after_confs = self._refresh_domain_overlay(
                snap.domain_id, new_adopted, next_ver
            )
            l_after, u_after, comb_after = self._combined_counts(
                new_snap.conformances, unseen_after_confs
            )
            changelog_md = render_sop_changelog_markdown(
                domain_id=snap.domain_id,
                version=next_ver,
                parent_version=prev_ver,
                action="adopt",
                timestamp_utc=now_utc,
                summary_text=f"Adopted desire path '{candidate_id}' into {next_ver} authorized alternatives.",
                route_path=new_route.path,
                evidence={
                    "sample_size_n": new_route.n_supporting_cases,
                    "median_minutes_saved": new_route.median_minutes_saved,
                    "example_case_ids": new_route.supporting_case_ids,
                    "event_ids": new_route.supporting_event_ids,
                },
                reason=reason,
                author=author,
                before_counts=comb_before,
                after_counts=comb_after,
            )
            overlay_json = {
                "version": next_ver,
                "parent_version": prev_ver,
                "adopted_routes": [asdict(r) for r in new_adopted],
                "guardrails": [asdict(g) for g in new_guardrails],
            }
            sop_st["versions"].append(
                {
                    "version": next_ver,
                    "parent_version": prev_ver,
                    "action": "adopt",
                    "created_at_utc": now_utc,
                    "author": author,
                    "reason": reason,
                    "adopted_routes": list(overlay_json["adopted_routes"]),
                    "guardrails": list(overlay_json["guardrails"]),
                    "overlay_json": overlay_json,
                    "changelog_md": changelog_md,
                    "loaded_conformance_counts": l_after,
                    "unseen_conformance_counts": u_after,
                    "combined_conformance_counts": comb_after,
                }
            )
            return {
                "meta": new_snap.make_meta(),
                "action": "adopt",
                "active_sop_version": next_ver,
                "previous_sop_version": prev_ver,
                "candidate_id": candidate_id,
                "overlay_json": overlay_json,
                "changelog_md": changelog_md,
                "before_conformance_counts": comb_before,
                "after_conformance_counts": comb_after,
                "loaded_before_conformance_counts": l_before,
                "loaded_after_conformance_counts": l_after,
                "unseen_before_conformance_counts": u_before,
                "unseen_after_conformance_counts": u_after,
            }

    def reject_sop_candidate(
        self,
        domain: str | None,
        *,
        candidate_id: str,
        reason: str,
        author: str | None = None,
    ) -> dict[str, Any]:
        """Record a rejection guardrail so the candidate path remains flagged DEVIATING."""
        with self._lock:
            req_snap = self.get_snapshot(domain)
            base_id = self._parent_domain_id(req_snap)
            snap, traces_pool, confs_pool, cur_unseen = self._combined_pool(base_id, "combined")
            sop_st = self._sop_state[base_id]
            cands_res = detect_desire_path_candidates(
                traces_pool,
                confs_pool,
                snap.frozen_baseline,
                snap.profile,
                min_variant_share=snap.assumptions.min_variant_share,
                rejected_guardrails=list(sop_st["guardrails"]),
                optimization_assumptions=extract_optimization_assumptions(snap),
            )
            pool = (
                cands_res["candidates"]
                + cands_res["below_threshold_candidates"]
                + cands_res["rejected_candidates"]
            )
            cand = next((c for c in pool if c["candidate_id"] == candidate_id), None)
            if cand is None:
                raise InvalidAssumptionsError(
                    f"Candidate '{candidate_id}' not found in domain '{snap.domain_id}'.",
                    valid_activities=snap.known_activities,
                )

            now_utc = _utc_now_iso()
            guard = RejectedGuardrail(
                candidate_id=candidate_id,
                path=list(cand["path"]),
                reason=reason,
                rejected_at_utc=now_utc,
                author=author,
                n_supporting_cases=int(cand["frequency"]),
                supporting_case_ids=list(cand["evidence"]["all_case_ids"]),
                supporting_event_ids=list(cand["evidence"]["event_ids"]),
            )
            sop_st["guardrails"] = [
                g for g in sop_st["guardrails"] if g.candidate_id != candidate_id
            ] + [guard]

            l_cnt, u_cnt, comb_cnt = self._combined_counts(snap.conformances, cur_unseen)
            ver_tag = f"{sop_st['active_version']}-guardrail"
            changelog_md = render_sop_changelog_markdown(
                domain_id=snap.domain_id,
                version=ver_tag,
                parent_version=sop_st["active_version"],
                action="reject",
                timestamp_utc=now_utc,
                summary_text=f"Recorded guardrail rejecting desire path '{candidate_id}'; path remains DEVIATING.",
                route_path=guard.path,
                reason=reason,
                author=author,
                before_counts=comb_cnt,
                after_counts=comb_cnt,
            )
            overlay_json = {
                "version": sop_st["active_version"],
                "parent_version": sop_st["active_version"],
                "adopted_routes": [asdict(r) for r in sop_st["adopted_routes"]],
                "guardrails": [asdict(g) for g in sop_st["guardrails"]],
            }
            sop_st["versions"].append(
                {
                    "version": ver_tag,
                    "parent_version": sop_st["active_version"],
                    "action": "reject",
                    "created_at_utc": now_utc,
                    "author": author,
                    "reason": reason,
                    "adopted_routes": list(overlay_json["adopted_routes"]),
                    "guardrails": list(overlay_json["guardrails"]),
                    "overlay_json": overlay_json,
                    "changelog_md": changelog_md,
                    "loaded_conformance_counts": l_cnt,
                    "unseen_conformance_counts": u_cnt,
                    "combined_conformance_counts": comb_cnt,
                }
            )
            return {
                "meta": snap.make_meta(),
                "action": "reject",
                "active_sop_version": sop_st["active_version"],
                "previous_sop_version": sop_st["active_version"],
                "candidate_id": candidate_id,
                "overlay_json": overlay_json,
                "changelog_md": changelog_md,
                "before_conformance_counts": comb_cnt,
                "after_conformance_counts": comb_cnt,
                "loaded_before_conformance_counts": l_cnt,
                "loaded_after_conformance_counts": l_cnt,
                "unseen_before_conformance_counts": u_cnt,
                "unseen_after_conformance_counts": u_cnt,
            }

    def revert_sop_version(
        self,
        domain: str | None,
        *,
        target_version: str | None = None,
        reason: str | None = None,
        author: str | None = None,
    ) -> dict[str, Any]:
        """Revert active SOP overlay back to a previous or specified version cleanly."""
        with self._lock:
            req_snap = self.get_snapshot(domain)
            base_id = self._parent_domain_id(req_snap)
            snap = self.get_snapshot(base_id)
            sop_st = self._sop_state[base_id]
            prev_ver = sop_st["active_version"]
            if prev_ver == "v1" and (target_version is None or target_version == "v1"):
                raise InvalidAssumptionsError(
                    "Domain is already on original baseline SOP 'v1'.",
                    valid_activities=snap.known_activities,
                )

            cur_rec = next(
                (v for v in reversed(sop_st["versions"]) if v["version"] == prev_ver),
                None,
            )
            chosen_target = target_version or (
                cur_rec["parent_version"] if cur_rec and cur_rec["parent_version"] else "v1"
            )
            target_rec = next(
                (v for v in sop_st["versions"] if v["version"] == chosen_target),
                None,
            )
            if target_rec is None:
                raise InvalidAssumptionsError(
                    f"Target SOP version '{chosen_target}' does not exist.",
                    valid_activities=snap.known_activities,
                )

            cur_unseen = self._latest_unseen.get(snap.domain_id)
            prev_unseen_confs = cur_unseen["conformances"] if cur_unseen else None
            l_before, u_before, comb_before = self._combined_counts(
                snap.conformances, prev_unseen_confs
            )

            restored_adopted = [AdoptedDesireRoute(**r) for r in target_rec["adopted_routes"]]
            sop_st["adopted_routes"] = restored_adopted
            sop_st["active_version"] = chosen_target

            new_snap, unseen_after_confs = self._refresh_domain_overlay(
                snap.domain_id, restored_adopted, chosen_target
            )
            l_after, u_after, comb_after = self._combined_counts(
                new_snap.conformances, unseen_after_confs
            )
            now_utc = _utc_now_iso()
            changelog_md = render_sop_changelog_markdown(
                domain_id=snap.domain_id,
                version=chosen_target,
                parent_version=prev_ver,
                action="revert",
                timestamp_utc=now_utc,
                summary_text=f"Reverted SOP from '{prev_ver}' back to '{chosen_target}'.",
                reason=reason,
                author=author,
                before_counts=comb_before,
                after_counts=comb_after,
            )
            overlay_json = {
                "version": chosen_target,
                "parent_version": prev_ver,
                "adopted_routes": [asdict(r) for r in restored_adopted],
                "guardrails": [asdict(g) for g in sop_st["guardrails"]],
            }
            sop_st["versions"].append(
                {
                    "version": f"revert-{prev_ver}-to-{chosen_target}",
                    "parent_version": prev_ver,
                    "action": "revert",
                    "created_at_utc": now_utc,
                    "author": author,
                    "reason": reason,
                    "adopted_routes": list(overlay_json["adopted_routes"]),
                    "guardrails": list(overlay_json["guardrails"]),
                    "overlay_json": overlay_json,
                    "changelog_md": changelog_md,
                    "loaded_conformance_counts": l_after,
                    "unseen_conformance_counts": u_after,
                    "combined_conformance_counts": comb_after,
                }
            )
            return {
                "meta": new_snap.make_meta(),
                "action": "revert",
                "active_sop_version": chosen_target,
                "previous_sop_version": prev_ver,
                "candidate_id": None,
                "overlay_json": overlay_json,
                "changelog_md": changelog_md,
                "before_conformance_counts": comb_before,
                "after_conformance_counts": comb_after,
                "loaded_before_conformance_counts": l_before,
                "loaded_after_conformance_counts": l_after,
                "unseen_before_conformance_counts": u_before,
                "unseen_after_conformance_counts": u_after,
            }

    def get_sop_versions(self, domain: str | None) -> dict[str, Any]:
        """Return version history, active version, overlays, and guardrails for a domain."""
        with self._lock:
            snap = self.get_snapshot(domain)
            sop_st = self._sop_state[self._parent_domain_id(snap)]
            return {
                "meta": snap.make_meta(),
                "active_sop_version": sop_st["active_version"],
                "versions": list(sop_st["versions"]),
                "guardrails": [asdict(g) for g in sop_st["guardrails"]],
            }

    def get_sop_diff(
        self,
        domain: str | None,
        *,
        from_version: str = "v1",
        to_version: str | None = None,
    ) -> dict[str, Any]:
        """Return structural JSON diff and Markdown summary between two SOP versions."""
        with self._lock:
            req_snap = self.get_snapshot(domain)
            base_id = self._parent_domain_id(req_snap)
            snap = self.get_snapshot(base_id)
            sop_st = self._sop_state[base_id]
            target_to = to_version or sop_st["active_version"]
            from_rec = next((v for v in sop_st["versions"] if v["version"] == from_version), None)
            to_rec = next((v for v in sop_st["versions"] if v["version"] == target_to), None)
            if from_rec is None or to_rec is None:
                missing = from_version if from_rec is None else target_to
                raise InvalidAssumptionsError(
                    f"SOP version '{missing}' not found in history.",
                    valid_activities=snap.known_activities,
                )
            diff_from_adopted = [AdoptedDesireRoute(**r) for r in from_rec["adopted_routes"]]
            diff_to_adopted = [AdoptedDesireRoute(**r) for r in to_rec["adopted_routes"]]

            # Evaluate both SOP versions on the exact same current trace pool (loaded + unseen)
            # so conformance deltas always compare identical case sets (zero-sum).
            _, _, comb_from_confs, comb_from_unseen = self._combined_pool(snap.domain_id, "combined")
            conf_cfg = ConformanceAssumptions(
                approval_activities=list(snap.assumptions.approval_activities),
                allow_missing_approval_activities=snap.assumptions.allow_missing_approval_activities,
                wait_delay_percentile=snap.assumptions.wait_delay_percentile,
                min_transition_samples=snap.assumptions.min_transition_samples,
                baseline_median_scope=snap.assumptions.baseline_median_scope,
            )
            unseen_entry = self._latest_unseen.get(snap.domain_id)
            from_prof = apply_sop_adoption_overlay(
                sop_st["base_profile"], diff_from_adopted, version_label=from_version
            )
            to_prof = apply_sop_adoption_overlay(
                sop_st["base_profile"], diff_to_adopted, version_label=target_to
            )
            l_from = apply_baseline(
                snap.traces, snap.frozen_baseline, from_prof, cases=snap.ingestion.cases, assumptions=conf_cfg
            )
            l_to = apply_baseline(
                snap.traces, snap.frozen_baseline, to_prof, cases=snap.ingestion.cases, assumptions=conf_cfg
            )
            if unseen_entry is not None:
                u_from = apply_baseline(
                    unseen_entry["traces"], snap.frozen_baseline, from_prof, cases=unseen_entry["cases"], assumptions=conf_cfg
                )
                u_to = apply_baseline(
                    unseen_entry["traces"], snap.frozen_baseline, to_prof, cases=unseen_entry["cases"], assumptions=conf_cfg
                )
            else:
                u_from = u_to = None
            _, _, from_pool_counts = self._combined_counts(l_from, u_from)
            _, _, to_pool_counts = self._combined_counts(l_to, u_to)

            diff_payload = compute_sop_diff_payload(
                domain_id=snap.domain_id,
                from_version=from_version,
                to_version=target_to,
                from_adopted=diff_from_adopted,
                to_adopted=diff_to_adopted,
                from_counts=from_pool_counts,
                to_counts=to_pool_counts,
                guardrails=list(sop_st["guardrails"]),
                base_profile=sop_st["base_profile"],
            )
            return {"meta": snap.make_meta(), **diff_payload}

    def ask_copilot(
        self,
        domain: str | None,
        *,
        question: str,
        llm_route_fn: Any = None,
        llm_rephrase_fn: Any = None,
    ) -> dict[str, Any]:
        """Execute deterministic or env-LLM-routed Q&A grounded strictly in domain engine functions."""
        with self._lock:
            snap = self.get_snapshot(domain)
            sop_res = self.get_sop_candidates(snap.domain_id, scope="combined")
            result = answer_copilot_question(
                question,
                domain_id=snap.domain_id,
                traces=snap.traces,
                conformances=snap.conformances,
                analytics=snap.analytics,
                frozen_baseline=snap.frozen_baseline,
                profile=snap.profile,
                events_df=snap.ingestion.events,
                case_attrs_map=snap.case_attrs_map,
                view_assumptions=snap.assumptions,
                opt_assumptions=extract_optimization_assumptions(snap),
                known_activities=snap.known_activities,
                sop_candidates_payload=sop_res,
                llm_route_fn=llm_route_fn,
                llm_rephrase_fn=llm_rephrase_fn,
            )
            return {"meta": snap.make_meta(), **result}

    def get_ml_status(self) -> dict[str, Any]:
        """Return feature-flag status and inventory of loaded domain autoencoder models."""
        with self._lock:
            return {
                "enabled": self._enable_ml,
                "experimental": True,
                "model_type": "gru_sequence_autoencoder",
                "note": (
                    "Secondary sequence autoencoder trained solely on public conformant sequences; "
                    "never modifies conformance classifications, KPIs, bottlenecks, or benchmarks."
                ),
                "loaded_domains": sorted(self._ml_artifacts.keys()) if self._enable_ml else [],
            }

    def get_ml_scores(self, domain: str | None, *, scope: str = "loaded") -> dict[str, Any]:
        """Return secondary ML scores and rule agreement summary for loaded or latest unseen batch."""
        with self._lock:
            snap = self.get_snapshot(domain)
            base_id = self._parent_domain_id(snap)
            art = self._ml_artifacts.get(base_id)
            if art is None:
                raise InvalidAssumptionsError(
                    f"No ML autoencoder artifact available for domain '{snap.domain_id}'.",
                    valid_activities=snap.known_activities,
                )
            if snap.is_unseen:
                confs = list(snap.conformances)
                scores = list(self._ml_loaded_scores.get(snap.domain_id, []))
            elif scope == "unseen":
                unseen = self._latest_unseen.get(snap.domain_id)
                if unseen is None:
                    confs: list[CaseConformance] = []
                    scores: list[dict[str, Any]] = []
                else:
                    confs = list(unseen["conformances"])
                    scores = list(self._ml_unseen_scores.get(snap.domain_id, []))
            else:
                confs = list(snap.conformances)
                scores = list(self._ml_loaded_scores.get(snap.domain_id, []))

            conf_by_id = {c.case_id: c for c in confs}
            enriched: list[dict[str, Any]] = []
            for s in scores:
                c = conf_by_id.get(s["case_id"])
                rule_flagged = (
                    (c.conformance == "DEVIATING" or len(c.findings) > 0)
                    if c is not None
                    else False
                )
                ml_f = bool(s["ml_flagged"])
                if ml_f and rule_flagged:
                    lbl = "both_flagged"
                elif ml_f and not rule_flagged:
                    lbl = "ml_only"
                elif not ml_f and rule_flagged:
                    lbl = "rules_only"
                else:
                    lbl = "both_clean"
                enriched.append({**s, "rule_flagged": rule_flagged, "agreement_label": lbl})

            agreement = compute_ml_agreement_report(confs, scores) if scores else {}
            return {
                "meta": snap.make_meta(),
                "experimental": True,
                "scope": scope,
                "artifact_version": art.artifact_version,
                "frozen_threshold": art.frozen_threshold,
                "training_summary": art.training_summary,
                "agreement_summary": agreement,
                "scores": enriched,
            }

    def get_ml_validation(self, domain: str | None) -> dict[str, Any]:
        """Return stored honest out-of-fold validation & failure-case report for this domain."""
        with self._lock:
            snap = self.get_snapshot(domain)
            art = self._ml_artifacts.get(self._parent_domain_id(snap))
            if art is None:
                raise InvalidAssumptionsError(
                    f"No ML autoencoder artifact available for domain '{snap.domain_id}'.",
                    valid_activities=snap.known_activities,
                )
            return {
                "meta": snap.make_meta(),
                "experimental": True,
                "artifact_version": art.artifact_version,
                "frozen_threshold": art.frozen_threshold,
                "training_summary": art.training_summary,
                "validation_summary": art.validation_summary,
            }


def extract_optimization_assumptions(snap: DomainSnapshot) -> OptimizationAssumptions:
    """Convert snapshot ViewAssumptions to OptimizationAssumptions."""
    a = snap.assumptions
    return OptimizationAssumptions(
        cost_rate_per_hour=a.cost_rate_per_hour if a.cost_rate_per_hour is not None else a.hourly_cost_rate,
        cases_per_year=a.cases_per_year,
        automation_speedup_pct=a.automation_speedup_pct,
        min_samples=a.min_transition_samples,
    )


def format_domain_catalog_item(snap: DomainSnapshot) -> dict[str, Any]:
    """Serialize lightweight domain catalog metadata for GET /api/domains."""
    prof = snap.profile
    label = snap.label or (
        _format_unseen_label(snap.parent_domain or snap.domain_id, snap.analytics.n_total_cases)
        if snap.is_unseen
        else _format_domain_display_name(snap.domain_id)
    )
    return {
        "domain_id": snap.domain_id,
        "label": label,
        "is_unseen": snap.is_unseen,
        "parent_domain": snap.parent_domain,
        "run_id": snap.run_id,
        "created_at": snap.created_at,
        "n_cases": snap.analytics.n_total_cases,
        "source_file": snap.source_file,
        "analysis_id": snap.analysis_id,
        "baseline_version": snap.baseline_version,
        "known_activities": list(snap.known_activities),
        "profile_summary": {
            "schema_version": prof.schema_version,
            "profile_version": prof.profile_version,
            "sop_digest": prof.sop_digest,
            "standard_routes": [r.route for r in (prof.standard_paths or [])],
            "authorized_alternative_routes": [a.route for a in (prof.authorized_alternatives or [])],
            "mandatory_controls": [asdict(m) for m in (prof.mandatory_controls or [])],
            "terminal_activities": list(prof.terminal_activities or []),
            "source_of_each_field": dict(prof.source_of_each_field),
        },
        "quality_summary": snap.ingestion.quality.to_dict(),
        "baseline_summary": {
            "fitted_at_utc": snap.frozen_baseline.fitted_at_utc,
            "n_total_cases": snap.frozen_baseline.n_total_cases,
            "n_complete_cases": snap.frozen_baseline.n_complete_cases,
            "n_incomplete_cases": snap.frozen_baseline.n_incomplete_cases,
            "complete_elapsed_minutes": asdict(snap.frozen_baseline.complete_elapsed_minutes),
            "standard_elapsed_minutes": (
                asdict(snap.frozen_baseline.standard_elapsed_minutes)
                if snap.frozen_baseline.standard_elapsed_minutes is not None
                else None
            ),
        },
    }

"""Pure-pandas and deterministic Python presentation helpers for API views (zero I/O).

Derives executive KPIs, layered process graphs (observed / standard / diff),
deviations summaries, 6-dimension health radar metrics, UTC volume heatmaps,
filtered/paginated case tables, deterministic case narratives, and SOP-vs-observed
sequence alignment diffs without embedding any domain literals or touching I/O.
"""

from __future__ import annotations

from collections import Counter
import csv
from dataclasses import asdict, dataclass, field
import json
import math
from typing import Any, Literal

import pandas as pd

from engine.analytics import ProcessAnalytics
from engine.conformance import BaselineStats, CaseConformance, _step_event_id_map
from engine.optimize import OptimizationAssumptions, determine_cost_assumptions
from engine.reconstruct import CaseTrace
from profile import DomainProfile

ALL_FINDING_TYPES: tuple[str, ...] = (
    "SKIPPED_MANDATORY_CONTROL",
    "REPEATED_APPROVAL",
    "REWORK_LOOP",
    "OUT_OF_ORDER",
    "EXTRA_ACTIVITY",
    "UNKNOWN_ACTIVITY",
    "QUEUE_DELAY",
    "UNAUTHORIZED_FAST_PATH",
)

ALL_IMPACT_LABELS: tuple[str, ...] = (
    "harmful",
    "beneficial",
    "candidate_beneficial",
    "investigate",
    "neutral",
)

WEEKDAY_LABELS: tuple[str, ...] = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


def _norm(value: Any) -> str:
    """Normalize arbitrary strings for case-insensitive matching."""
    if value is None:
        return ""
    return " ".join(str(value).strip().split()).casefold()


def _is_missing(value: Any) -> bool:
    """Return True for null, NaN, NaT, or blank values."""
    if value is None or value is pd.NA or value is pd.NaT:
        return True
    if isinstance(value, float) and math.isnan(value):
        return True
    return str(value).strip() == ""


def _json_safe(value: Any) -> Any:
    """Convert pandas/datetime/scalar values into JSON-serializable primitives."""
    if _is_missing(value):
        return None
    if isinstance(value, pd.Timestamp):
        return value.isoformat()
    if isinstance(value, (bool, int, str)):
        return value
    if isinstance(value, float):
        return int(value) if value.is_integer() else value
    return str(value)


def _unique_preserve(items: list[str]) -> list[str]:
    """Deduplicate strings deterministically while preserving first-seen order."""
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            out.append(item)
    return out


def _ts_utc(value: Any) -> pd.Timestamp:
    """Parse an ISO timestamp or Timestamp into canonical UTC."""
    ts = pd.Timestamp(value)
    if ts.tzinfo is None:
        return ts.tz_localize("UTC")
    return ts.tz_convert("UTC")


@dataclass(frozen=True)
class ViewAssumptions:
    """Unified user-editable assumptions governing conformance, variants, cost, and SLAs."""

    approval_activities: list[str] = field(default_factory=list)
    allow_missing_approval_activities: bool = True
    wait_delay_percentile: Literal["p90", "p75"] = "p90"
    min_transition_samples: int = 3
    baseline_median_scope: Literal["standard_only", "all_complete"] = "standard_only"
    min_variant_share: float = 0.04
    hourly_cost_rate: float | None = None
    cost_rate_per_hour: float | None = None
    cases_per_year: int | None = None
    automation_speedup_pct: float = 50.0
    sla_target_minutes: float | None = None
    epistemic_type: Literal["assumption"] = "assumption"

    def to_dict(self) -> dict[str, Any]:
        """Serialize assumptions to a plain dictionary."""
        return asdict(self)


def extract_known_activities(
    profile: DomainProfile,
    traces: list[CaseTrace],
) -> list[str]:
    """Collect sorted unique activity vocabulary from SOP profile and observed traces."""
    acts: set[str] = set()
    if profile.standard_paths:
        for route in profile.standard_paths:
            for step in route.steps:
                acts.add(step.activity)
    if profile.authorized_alternatives:
        for alt in profile.authorized_alternatives:
            for step in alt.steps:
                acts.add(step.activity)
    if profile.mandatory_controls:
        for mc in profile.mandatory_controls:
            acts.add(mc.activity)
    for tr in traces:
        for act in tr.ordered_path:
            acts.add(act)
    return sorted(acts)


def extract_case_attributes_map(
    cases_df: pd.DataFrame | None,
    traces: list[CaseTrace],
) -> dict[str, dict[str, Any]]:
    """Index auxiliary case attributes per case_id without hardcoding column names."""
    if cases_df is None or len(cases_df) == 0:
        return {}
    trace_cids = {tr.case_id for tr in traces}
    if not trace_cids:
        return {}

    # Detect ID column by normalized header preference or overlap with trace case IDs.
    col_by_norm = {_norm(c): str(c) for c in cases_df.columns}
    id_col: str | None = None
    for cand in ("case_id", "case", "id"):
        if cand in col_by_norm:
            vals = {str(v).strip() for v in cases_df[col_by_norm[cand]].tolist() if not _is_missing(v)}
            if vals & trace_cids:
                id_col = col_by_norm[cand]
                break

    if id_col is None:
        best_overlap = 0.0
        for col in cases_df.columns:
            vals = {str(v).strip() for v in cases_df[col].tolist() if not _is_missing(v)}
            if not vals:
                continue
            ov = len(vals & trace_cids) / max(len(vals), 1)
            if ov > best_overlap:
                best_overlap = ov
                id_col = str(col)
        if best_overlap < 0.50:
            id_col = None

    if id_col is None:
        return {}

    attr_map: dict[str, dict[str, Any]] = {}
    for row in cases_df.to_dict(orient="records"):
        raw_cid = row.get(id_col)
        if _is_missing(raw_cid):
            continue
        cid = str(raw_cid).strip()
        attr_map[cid] = {
            str(k): _json_safe(v)
            for k, v in row.items()
            if str(k) != id_col
        }
    return attr_map


def compute_kpis_view(
    traces: list[CaseTrace],
    conformances: list[CaseConformance],
    analytics: ProcessAnalytics,
    baseline: BaselineStats,
    assumptions: ViewAssumptions,
    *,
    profile: DomainProfile | None = None,
) -> dict[str, Any]:
    """Compute executive KPI summary grounded in observed traces, analytics, and assumptions."""
    complete_traces = [tr for tr in traces if tr.status == "complete"]
    n_total = len(traces)
    n_complete = len(complete_traces)
    n_incomplete = n_total - n_complete

    min_samples = assumptions.min_transition_samples
    std_p50_ref = (
        baseline.standard_elapsed_minutes.p50
        if baseline.standard_elapsed_minutes is not None
        else None
    )
    std_p90_ref = (
        baseline.standard_elapsed_minutes.p90
        if baseline.standard_elapsed_minutes is not None
        else None
    )
    cycle_insuff = n_complete < min_samples
    if complete_traces:
        comp_s = pd.Series([tr.elapsed_minutes for tr in complete_traces], dtype="float64")
        cycle_time = {
            "n": n_complete,
            "mean_elapsed_minutes": float(comp_s.mean()),
            "median_elapsed_minutes": float(comp_s.quantile(0.50, interpolation="linear")),
            "p90_elapsed_minutes": float(comp_s.quantile(0.90, interpolation="linear")),
            "min_elapsed_minutes": float(comp_s.min()),
            "max_elapsed_minutes": float(comp_s.max()),
            "total_elapsed_minutes": float(comp_s.sum()),
            "standard_p50_minutes": std_p50_ref,
            "standard_p90_minutes": std_p90_ref,
            "insufficient_evidence": cycle_insuff,
            "evidence_note": (
                f"insufficient evidence: n={n_complete} complete cases below min={min_samples}"
                if cycle_insuff
                else f"n={n_complete} complete cases meets min={min_samples}"
            ),
            "epistemic_type": "computed statistic",
        }
    else:
        cycle_time = {
            "n": 0,
            "mean_elapsed_minutes": None,
            "median_elapsed_minutes": None,
            "p90_elapsed_minutes": None,
            "min_elapsed_minutes": None,
            "max_elapsed_minutes": None,
            "total_elapsed_minutes": 0.0,
            "standard_p50_minutes": std_p50_ref,
            "standard_p90_minutes": std_p90_ref,
            "insufficient_evidence": True,
            "evidence_note": f"insufficient evidence: 0 complete cases evaluated (min={min_samples})",
            "epistemic_type": "computed statistic",
        }

    conf_counts = Counter(c.conformance for c in conformances)
    impact_counts = Counter(c.impact for c in conformances)
    std_cnt = int(conf_counts.get("STANDARD", 0))
    auth_cnt = int(conf_counts.get("AUTHORIZED_ALTERNATIVE", 0))
    dev_cnt = int(conf_counts.get("DEVIATING", 0))
    inc_cnt = int(conf_counts.get("INCOMPLETE", 0))

    finding_counts: Counter[str] = Counter()
    cases_with_findings = 0
    for c in conformances:
        if c.findings:
            cases_with_findings += 1
        for f in c.findings:
            finding_counts[f.finding_type] += 1

    total_wait_comp = sum(w.minutes for tr in complete_traces for w in tr.waits)
    total_proc_comp = sum(p.minutes for tr in complete_traces for p in tr.processing)
    total_active_plus_wait = total_wait_comp + total_proc_comp

    sla_target = assumptions.sla_target_minutes
    if sla_target is not None and complete_traces:
        breaching = [tr for tr in complete_traces if tr.elapsed_minutes > sla_target]
        sla_metrics = {
            "sla_target_minutes": sla_target,
            "n_evaluated_cases": n_complete,
            "breach_count": len(breaching),
            "breach_rate": len(breaching) / n_complete,
            "breaching_case_ids": sorted(tr.case_id for tr in breaching),
            "epistemic_type": "assumption",
            "note": (
                f"Evaluated against user-configured SLA assumption of {sla_target:.1f} minutes "
                f"(n={n_complete} complete cases)."
            ),
        }
    else:
        sla_metrics = {
            "sla_target_minutes": sla_target,
            "n_evaluated_cases": n_complete,
            "breach_count": None,
            "breach_rate": None,
            "breaching_case_ids": [],
            "epistemic_type": "assumption",
            "note": "Unset: configure sla_target_minutes in assumptions to evaluate SLA breaches.",
        }

    hourly_rate = assumptions.hourly_cost_rate
    eff_rate: float | None = hourly_rate
    eff_rate_source: str | None = "assumption" if hourly_rate is not None else None
    if profile is not None:
        opt_cfg = OptimizationAssumptions(
            cost_rate_per_hour=(
                assumptions.cost_rate_per_hour
                if assumptions.cost_rate_per_hour is not None
                else assumptions.hourly_cost_rate
            ),
            cases_per_year=assumptions.cases_per_year,
            automation_speedup_pct=assumptions.automation_speedup_pct,
        )
        eff_cost = determine_cost_assumptions(profile, traces, opt_cfg)
        eff_rate = eff_cost.cost_rate_per_hour
        eff_rate_source = eff_cost.cost_rate_source

    projected_wait_debt = (
        (total_wait_comp / 60.0) * eff_rate if eff_rate is not None else None
    )

    if hourly_rate is not None:
        cpm = hourly_rate / 60.0
        cost_metrics = {
            "hourly_cost_rate": hourly_rate,
            "cost_per_minute": cpm,
            "estimated_rework_cost": analytics.rework.total_extra_minutes * cpm,
            "estimated_delay_cost": total_wait_comp * cpm,
            "estimated_processing_cost": total_proc_comp * cpm,
            "estimated_total_complete_cost": float(cycle_time["total_elapsed_minutes"]) * cpm,
            "total_wait_minutes": total_wait_comp,
            "effective_cost_rate_per_hour": eff_rate,
            "effective_cost_rate_source": eff_rate_source,
            "projected_wait_debt": projected_wait_debt,
            "formula": "(duration_minutes / 60.0) * hourly_cost_rate",
            "epistemic_type": "assumption",
            "note": (
                f"Cost estimates multiply observed durations by user-supplied hourly_cost_rate={hourly_rate:.2f} "
                f"(n={n_complete} complete cases)."
            ),
        }
    else:
        cost_metrics = {
            "hourly_cost_rate": None,
            "cost_per_minute": None,
            "estimated_rework_cost": None,
            "estimated_delay_cost": None,
            "estimated_processing_cost": None,
            "estimated_total_complete_cost": None,
            "total_wait_minutes": total_wait_comp,
            "effective_cost_rate_per_hour": eff_rate,
            "effective_cost_rate_source": eff_rate_source,
            "projected_wait_debt": projected_wait_debt,
            "formula": "(duration_minutes / 60.0) * hourly_cost_rate",
            "epistemic_type": "assumption",
            "note": (
                f"User hourly_cost_rate is unset; process-debt projection uses "
                f"{eff_rate_source or 'assumption'} rate ({eff_rate:.2f}/hr) over {total_wait_comp:.1f} wait min."
                if eff_rate is not None
                else "Unset: configure hourly_cost_rate in assumptions to compute financial impact estimates."
            ),
        }

    cohort_insuff = n_total < min_samples or n_complete < min_samples
    return {
        "case_counts": {
            "n_total_cases": n_total,
            "n_complete_cases": n_complete,
            "n_incomplete_cases": n_incomplete,
            "completion_rate": (n_complete / n_total) if n_total > 0 else 0.0,
            "epistemic_type": "observed fact",
        },
        "cycle_time": cycle_time,
        "conformance_summary": {
            "n": len(conformances),
            "standard_count": std_cnt,
            "authorized_alternative_count": auth_cnt,
            "deviating_count": dev_cnt,
            "incomplete_count": inc_cnt,
            "conformant_rate_complete": ((std_cnt + auth_cnt) / n_complete) if n_complete > 0 else None,
            "deviating_rate_complete": (dev_cnt / n_complete) if n_complete > 0 else None,
            "impact_counts": {lbl: int(impact_counts.get(lbl, 0)) for lbl in ALL_IMPACT_LABELS},
            "insufficient_evidence": n_complete < min_samples,
            "evidence_note": (
                f"insufficient evidence: n={n_complete} complete cases below min={min_samples}"
                if n_complete < min_samples
                else f"n={n_complete} complete cases evaluated against frozen baseline"
            ),
            "epistemic_type": "computed statistic",
        },
        "findings_summary": {
            "total_findings": int(sum(finding_counts.values())),
            "cases_with_findings": cases_with_findings,
            "by_finding_type": {ft: int(finding_counts.get(ft, 0)) for ft in ALL_FINDING_TYPES},
            "epistemic_type": "computed statistic",
        },
        "rework_summary": {
            "n_evaluated_cases": analytics.rework.n_evaluated_cases,
            "n_rework_cases": analytics.rework.n_rework_cases,
            "rework_rate": analytics.rework.rework_rate,
            "total_extra_minutes": analytics.rework.total_extra_minutes,
            "mean_extra_minutes_per_rework_case": analytics.rework.mean_extra_minutes_per_rework_case,
            "per_activity_repeat_counts": dict(analytics.rework.per_activity_repeat_counts),
            "supporting_event_ids": list(analytics.rework.event_ids),
            "insufficient_evidence": analytics.rework.n_evaluated_cases < min_samples,
            "evidence_note": (
                f"insufficient evidence: n={analytics.rework.n_evaluated_cases} evaluated cases below min={min_samples}"
                if analytics.rework.n_evaluated_cases < min_samples
                else f"n={analytics.rework.n_evaluated_cases} evaluated cases"
            ),
            "epistemic_type": analytics.rework.epistemic_type,
        },
        "time_split": {
            "n": n_complete,
            "total_wait_minutes": total_wait_comp,
            "total_processing_minutes": total_proc_comp,
            "mean_wait_share": (total_wait_comp / total_active_plus_wait) if total_active_plus_wait > 0 else None,
            "top_bottleneck": (
                {
                    "from_activity": analytics.bottlenecks[0].from_activity,
                    "to_activity": analytics.bottlenecks[0].to_activity,
                    "total_delay_minutes": analytics.bottlenecks[0].total_delay_minutes,
                    "p90_wait_minutes": analytics.bottlenecks[0].p90_wait_minutes,
                    "insufficient_evidence": analytics.bottlenecks[0].insufficient_evidence,
                    "event_ids": list(analytics.bottlenecks[0].event_ids),
                }
                if analytics.bottlenecks
                else None
            ),
            "epistemic_type": "computed statistic",
        },
        "sla_metrics": sla_metrics,
        "cost_metrics": cost_metrics,
        "evidence_summary": {
            "mode": analytics.mode,
            "n_total_cases": n_total,
            "n_complete_cases": n_complete,
            "min_sample_threshold": min_samples,
            "insufficient_evidence": cohort_insuff,
            "evidence_note": (
                f"insufficient evidence: complete cohort n={n_complete} (total n={n_total}) below min={min_samples}; using frozen baseline distribution"
                if cohort_insuff
                else f"Cohort n={n_complete} complete / n={n_total} total compared against frozen baseline distribution"
            ),
        },
    }


def _sop_structure_sets(
    profile: DomainProfile,
) -> tuple[
    dict[str, str],
    set[str],
    set[str],
    set[tuple[str, str]],
    set[tuple[str, str]],
    list[str],
]:
    """Extract canonical activity sets, mandatory controls, and SOP directed edges."""
    controls_by_norm: dict[str, str] = {}
    if profile.mandatory_controls:
        for mc in profile.mandatory_controls:
            controls_by_norm[_norm(mc.activity)] = mc.control

    std_acts_norm: set[str] = set()
    alt_acts_norm: set[str] = set()
    std_edges: set[tuple[str, str]] = set()
    alt_edges: set[tuple[str, str]] = set()
    ordered_sop_nodes: list[str] = []
    seen_nodes: set[str] = set()

    if profile.standard_paths:
        for route in profile.standard_paths:
            steps = [s.activity for s in route.steps]
            for idx, act in enumerate(steps):
                std_acts_norm.add(_norm(act))
                if act not in seen_nodes:
                    seen_nodes.add(act)
                    ordered_sop_nodes.append(act)
                if idx > 0:
                    std_edges.add((steps[idx - 1], act))

    if profile.authorized_alternatives:
        for alt in profile.authorized_alternatives:
            steps = [s.activity for s in alt.steps]
            for idx, act in enumerate(steps):
                alt_acts_norm.add(_norm(act))
                if act not in seen_nodes:
                    seen_nodes.add(act)
                    ordered_sop_nodes.append(act)
                if idx > 0:
                    edge = (steps[idx - 1], act)
                    if edge not in std_edges:
                        alt_edges.add(edge)

    return controls_by_norm, std_acts_norm, alt_acts_norm, std_edges, alt_edges, ordered_sop_nodes


def compute_process_graph_view(
    profile: DomainProfile,
    analytics: ProcessAnalytics,
    baseline: BaselineStats,
    layer: Literal["observed", "standard", "diff"],
    *,
    conformances: list[CaseConformance] | None = None,
    min_samples: int = 3,
) -> dict[str, Any]:
    """Compose observed, standard SOP, or structural diff process map layers."""
    controls_norm, std_acts_norm, alt_acts_norm, std_edges, alt_edges, sop_nodes_ordered = (
        _sop_structure_sets(profile)
    )
    sop_all_acts_norm = std_acts_norm | alt_acts_norm
    sop_order_by_norm = {_norm(act): idx for idx, act in enumerate(sop_nodes_ordered)}
    obs_node_by_act = {n.activity: n for n in analytics.dfg_nodes}
    obs_edge_by_pair = {(e.from_activity, e.to_activity): e for e in analytics.dfg_edges}

    nodes_out: list[dict[str, Any]] = []
    edges_out: list[dict[str, Any]] = []

    if layer == "observed":
        for n in analytics.dfg_nodes:
            act_n = _norm(n.activity)
            in_sop = act_n in sop_all_acts_norm
            nodes_out.append(
                {
                    **asdict(n),
                    "is_standard_step": act_n in std_acts_norm,
                    "is_authorized_alternative_step": act_n in alt_acts_norm and act_n not in std_acts_norm,
                    "control_label": controls_norm.get(act_n),
                    "diff_status": "in_standard_and_observed" if in_sop else "unexpected_in_observed",
                }
            )
        for e in analytics.dfg_edges:
            pair = (e.from_activity, e.to_activity)
            is_std = pair in std_edges
            is_alt = pair in alt_edges
            if is_std:
                d_stat = "in_standard_and_observed"
            elif is_alt:
                d_stat = "authorized_alternative_edge"
            else:
                d_stat = "unexpected_in_observed"
            base_stat = baseline.transition_waits.get(f"{e.from_activity} -> {e.to_activity}")
            delta_p50 = (e.mean_wait_minutes - base_stat.p50) if base_stat is not None else None
            edges_out.append(
                {
                    **asdict(e),
                    "is_standard_edge": is_std,
                    "is_authorized_alternative_edge": is_alt,
                    "diff_status": d_stat,
                    "delta_vs_baseline_p50_wait": delta_p50,
                }
            )
    elif layer == "standard":
        for act in sop_nodes_ordered:
            act_n = _norm(act)
            obs_n = obs_node_by_act.get(act)
            proc_stat = baseline.activity_processing.get(act)
            nodes_out.append(
                {
                    "activity": act,
                    "frequency": obs_n.frequency if obs_n else 0,
                    "case_count": obs_n.case_count if obs_n else 0,
                    "start_frequency": obs_n.start_frequency if obs_n else 0,
                    "end_frequency": obs_n.end_frequency if obs_n else 0,
                    "mean_processing_minutes": proc_stat.mean if proc_stat else None,
                    "median_processing_minutes": proc_stat.p50 if proc_stat else None,
                    "p90_processing_minutes": proc_stat.p90 if proc_stat else None,
                    "total_processing_minutes": obs_n.total_processing_minutes if obs_n else 0.0,
                    "mean_initial_wait_minutes": obs_n.mean_initial_wait_minutes if obs_n else None,
                    "p90_initial_wait_minutes": obs_n.p90_initial_wait_minutes if obs_n else None,
                    "is_standard_step": act_n in std_acts_norm,
                    "is_authorized_alternative_step": act_n in alt_acts_norm and act_n not in std_acts_norm,
                    "control_label": controls_norm.get(act_n),
                    "diff_status": "in_standard_and_observed" if obs_n else "missing_from_observed",
                    "event_ids": list(obs_n.event_ids) if obs_n else [],
                }
            )
        all_sop_edges = sorted(std_edges | alt_edges)
        for pair in all_sop_edges:
            from_act, to_act = pair
            obs_e = obs_edge_by_pair.get(pair)
            is_std = pair in std_edges
            is_alt = pair in alt_edges
            base_stat = baseline.transition_waits.get(f"{from_act} -> {to_act}")
            edges_out.append(
                {
                    "from_activity": from_act,
                    "to_activity": to_act,
                    "frequency": obs_e.frequency if obs_e else 0,
                    "case_count": obs_e.case_count if obs_e else 0,
                    "mean_wait_minutes": base_stat.mean if base_stat else None,
                    "median_wait_minutes": base_stat.p50 if base_stat else None,
                    "p90_wait_minutes": base_stat.p90 if base_stat else None,
                    "total_delay_minutes": obs_e.total_delay_minutes if obs_e else 0.0,
                    "baseline_p90_wait_minutes": base_stat.p90 if base_stat else None,
                    "exceeds_baseline_p90": obs_e.exceeds_baseline_p90 if obs_e else False,
                    "is_standard_edge": is_std,
                    "is_authorized_alternative_edge": is_alt,
                    "diff_status": (
                        "in_standard_and_observed"
                        if (is_std and obs_e)
                        else ("authorized_alternative_edge" if (is_alt and obs_e) else "missing_from_observed")
                    ),
                    "delta_vs_baseline_p50_wait": (
                        (obs_e.mean_wait_minutes - base_stat.p50)
                        if (obs_e is not None and base_stat is not None)
                        else None
                    ),
                    "example_case_ids": list(obs_e.example_case_ids) if obs_e else [],
                    "event_ids": list(obs_e.event_ids) if obs_e else [],
                }
            )
    else:  # layer == "diff"
        seen_diff_acts: list[str] = list(sop_nodes_ordered)
        for n in analytics.dfg_nodes:
            if n.activity not in seen_diff_acts:
                seen_diff_acts.append(n.activity)
        for act in seen_diff_acts:
            act_n = _norm(act)
            obs_n = obs_node_by_act.get(act)
            in_sop = act_n in sop_all_acts_norm
            if in_sop and obs_n is not None:
                d_stat = "in_standard_and_observed"
            elif in_sop:
                d_stat = "missing_from_observed"
            else:
                d_stat = "unexpected_in_observed"
            nodes_out.append(
                {
                    "activity": act,
                    "frequency": obs_n.frequency if obs_n else 0,
                    "case_count": obs_n.case_count if obs_n else 0,
                    "start_frequency": obs_n.start_frequency if obs_n else 0,
                    "end_frequency": obs_n.end_frequency if obs_n else 0,
                    "mean_processing_minutes": obs_n.mean_processing_minutes if obs_n else None,
                    "median_processing_minutes": obs_n.median_processing_minutes if obs_n else None,
                    "p90_processing_minutes": obs_n.p90_processing_minutes if obs_n else None,
                    "total_processing_minutes": obs_n.total_processing_minutes if obs_n else 0.0,
                    "mean_initial_wait_minutes": obs_n.mean_initial_wait_minutes if obs_n else None,
                    "p90_initial_wait_minutes": obs_n.p90_initial_wait_minutes if obs_n else None,
                    "is_standard_step": act_n in std_acts_norm,
                    "is_authorized_alternative_step": act_n in alt_acts_norm and act_n not in std_acts_norm,
                    "control_label": controls_norm.get(act_n),
                    "diff_status": d_stat,
                    "event_ids": list(obs_n.event_ids) if obs_n else [],
                }
            )

        union_edges = sorted((std_edges | alt_edges) | set(obs_edge_by_pair.keys()))
        for pair in union_edges:
            from_act, to_act = pair
            obs_e = obs_edge_by_pair.get(pair)
            is_std = pair in std_edges
            is_alt = pair in alt_edges
            base_stat = baseline.transition_waits.get(f"{from_act} -> {to_act}")
            if is_std and obs_e is not None:
                d_stat = "in_standard_and_observed"
            elif is_alt and obs_e is not None:
                d_stat = "authorized_alternative_edge"
            elif (is_std or is_alt) and obs_e is None:
                d_stat = "missing_from_observed"
            else:
                d_stat = "unexpected_in_observed"

            edges_out.append(
                {
                    "from_activity": from_act,
                    "to_activity": to_act,
                    "frequency": obs_e.frequency if obs_e else 0,
                    "case_count": obs_e.case_count if obs_e else 0,
                    "mean_wait_minutes": obs_e.mean_wait_minutes if obs_e else None,
                    "median_wait_minutes": obs_e.median_wait_minutes if obs_e else None,
                    "p90_wait_minutes": obs_e.p90_wait_minutes if obs_e else None,
                    "total_delay_minutes": obs_e.total_delay_minutes if obs_e else 0.0,
                    "baseline_p90_wait_minutes": (
                        obs_e.baseline_p90_wait_minutes
                        if obs_e
                        else (base_stat.p90 if base_stat else None)
                    ),
                    "exceeds_baseline_p90": obs_e.exceeds_baseline_p90 if obs_e else False,
                    "is_standard_edge": is_std,
                    "is_authorized_alternative_edge": is_alt,
                    "diff_status": d_stat,
                    "delta_vs_baseline_p50_wait": (
                        (obs_e.mean_wait_minutes - base_stat.p50)
                        if (obs_e is not None and base_stat is not None)
                        else None
                    ),
                    "example_case_ids": list(obs_e.example_case_ids) if obs_e else [],
                    "event_ids": list(obs_e.event_ids) if obs_e else [],
                }
            )

    # Enrich nodes with canonical order, skipped mandatory control counts, and findings.
    skipped_cases_by_act: dict[str, set[str]] = {}
    node_finding_buckets: dict[str, dict[str, dict[str, Any]]] = {}
    edge_finding_buckets: dict[tuple[str, str], dict[str, dict[str, Any]]] = {}

    def _record_finding_bucket(
        container: dict[Any, dict[str, dict[str, Any]]],
        owner_key: Any,
        f_type: str,
        case_id: str,
        f_eids: list[str],
    ) -> None:
        by_ft = container.setdefault(owner_key, {})
        bucket = by_ft.setdefault(
            f_type,
            {"finding_type": f_type, "count": 0, "cases": set(), "event_ids": []},
        )
        bucket["count"] += 1
        bucket["cases"].add(case_id)
        bucket["event_ids"].extend(f_eids)

    node_norms = {_norm(n["activity"]): n["activity"] for n in nodes_out}
    edge_pairs_norm = {
        (_norm(e["from_activity"]), _norm(e["to_activity"])): e for e in edges_out
    }
    edge_eid_sets = {
        (e["from_activity"], e["to_activity"]): set(e.get("event_ids") or [])
        for e in edges_out
    }

    if conformances:
        for c in conformances:
            for f in c.findings:
                ft = f.finding_type
                if ft == "SKIPPED_MANDATORY_CONTROL":
                    act_n = _norm(f.expected.split(" (control=", 1)[0])
                    skipped_cases_by_act.setdefault(act_n, set()).add(c.case_id)
                    _record_finding_bucket(
                        node_finding_buckets, act_n, ft, c.case_id, f.event_ids
                    )
                elif ft in {"REWORK_LOOP", "REPEATED_APPROVAL", "OUT_OF_ORDER", "EXTRA_ACTIVITY", "UNKNOWN_ACTIVITY"}:
                    reason_l = f.reason.casefold()
                    obs_l = f.observed.casefold()
                    exp_l = f.expected.casefold()
                    for act_n, act_raw in node_norms.items():
                        tok = f"'{act_raw.casefold()}'"
                        if tok in obs_l or tok in reason_l or tok in exp_l or _norm(f.observed) == act_n:
                            _record_finding_bucket(
                                node_finding_buckets, act_n, ft, c.case_id, f.event_ids
                            )
                    if ft in {"REWORK_LOOP", "REPEATED_APPROVAL"} and f.event_ids:
                        f_eid_set = set(f.event_ids)
                        for pair_key, e_eids in edge_eid_sets.items():
                            if e_eids & f_eid_set:
                                _record_finding_bucket(
                                    edge_finding_buckets,
                                    (_norm(pair_key[0]), _norm(pair_key[1])),
                                    ft,
                                    c.case_id,
                                    f.event_ids,
                                )
                elif ft == "QUEUE_DELAY":
                    matched_prefix = "Transition '"
                    if matched_prefix in f.reason:
                        inside = f.reason.split(matched_prefix, 1)[1].split("'", 1)[0]
                        if " -> " in inside:
                            src_s, dst_s = inside.split(" -> ", 1)
                            src_n, dst_n = _norm(src_s), _norm(dst_s)
                            if (src_n, dst_n) in edge_pairs_norm:
                                _record_finding_bucket(
                                    edge_finding_buckets,
                                    (src_n, dst_n),
                                    ft,
                                    c.case_id,
                                    f.event_ids,
                                )
                            if dst_n in node_norms:
                                _record_finding_bucket(
                                    node_finding_buckets, dst_n, ft, c.case_id, f.event_ids
                                )

    def _finalize_findings(by_ft: dict[str, dict[str, Any]] | None) -> list[dict[str, Any]]:
        if not by_ft:
            return []
        out_f: list[dict[str, Any]] = []
        for ft in sorted(by_ft.keys()):
            b = by_ft[ft]
            out_f.append(
                {
                    "finding_type": b["finding_type"],
                    "count": int(b["count"]),
                    "case_count": len(b["cases"]),
                    "example_case_ids": sorted(b["cases"])[:5],
                    "event_ids": _unique_preserve(b["event_ids"])[:15],
                }
            )
        return out_f

    for n_dict in nodes_out:
        act_n = _norm(n_dict["activity"])
        skip_cids = sorted(skipped_cases_by_act.get(act_n, ()))
        n_dict["sop_order_index"] = sop_order_by_norm.get(act_n)
        n_dict["skipped_case_count"] = len(skip_cids)
        n_dict["skipped_case_ids"] = skip_cids[:10]
        n_dict["related_findings"] = _finalize_findings(node_finding_buckets.get(act_n))

    bn_rank_by_pair = {
        (b.from_activity, b.to_activity): b.rank for b in analytics.bottlenecks
    }
    use_frozen_wait_ref = analytics.mode == "apply" and bool(baseline.transition_waits)
    if use_frozen_wait_ref:
        ref_means = sorted(float(stat.mean) for stat in baseline.transition_waits.values())
        ref_p50_edge = float(baseline.global_transition_wait.p50)
    else:
        ref_means = sorted(
            float(e["mean_wait_minutes"])
            for e in edges_out
            if e["mean_wait_minutes"] is not None
        )
        ref_p50_edge = (
            float(pd.Series(ref_means, dtype="float64").quantile(0.50, interpolation="linear"))
            if ref_means
            else None
        )

    for e_dict in edges_out:
        from_act = e_dict["from_activity"]
        to_act = e_dict["to_activity"]
        src_n, dst_n = _norm(from_act), _norm(to_act)
        src_idx = sop_order_by_norm.get(src_n)
        dst_idx = sop_order_by_norm.get(dst_n)
        is_rework = (src_n == dst_n) or (
            not e_dict.get("is_standard_edge")
            and not e_dict.get("is_authorized_alternative_edge")
            and src_idx is not None
            and dst_idx is not None
            and dst_idx < src_idx
        )
        mw = e_dict.get("mean_wait_minutes")
        if mw is not None and ref_means:
            le_cnt = sum(1 for v in ref_means if v <= float(mw))
            wait_pct = le_cnt / len(ref_means)
        else:
            wait_pct = None

        if mw is None:
            wait_sev = "unknown"
        elif e_dict.get("exceeds_baseline_p90") is True:
            wait_sev = "critical"
        elif (
            (
                e_dict.get("delta_vs_baseline_p50_wait") is not None
                and float(e_dict["delta_vs_baseline_p50_wait"]) > 0
            )
            or (
                e_dict.get("delta_vs_baseline_p50_wait") is None
                and ref_p50_edge is not None
                and float(mw) >= ref_p50_edge
            )
            or (
                not use_frozen_wait_ref
                and ref_p50_edge is not None
                and float(mw) >= ref_p50_edge
            )
        ):
            wait_sev = "elevated"
        else:
            wait_sev = "low"

        freq_val = int(e_dict.get("frequency", 0))
        insuff = freq_val < min_samples
        e_dict["is_rework_edge"] = is_rework
        e_dict["wait_percentile"] = wait_pct
        e_dict["wait_severity"] = wait_sev
        e_dict["bottleneck_rank"] = bn_rank_by_pair.get((from_act, to_act))
        e_dict["insufficient_evidence"] = insuff
        e_dict["evidence_note"] = (
            f"insufficient evidence: n={freq_val} transitions below min={min_samples}"
            if insuff
            else f"n={freq_val} transitions meets min={min_samples}"
        )
        e_dict["related_findings"] = _finalize_findings(
            edge_finding_buckets.get((src_n, dst_n))
        )

    summary = {
        "layer": layer,
        "mode": analytics.mode,
        "n_cases": analytics.n_total_cases,
        "insufficient_evidence": analytics.n_total_cases < min_samples,
        "evidence_note": (
            f"insufficient evidence: cohort n={analytics.n_total_cases} below min={min_samples}"
            if analytics.n_total_cases < min_samples
            else f"Observed across n={analytics.n_total_cases} cases"
        ),
        "total_nodes": len(nodes_out),
        "total_edges": len(edges_out),
        "rework_edges": sum(1 for e in edges_out if e["is_rework_edge"]),
        "total_control_skips": sum(int(n["skipped_case_count"]) for n in nodes_out),
        "unexpected_edges": sum(1 for e in edges_out if e["diff_status"] == "unexpected_in_observed"),
        "missing_edges": sum(1 for e in edges_out if e["diff_status"] == "missing_from_observed"),
        "authorized_alternative_edges": sum(
            1 for e in edges_out if e["diff_status"] == "authorized_alternative_edge"
        ),
        "exceeds_baseline_p90_edges": sum(1 for e in edges_out if e.get("exceeds_baseline_p90") is True),
    }

    return {
        "layer": layer,
        "summary": summary,
        "start_node_waits": [asdict(s) for s in analytics.start_node_waits],
        "nodes": nodes_out,
        "edges": edges_out,
        "epistemic_type": "computed statistic",
    }


def compute_deviations_view(
    conformances: list[CaseConformance],
    traces: list[CaseTrace],
    baseline: BaselineStats,
    *,
    example_case_limit: int = 5,
    min_samples: int = 3,
) -> dict[str, Any]:
    """Aggregate deviation findings, impact classes, and candidate-beneficial variants."""
    trace_by_id = {tr.case_id: tr for tr in traces}
    conf_sorted = sorted(conformances, key=lambda c: c.case_id)
    baseline_ref_med = (
        baseline.standard_elapsed_minutes.p50
        if baseline.standard_elapsed_minutes is not None
        else baseline.complete_elapsed_minutes.p50
    )

    by_finding: dict[str, dict[str, Any]] = {
        ft: {
            "finding_type": ft,
            "finding_occurrences": 0,
            "cases": set(),
            "complete_elapsed": [],
            "case_elapsed_pairs": [],
            "impact_counts": Counter(),
            "event_ids": [],
        }
        for ft in ALL_FINDING_TYPES
    }

    by_impact: dict[str, dict[str, Any]] = {
        imp: {"impact": imp, "cases": [], "complete_elapsed": []} for imp in ALL_IMPACT_LABELS
    }

    cand_groups: dict[tuple[str, ...], list[tuple[CaseTrace, CaseConformance]]] = {}
    harmful_groups: dict[tuple[str, ...], list[tuple[CaseTrace, CaseConformance]]] = {}

    for c in conf_sorted:
        tr = trace_by_id[c.case_id]
        imp_bucket = by_impact[c.impact]
        imp_bucket["cases"].append(c.case_id)
        if tr.status == "complete":
            imp_bucket["complete_elapsed"].append(tr.elapsed_minutes)

        seen_ft_case: set[str] = set()
        for f in c.findings:
            fb = by_finding[f.finding_type]
            fb["finding_occurrences"] += 1
            fb["cases"].add(c.case_id)
            fb["event_ids"].extend(f.event_ids)
            if f.finding_type not in seen_ft_case:
                seen_ft_case.add(f.finding_type)
                fb["case_elapsed_pairs"].append((c.case_id, tr.elapsed_minutes))
                fb["impact_counts"][c.impact] += 1
                if tr.status == "complete":
                    fb["complete_elapsed"].append(tr.elapsed_minutes)

        if c.impact == "candidate_beneficial":
            cand_groups.setdefault(tuple(tr.ordered_path), []).append((tr, c))
        elif c.impact == "harmful":
            f_sig = tuple(sorted({f.finding_type for f in c.findings}))
            harmful_groups.setdefault(f_sig, []).append((tr, c))

    finding_rows: list[dict[str, Any]] = []
    for ft in ALL_FINDING_TYPES:
        fb = by_finding[ft]
        n_cases_ft = len(fb["cases"])
        comp_vals = fb["complete_elapsed"]
        mean_el = float(pd.Series(comp_vals, dtype="float64").mean()) if comp_vals else None
        delta_med = (mean_el - baseline_ref_med) if mean_el is not None else None
        ex_cases = [
            cid
            for cid, _ in sorted(fb["case_elapsed_pairs"], key=lambda kv: (-kv[1], kv[0]))[
                :example_case_limit
            ]
        ]
        note = (
            f"{ft} occurred {fb['finding_occurrences']} times across n={n_cases_ft} cases"
            + (
                f"; complete cases (n={len(comp_vals)}) are associated with mean elapsed {mean_el:.1f} min "
                f"({delta_med:+.1f} min vs baseline median {baseline_ref_med:.1f} min)."
                if (mean_el is not None and delta_med is not None)
                else "."
            )
        )
        impact_map = {
            lbl: int(fb["impact_counts"].get(lbl, 0))
            for lbl in ALL_IMPACT_LABELS
            if fb["impact_counts"].get(lbl, 0) > 0
        }
        primary_imp = (
            max(
                impact_map.keys(),
                key=lambda lbl: (impact_map[lbl], -ALL_IMPACT_LABELS.index(lbl)),
            )
            if impact_map
            else None
        )
        insuff_ft = n_cases_ft < min_samples
        ft_note = (
            f"{note} (insufficient evidence: n={n_cases_ft} below min={min_samples})"
            if insuff_ft
            else note
        )
        finding_rows.append(
            {
                "finding_type": ft,
                "finding_occurrences": fb["finding_occurrences"],
                "distinct_cases": n_cases_ft,
                "n_complete_cases": len(comp_vals),
                "mean_elapsed_minutes": mean_el,
                "baseline_median_minutes": baseline_ref_med,
                "delta_vs_baseline_median_minutes": delta_med,
                "impact_counts": impact_map,
                "primary_impact": primary_imp,
                "insufficient_evidence": insuff_ft,
                "example_case_ids": ex_cases,
                "event_ids": _unique_preserve(fb["event_ids"]),
                "epistemic_type": "computed statistic",
                "note": ft_note,
            }
        )

    impact_rows: list[dict[str, Any]] = []
    for imp in ALL_IMPACT_LABELS:
        ib = by_impact[imp]
        comp_vals = ib["complete_elapsed"]
        mean_el = float(pd.Series(comp_vals, dtype="float64").mean()) if comp_vals else None
        med_el = (
            float(pd.Series(comp_vals, dtype="float64").quantile(0.50, interpolation="linear"))
            if comp_vals
            else None
        )
        insuff_imp = len(ib["cases"]) < min_samples
        impact_rows.append(
            {
                "impact": imp,
                "case_count": len(ib["cases"]),
                "n_complete_cases": len(comp_vals),
                "mean_elapsed_minutes": mean_el,
                "median_elapsed_minutes": med_el,
                "insufficient_evidence": insuff_imp,
                "example_case_ids": ib["cases"][:example_case_limit],
                "epistemic_type": "computed statistic",
                "note": (
                    f"Impact '{imp}' covers n={len(ib['cases'])} cases (n={len(comp_vals)} complete)"
                    + (f"; insufficient evidence below min={min_samples}." if insuff_imp else ".")
                ),
            }
        )

    candidate_patterns: list[dict[str, Any]] = []
    for path_tup, items in sorted(cand_groups.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        el_vals = [tr.elapsed_minutes for tr, _ in items]
        s = pd.Series(el_vals, dtype="float64")
        mean_el = float(s.mean())
        med_el = float(s.quantile(0.50, interpolation="linear"))
        all_eids = _unique_preserve([eid for tr, _ in items for eid in tr.event_ids])
        insuff_cand = len(items) < min_samples
        candidate_patterns.append(
            {
                "path": list(path_tup),
                "n_cases": len(items),
                "mean_elapsed_minutes": mean_el,
                "median_elapsed_minutes": med_el,
                "baseline_median_minutes": baseline_ref_med,
                "mean_minutes_faster_than_median": baseline_ref_med - mean_el,
                "needs_human_approval": True,
                "insufficient_evidence": insuff_cand,
                "example_case_ids": [tr.case_id for tr, _ in items[:example_case_limit]],
                "event_ids": all_eids,
                "epistemic_type": "computed statistic",
                "note": (
                    f"Candidate beneficial path (n={len(items)} compliant complete cases, zero skipped mandatory controls) "
                    f"is associated with {baseline_ref_med - mean_el:.1f} min shorter turnaround vs baseline median; "
                    + (
                        f"insufficient evidence below min={min_samples}; "
                        if insuff_cand
                        else ""
                    )
                    + "requires explicit human authorization before policy promotion."
                ),
            }
        )

    harmful_patterns: list[dict[str, Any]] = []
    for f_sig, items in sorted(harmful_groups.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        comp_vals = [tr.elapsed_minutes for tr, _ in items if tr.status == "complete"]
        mean_el = float(pd.Series(comp_vals, dtype="float64").mean()) if comp_vals else None
        eids = _unique_preserve([eid for _, c in items for f in c.findings for eid in f.event_ids])
        insuff_harm = len(items) < min_samples
        harmful_patterns.append(
            {
                "finding_signature": list(f_sig),
                "n_cases": len(items),
                "n_complete_cases": len(comp_vals),
                "mean_elapsed_minutes": mean_el,
                "insufficient_evidence": insuff_harm,
                "example_case_ids": [tr.case_id for tr, _ in items[:example_case_limit]],
                "event_ids": eids,
                "epistemic_type": "computed statistic",
                "note": (
                    f"Harmful pattern ({', '.join(f_sig)}) observed in n={len(items)} cases; "
                    + (
                        f"insufficient evidence below min={min_samples}; "
                        if insuff_harm
                        else ""
                    )
                    + "involves skipped mandatory control or uncompliant fast path."
                ),
            }
        )

    cases_needing_review = sorted(c.case_id for c in conf_sorted if c.needs_human_approval)
    cohort_insuff = len(traces) < min_samples
    return {
        "by_finding_type": finding_rows,
        "by_impact": impact_rows,
        "candidate_beneficial_patterns": candidate_patterns,
        "harmful_patterns": harmful_patterns,
        "cases_needing_review": cases_needing_review,
        "insufficient_evidence": cohort_insuff,
        "evidence_note": (
            f"insufficient evidence: n={len(traces)} evaluated cases below min={min_samples}"
            if cohort_insuff
            else f"Evaluated n={len(traces)} cases against frozen baseline median {baseline_ref_med:.1f} min"
        ),
        "epistemic_type": "computed statistic",
    }


def _score_radar_cohort(
    cohort_traces: list[CaseTrace],
    cohort_confs: list[CaseConformance],
    baseline: BaselineStats,
    *,
    events_df: pd.DataFrame | None = None,
    fallback_workloads: list[Any] | None = None,
) -> dict[str, dict[str, Any]]:
    """Compute the 6 normalized [0, 100] radar dimensions cleanly for any trace cohort."""
    comp_traces = [tr for tr in cohort_traces if tr.status == "complete"]
    n_comp = len(comp_traces)
    comp_ids = {tr.case_id for tr in comp_traces}
    comp_confs = [c for c in cohort_confs if c.case_id in comp_ids]

    n_conf_comp = sum(
        1 for c in comp_confs if c.conformance in {"STANDARD", "AUTHORIZED_ALTERNATIVE"}
    )
    dim1_val = (100.0 * n_conf_comp / n_comp) if n_comp > 0 else None

    n_skipped_ctrl = sum(
        1
        for c in comp_confs
        if any(f.finding_type == "SKIPPED_MANDATORY_CONTROL" for f in c.findings)
    )
    dim2_val = (100.0 * (1.0 - n_skipped_ctrl / n_comp)) if n_comp > 0 else None

    n_rework = sum(1 for tr in comp_traces if sum(tr.repeat_counts.values()) > 0)
    dim3_val = (100.0 * (1.0 - n_rework / n_comp)) if n_comp > 0 else None

    n_total_waits = sum(len(tr.waits) for tr in cohort_traces)
    n_delayed_waits = sum(
        1 for c in cohort_confs for f in c.findings if f.finding_type == "QUEUE_DELAY"
    )
    dim4_val = (100.0 * (1.0 - n_delayed_waits / n_total_waits)) if n_total_waits > 0 else None

    base_ref_p50 = (
        baseline.standard_elapsed_minutes.p50
        if baseline.standard_elapsed_minutes is not None
        else baseline.complete_elapsed_minutes.p50
    )
    if comp_traces:
        obs_comp_p50 = float(
            pd.Series([tr.elapsed_minutes for tr in comp_traces], dtype="float64").quantile(
                0.50, interpolation="linear"
            )
        )
        raw_ratio = (base_ref_p50 / obs_comp_p50) if obs_comp_p50 > 0 else 1.0
        dim5_val = 100.0 * min(1.0, raw_ratio)
    else:
        obs_comp_p50 = None
        raw_ratio = None
        dim5_val = None

    actor_counts: dict[str, int] = {}
    if events_df is not None and len(events_df) > 0 and "resource" in events_df.columns:
        cohort_cids = {tr.case_id for tr in cohort_traces}
        ev_sub = events_df[events_df["case_id"].astype(str).str.strip().isin(cohort_cids)]
        step_eids_allowed = {eid for tr in cohort_traces for eid in tr.event_ids}
        # Mirror analytics actor counting (step-level actor assignment by unique activity step).
        ev_by_id: dict[str, str] = {}
        for row in ev_sub[["event_id", "resource"]].to_dict(orient="records"):
            eid = str(row["event_id"]).strip()
            res = row.get("resource")
            if eid in step_eids_allowed and not _is_missing(res):
                ev_by_id[eid] = str(res).strip()
        for tr in cohort_traces:
            seen_per_step = _step_event_id_map(tr)
            for eids in seen_per_step:
                for eid in eids:
                    actor = ev_by_id.get(eid)
                    if actor is not None:
                        actor_counts[actor] = actor_counts.get(actor, 0) + 1
                        break
    elif fallback_workloads:
        actor_counts = {w.actor_id: w.step_count for w in fallback_workloads if w.step_count > 0}

    k_actors = len(actor_counts)
    total_actor_steps = sum(actor_counts.values())
    if k_actors == 0 or total_actor_steps == 0:
        evenness_raw = None
        dim6_val = None
    elif k_actors == 1:
        evenness_raw = 1.0
        dim6_val = 100.0
    else:
        entropy = 0.0
        for cnt in actor_counts.values():
            if cnt > 0:
                p_i = cnt / total_actor_steps
                entropy -= p_i * math.log(p_i)
        evenness_raw = entropy / math.log(k_actors)
        dim6_val = 100.0 * min(1.0, max(0.0, evenness_raw))

    return {
        "sop_conformance": {
            "value": dim1_val,
            "raw_value": (n_conf_comp / n_comp) if n_comp > 0 else None,
            "n": n_comp,
            "inputs": {
                "n_standard_or_authorized_complete": n_conf_comp,
                "n_complete": n_comp,
            },
        },
        "control_adherence": {
            "value": dim2_val,
            "raw_value": (1.0 - n_skipped_ctrl / n_comp) if n_comp > 0 else None,
            "n": n_comp,
            "inputs": {
                "n_complete_with_skipped_control": n_skipped_ctrl,
                "n_complete": n_comp,
            },
        },
        "first_time_right": {
            "value": dim3_val,
            "raw_value": (1.0 - n_rework / n_comp) if n_comp > 0 else None,
            "n": n_comp,
            "inputs": {
                "n_rework_cases": n_rework,
                "n_evaluated_cases": n_comp,
            },
        },
        "queue_compliance": {
            "value": dim4_val,
            "raw_value": (1.0 - n_delayed_waits / n_total_waits) if n_total_waits > 0 else None,
            "n": n_total_waits,
            "inputs": {
                "n_queue_delay_transitions": n_delayed_waits,
                "n_total_transitions": n_total_waits,
            },
        },
        "turnaround_parity": {
            "value": dim5_val,
            "raw_value": raw_ratio,
            "n": n_comp,
            "inputs": {
                "baseline_std_p50_minutes": base_ref_p50,
                "observed_complete_p50_minutes": obs_comp_p50,
                "n_complete": n_comp,
            },
        },
        "resource_evenness": {
            "value": dim6_val,
            "raw_value": evenness_raw,
            "n": total_actor_steps,
            "inputs": {
                "k_actors": k_actors,
                "total_actor_steps": total_actor_steps,
            },
        },
    }


def compute_radar_baseline_scores(
    traces: list[CaseTrace],
    conformances: list[CaseConformance],
    baseline: BaselineStats,
    *,
    events_df: pd.DataFrame | None = None,
) -> dict[str, dict[str, Any]]:
    """Precompute baseline radar reference scores cleanly from public standard/complete cases."""
    std_ids = {c.case_id for c in conformances if c.conformance == "STANDARD"}
    if std_ids:
        base_traces = [tr for tr in traces if tr.case_id in std_ids and tr.status == "complete"]
    else:
        base_traces = [tr for tr in traces if tr.status == "complete"]
    base_ids = {tr.case_id for tr in base_traces}
    base_confs = [c for c in conformances if c.case_id in base_ids]
    return _score_radar_cohort(
        base_traces,
        base_confs,
        baseline,
        events_df=events_df,
        fallback_workloads=None,
    )


def compute_health_radar_view(
    traces: list[CaseTrace],
    conformances: list[CaseConformance],
    analytics: ProcessAnalytics,
    baseline: BaselineStats,
    *,
    events_df: pd.DataFrame | None = None,
    baseline_cohort_scores: dict[str, dict[str, Any]] | None = None,
    min_samples: int = 3,
) -> dict[str, Any]:
    """Compute the 6 normalized [0, 100] process health radar dimensions alongside frozen baseline values."""
    cur_scores = _score_radar_cohort(
        traces,
        conformances,
        baseline,
        events_df=events_df,
        fallback_workloads=analytics.actor_workloads,
    )

    if baseline_cohort_scores is not None:
        base_scores = baseline_cohort_scores
    else:
        base_scores = compute_radar_baseline_scores(
            traces,
            conformances,
            baseline,
            events_df=events_df,
        )

    base_ref_p50 = (
        baseline.standard_elapsed_minutes.p50
        if baseline.standard_elapsed_minutes is not None
        else baseline.complete_elapsed_minutes.p50
    )

    c1 = cur_scores["sop_conformance"]
    b1 = base_scores["sop_conformance"]
    c2 = cur_scores["control_adherence"]
    b2 = base_scores["control_adherence"]
    c3 = cur_scores["first_time_right"]
    b3 = base_scores["first_time_right"]
    c4 = cur_scores["queue_compliance"]
    b4 = base_scores["queue_compliance"]
    c5 = cur_scores["turnaround_parity"]
    b5 = base_scores["turnaround_parity"]
    c6 = cur_scores["resource_evenness"]
    b6 = base_scores["resource_evenness"]

    dimensions = [
        {
            "key": "sop_conformance",
            "label": "SOP Conformance",
            "value": c1["value"],
            "baseline_value": b1["value"],
            "baseline_n": b1["n"],
            "raw_value": c1["raw_value"],
            "unit": "score_0_to_100",
            "n": c1["n"],
            "formula": "100 * (n_standard + n_authorized_alternative) / n_complete",
            "inputs": c1["inputs"],
            "epistemic_type": "computed statistic",
            "note": f"Based on n={c1['n']} completed cases evaluated against SOP and policy rules.",
        },
        {
            "key": "control_adherence",
            "label": "Mandatory Control Adherence",
            "value": c2["value"],
            "baseline_value": b2["value"],
            "baseline_n": b2["n"],
            "raw_value": c2["raw_value"],
            "unit": "score_0_to_100",
            "n": c2["n"],
            "formula": "100 * (1 - n_complete_with_skipped_control / n_complete)",
            "inputs": c2["inputs"],
            "epistemic_type": "computed statistic",
            "note": f"Share of n={c2['n']} complete cases with zero skipped mandatory controls.",
        },
        {
            "key": "first_time_right",
            "label": "First-Time-Right Flow",
            "value": c3["value"],
            "baseline_value": b3["value"],
            "baseline_n": b3["n"],
            "raw_value": c3["raw_value"],
            "unit": "score_0_to_100",
            "n": c3["n"],
            "formula": "100 * (1 - n_rework_cases / n_evaluated_cases)",
            "inputs": c3["inputs"],
            "epistemic_type": "computed statistic",
            "note": f"Complement of rework rate across n={c3['n']} evaluated complete cases.",
        },
        {
            "key": "queue_compliance",
            "label": "Queue Threshold Compliance",
            "value": c4["value"],
            "baseline_value": b4["value"],
            "baseline_n": b4["n"],
            "raw_value": c4["raw_value"],
            "unit": "score_0_to_100",
            "n": c4["n"],
            "formula": "100 * (1 - n_queue_delay_transitions / n_total_transitions)",
            "inputs": c4["inputs"],
            "epistemic_type": "computed statistic",
            "note": (
                f"Share of n={c4['n']} observed wait intervals within frozen baseline "
                f"transition wait threshold."
            ),
        },
        {
            "key": "turnaround_parity",
            "label": "Turnaround Parity",
            "value": c5["value"],
            "baseline_value": b5["value"],
            "baseline_n": b5["n"],
            "raw_value": c5["raw_value"],
            "unit": "score_0_to_100",
            "n": c5["n"],
            "formula": "100 * min(1.0, baseline_std_p50_minutes / observed_complete_p50_minutes)",
            "inputs": c5["inputs"],
            "epistemic_type": "computed statistic",
            "note": f"Compares standard SOP baseline median ({base_ref_p50:.1f} min) to observed median (n={c5['n']}).",
        },
        {
            "key": "resource_evenness",
            "label": "Resource Workload Evenness",
            "value": c6["value"],
            "baseline_value": b6["value"],
            "baseline_n": b6["n"],
            "raw_value": c6["raw_value"],
            "unit": "score_0_to_100",
            "n": c6["n"],
            "formula": "100 * (-sum(p_actor * ln(p_actor)) / ln(k_actors))",
            "inputs": c6["inputs"],
            "epistemic_type": "computed statistic",
            "note": (
                f"Shannon workload evenness across k={c6['inputs']['k_actors']} actors and n={c6['n']} executed steps."
                if c6["inputs"]["k_actors"] > 0
                else "Resource column missing or empty; workload evenness cannot be computed."
            ),
        },
    ]

    for dim in dimensions:
        insuff_dim = dim["value"] is None or int(dim["n"]) < min_samples
        dim["insufficient_evidence"] = insuff_dim
        if insuff_dim and "insufficient evidence" not in str(dim["note"]).casefold():
            dim["note"] = f"insufficient evidence (n={dim['n']} < min={min_samples}): {dim['note']}"

    valid_scores = [float(d["value"]) for d in dimensions if d["value"] is not None]
    valid_base = [float(d["baseline_value"]) for d in dimensions if d["baseline_value"] is not None]
    overall_score = (sum(valid_scores) / len(valid_scores)) if valid_scores else None
    baseline_overall_score = (sum(valid_base) / len(valid_base)) if valid_base else None
    cohort_insuff = overall_score is None or analytics.n_complete_cases < min_samples
    return {
        "dimensions": dimensions,
        "overall_score": overall_score,
        "baseline_overall_score": baseline_overall_score,
        "insufficient_evidence": cohort_insuff,
        "evidence_note": (
            f"insufficient evidence: complete cohort n={analytics.n_complete_cases} below min={min_samples}; baseline polygon anchored to frozen baseline"
            if cohort_insuff
            else f"Evaluated across n={analytics.n_complete_cases} complete cases against frozen baseline reference"
        ),
        "epistemic_type": "computed statistic",
    }


def compute_volume_heatmap_view(
    events_df: pd.DataFrame,
    traces: list[CaseTrace],
    *,
    mode: Literal["weekday_hour", "activity_week"] = "weekday_hour",
    metric: Literal["events", "case_starts", "avg_wait"] = "events",
    min_samples: int = 3,
) -> dict[str, Any]:
    """Compute a deterministic 2D UTC volume/wait grid across weekday/hour or activity/week."""
    if mode == "weekday_hour":
        rows = list(WEEKDAY_LABELS)
        cols = [f"{h:02d}" for h in range(24)]
        bucket_events: dict[tuple[int, int], list[str]] = {}
        bucket_counts: Counter[tuple[int, int]] = Counter()
        bucket_case_starts: Counter[tuple[int, int]] = Counter()
        bucket_waits: dict[tuple[int, int], list[float]] = {}
        bucket_wait_eids: dict[tuple[int, int], list[str]] = {}

        ev_ts_map: dict[str, pd.Timestamp] = {}
        if len(events_df) > 0:
            ts_series = pd.to_datetime(events_df["timestamp"], utc=True)
            eids_col = events_df["event_id"].astype(str).str.strip().tolist()
            for eid_s, ts_val in zip(eids_col, ts_series.tolist()):
                ev_ts_map[eid_s] = ts_val

        for tr in sorted(traces, key=lambda t: t.case_id):
            ts_start = _ts_utc(tr.start_ts)
            cs_key = (int(ts_start.day_of_week), int(ts_start.hour))
            bucket_case_starts[cs_key] += 1
            if metric == "case_starts":
                bucket_counts[cs_key] += 1
                if tr.event_ids:
                    bucket_events.setdefault(cs_key, []).append(tr.event_ids[0])

            end_ts = _ts_utc(tr.end_ts)
            for w in tr.waits:
                if w.from_activity is None:
                    continue
                target_ts = end_ts
                if len(w.event_ids) >= 2 and w.event_ids[1] in ev_ts_map:
                    target_ts = ev_ts_map[w.event_ids[1]]
                elif w.event_ids and w.event_ids[-1] in ev_ts_map:
                    target_ts = ev_ts_map[w.event_ids[-1]]
                w_key = (int(target_ts.day_of_week), int(target_ts.hour))
                bucket_waits.setdefault(w_key, []).append(float(w.minutes))
                bucket_wait_eids.setdefault(w_key, []).extend(w.event_ids)
                if metric == "avg_wait":
                    bucket_counts[w_key] += 1

        if metric == "case_starts":
            total_count = len(traces)
        elif metric == "avg_wait":
            total_count = sum(len(v) for v in bucket_waits.values())
        else:
            if len(events_df) > 0:
                ts_series = pd.to_datetime(events_df["timestamp"], utc=True)
                dow = ts_series.dt.day_of_week.tolist()
                hrs = ts_series.dt.hour.tolist()
                eids = events_df["event_id"].astype(str).tolist()
                for d_i, h_i, eid in sorted(zip(dow, hrs, eids), key=lambda x: (x[0], x[1], x[2])):
                    key = (int(d_i), int(h_i))
                    bucket_counts[key] += 1
                    bucket_events.setdefault(key, []).append(eid)
            total_count = len(events_df)

        cells: list[dict[str, Any]] = []
        max_cell = 0
        max_avg_wait: float | None = None
        for r_idx, r_label in enumerate(rows):
            for c_idx, c_label in enumerate(cols):
                key = (r_idx, c_idx)
                cnt = int(bucket_counts.get(key, 0))
                if cnt > max_cell:
                    max_cell = cnt
                w_vals = bucket_waits.get(key, [])
                avg_w = float(pd.Series(w_vals, dtype="float64").mean()) if w_vals else None
                if avg_w is not None and (max_avg_wait is None or avg_w > max_avg_wait):
                    max_avg_wait = avg_w
                sample_eids = (
                    bucket_wait_eids.get(key, [])
                    if metric == "avg_wait"
                    else bucket_events.get(key, [])
                )
                cells.append(
                    {
                        "row": r_label,
                        "col": c_label,
                        "row_index": r_idx,
                        "col_index": c_idx,
                        "count": cnt,
                        "case_start_count": int(bucket_case_starts.get(key, 0)),
                        "avg_wait_minutes": avg_w,
                        "wait_interval_count": len(w_vals),
                        "insufficient_evidence": (0 < len(w_vals) < min_samples) if metric == "avg_wait" else False,
                        "share": (cnt / total_count) if total_count > 0 else 0.0,
                        "sample_event_ids": _unique_preserve(sample_eids)[:5],
                    }
                )
        return {
            "mode": mode,
            "metric": metric,
            "timezone": "UTC",
            "rows": rows,
            "cols": cols,
            "total_count": total_count,
            "max_cell_count": max_cell,
            "max_avg_wait_minutes": max_avg_wait,
            "cells": cells,
            "n_cases": len(traces),
            "insufficient_evidence": len(traces) < min_samples,
            "evidence_note": (
                f"insufficient evidence: n={len(traces)} cases below min={min_samples}"
                if len(traces) < min_samples
                else f"Observed across n={len(traces)} cases"
            ),
            "epistemic_type": "observed fact" if metric != "avg_wait" else "computed statistic",
        }

    # mode == "activity_week"
    if len(events_df) == 0:
        return {
            "mode": mode,
            "metric": metric,
            "timezone": "UTC",
            "rows": [],
            "cols": [],
            "total_count": 0,
            "max_cell_count": 0,
            "cells": [],
            "epistemic_type": "observed fact",
        }

    df = events_df[["event_id", "case_id", "activity", "timestamp"]].copy()
    ts_utc = pd.to_datetime(df["timestamp"], utc=True)
    iso = ts_utc.dt.isocalendar()
    df["iso_week"] = [f"{int(y):04d}-W{int(w):02d}" for y, w in zip(iso["year"], iso["week"])]
    acts_sorted = sorted(df["activity"].astype(str).unique().tolist())
    weeks_sorted = sorted(df["iso_week"].unique().tolist())

    bucket_eids: dict[tuple[str, str], list[str]] = {}
    bucket_cases: dict[tuple[str, str], set[str]] = {}
    for row in df.sort_values(["activity", "iso_week", "event_id"]).to_dict(orient="records"):
        key = (str(row["activity"]), str(row["iso_week"]))
        bucket_eids.setdefault(key, []).append(str(row["event_id"]))
        bucket_cases.setdefault(key, set()).add(str(row["case_id"]))

    if metric == "case_starts":
        total_count = sum(len(v) for v in bucket_cases.values())
    else:
        total_count = len(df)

    cells_aw: list[dict[str, Any]] = []
    max_cell_aw = 0
    for r_idx, act in enumerate(acts_sorted):
        for c_idx, wk in enumerate(weeks_sorted):
            key = (act, wk)
            cnt = len(bucket_cases.get(key, set())) if metric == "case_starts" else len(bucket_eids.get(key, []))
            if cnt > max_cell_aw:
                max_cell_aw = cnt
            cells_aw.append(
                {
                    "row": act,
                    "col": wk,
                    "row_index": r_idx,
                    "col_index": c_idx,
                    "count": cnt,
                    "share": (cnt / total_count) if total_count > 0 else 0.0,
                    "sample_event_ids": _unique_preserve(bucket_eids.get(key, []))[:5],
                }
            )
    return {
        "mode": mode,
        "metric": metric,
        "timezone": "UTC",
        "rows": acts_sorted,
        "cols": weeks_sorted,
        "total_count": total_count,
        "max_cell_count": max_cell_aw,
        "cells": cells_aw,
        "n_cases": len(traces),
        "insufficient_evidence": len(traces) < min_samples,
        "evidence_note": (
            f"insufficient evidence: n={len(traces)} cases below min={min_samples}"
            if len(traces) < min_samples
            else f"Observed across n={len(traces)} cases"
        ),
        "epistemic_type": "observed fact",
    }


def _select_target_route(
    trace: CaseTrace,
    conformance: CaseConformance,
    profile: DomainProfile,
) -> tuple[str | None, list[str]]:
    """Select canonical SOP route (standard or matched authorized alternative) for sequence diff."""
    if profile.authorized_alternatives and conformance.route_matched:
        for alt in profile.authorized_alternatives:
            if alt.route == conformance.route_matched:
                return alt.route, [s.activity for s in alt.steps]
    if profile.standard_paths:
        std = profile.standard_paths[0]
        return std.route, [s.activity for s in std.steps]
    return None, []


def compute_standard_vs_observed_diff(
    trace: CaseTrace,
    conformance: CaseConformance,
    profile: DomainProfile,
) -> dict[str, Any]:
    """Perform deterministic LCS sequence alignment between target SOP path and observed trace."""
    target_route, expected_path = _select_target_route(trace, conformance, profile)
    observed_path = list(trace.ordered_path)
    controls_norm, _, _, _, _, _ = _sop_structure_sets(profile)
    step_eids = _step_event_id_map(trace)

    exp_n = [_norm(x) for x in expected_path]
    obs_n = [_norm(x) for x in observed_path]
    m, n = len(exp_n), len(obs_n)

    # DP table for LCS length (iterate deterministically)
    dp = [[0] * (n + 1) for _ in range(m + 1)]
    for i in range(m - 1, -1, -1):
        for j in range(n - 1, -1, -1):
            if exp_n[i] == obs_n[j]:
                dp[i][j] = 1 + dp[i + 1][j + 1]
            else:
                dp[i][j] = dp[i + 1][j] if dp[i + 1][j] >= dp[i][j + 1] else dp[i][j + 1]

    exp_norm_set = set(exp_n)
    obs_norm_set = set(obs_n)
    seen_obs_norm: set[str] = set()
    steps: list[dict[str, Any]] = []
    op_counts: Counter[str] = Counter()

    i = j = 0
    step_idx = 0
    while i < m or j < n:
        if i < m and j < n and exp_n[i] == obs_n[j]:
            act = observed_path[j]
            seen_obs_norm.add(obs_n[j])
            steps.append(
                {
                    "index": step_idx,
                    "expected_activity": expected_path[i],
                    "observed_activity": act,
                    "op": "match",
                    "control_label": controls_norm.get(obs_n[j]),
                    "event_ids": list(step_eids[j]),
                }
            )
            op_counts["match"] += 1
            i += 1
            j += 1
            step_idx += 1
        elif j < n and (i == m or dp[i][j + 1] >= dp[i + 1][j]):
            act = observed_path[j]
            act_norm = obs_n[j]
            if act_norm in seen_obs_norm:
                op = "repeated"
            elif act_norm in exp_norm_set:
                op = "reordered"
            else:
                op = "extra"
            seen_obs_norm.add(act_norm)
            steps.append(
                {
                    "index": step_idx,
                    "expected_activity": None,
                    "observed_activity": act,
                    "op": op,
                    "control_label": controls_norm.get(act_norm),
                    "event_ids": list(step_eids[j]),
                }
            )
            op_counts[op] += 1
            j += 1
            step_idx += 1
        else:
            exp_act = expected_path[i]
            exp_act_norm = exp_n[i]
            op = "reordered" if exp_act_norm in obs_norm_set else "missing"
            steps.append(
                {
                    "index": step_idx,
                    "expected_activity": exp_act,
                    "observed_activity": None,
                    "op": op,
                    "control_label": controls_norm.get(exp_act_norm),
                    "event_ids": [],
                }
            )
            op_counts[op] += 1
            i += 1
            step_idx += 1

    return {
        "target_route": target_route,
        "expected_path": expected_path,
        "observed_path": observed_path,
        "steps": steps,
        "summary_counts": {k: op_counts[k] for k in sorted(op_counts.keys())},
        "epistemic_type": "computed statistic",
    }


def compute_case_narrative(
    trace: CaseTrace,
    conformance: CaseConformance,
    baseline: BaselineStats,
) -> dict[str, Any]:
    """Generate a deterministic, evidence-pinned plain-English narrative for a single case."""
    total_proc = sum(p.minutes for p in trace.processing)
    total_wait = sum(w.minutes for w in trace.waits)
    headline = (
        f"Case {trace.case_id}: {conformance.conformance} ({trace.status}) — "
        f"{len(trace.ordered_path)} steps across {trace.elapsed_minutes:.1f} min"
    )

    p1 = (
        f"Executed {len(trace.ordered_path)} steps from {trace.start_ts} to {trace.end_ts} UTC "
        f"(elapsed={trace.elapsed_minutes:.1f} min: processing={total_proc:.1f} min, "
        f"wait={total_wait:.1f} min, reconciliation_gap={trace.reconciliation_gap_minutes:.3f} min)."
    )
    if trace.longest_wait is not None:
        origin = trace.longest_wait.from_activity or "opened_at"
        p1 += (
            f" Longest wait occurred at {origin} -> {trace.longest_wait.to_activity} "
            f"({trace.longest_wait.minutes:.1f} min)."
        )

    base_ref_n = (
        baseline.standard_elapsed_minutes.n
        if baseline.standard_elapsed_minutes is not None
        else baseline.complete_elapsed_minutes.n
    )
    delta_med = trace.elapsed_minutes - conformance.baseline_median_minutes
    direction = "longer" if delta_med >= 0 else "shorter"
    p2 = (
        f"Evaluated as {conformance.conformance} (impact={conformance.impact}, "
        f"needs_human_approval={conformance.needs_human_approval}). "
        f"Observed span is associated with {abs(delta_med):.1f} min {direction} duration than baseline median "
        f"{conformance.baseline_median_minutes:.1f} min (baseline n={base_ref_n})."
    )
    if conformance.route_authorization:
        p2 += f" Recorded route_authorization='{conformance.route_authorization}'."

    if conformance.findings:
        reasons = "; ".join(f"[{f.finding_type}] {f.reason}" for f in conformance.findings)
        p3 = f"Detected {len(conformance.findings)} evidence-backed finding(s): {reasons}"
    else:
        p3 = "Zero conformance or frozen-baseline queue delay findings recorded for this case."

    facts: list[dict[str, Any]] = [
        {
            "key": "case_elapsed_minutes",
            "label": "Observed Case Elapsed Duration",
            "value": trace.elapsed_minutes,
            "unit": "minutes",
            "n": 1,
            "epistemic_type": "computed statistic",
            "formula": "end_ts - start_ts in UTC minutes",
            "note": p1,
            "supporting_case_ids": [trace.case_id],
            "supporting_event_ids": list(trace.event_ids),
        },
        {
            "key": "baseline_median_delta_minutes",
            "label": "Delta vs Baseline Median",
            "value": delta_med,
            "unit": "minutes",
            "n": base_ref_n,
            "epistemic_type": "computed statistic",
            "formula": "case_elapsed_minutes - baseline_median_minutes",
            "note": p2,
            "supporting_case_ids": [trace.case_id],
            "supporting_event_ids": list(trace.event_ids),
        },
    ]
    if trace.longest_wait is not None:
        facts.append(
            {
                "key": "longest_wait_minutes",
                "label": "Longest Single Wait",
                "value": trace.longest_wait.minutes,
                "unit": "minutes",
                "n": 1,
                "epistemic_type": "computed statistic",
                "formula": "max transition wait within trace",
                "note": (
                    f"{trace.longest_wait.from_activity or 'opened_at'} -> "
                    f"{trace.longest_wait.to_activity} ({trace.longest_wait.minutes:.1f} min)"
                ),
                "supporting_case_ids": [trace.case_id],
                "supporting_event_ids": list(trace.longest_wait.event_ids),
            }
        )

    return {
        "headline": headline,
        "paragraphs": [p1, p2, p3],
        "facts": facts,
    }


def query_cases_view(
    traces: list[CaseTrace],
    conformances: list[CaseConformance],
    case_attrs_map: dict[str, dict[str, Any]],
    *,
    finding: str | None = None,
    conformance: str | None = None,
    status: str | None = None,
    impact: str | None = None,
    search: str | None = None,
    sort_by: Literal[
        "case_id",
        "elapsed_minutes",
        "longest_wait_minutes",
        "finding_count",
        "step_count",
        "start_ts",
        "conformance",
    ] = "case_id",
    sort_dir: Literal["asc", "desc"] = "asc",
    page: int = 1,
    page_size: int = 25,
) -> dict[str, Any]:
    """Filter, search, sort deterministically, and paginate case summaries."""
    conf_by_id = {c.case_id: c for c in conformances}

    finding_filter = {_norm(tok) for tok in finding.split(",") if tok.strip()} if finding else None
    conf_filter = {_norm(tok) for tok in conformance.split(",") if tok.strip()} if conformance else None
    status_filter = _norm(status) if status else None
    impact_filter = {_norm(tok) for tok in impact.split(",") if tok.strip()} if impact else None
    search_q = _norm(search) if search else ""

    rows: list[dict[str, Any]] = []
    for tr in traces:
        c = conf_by_id[tr.case_id]
        f_types = [f.finding_type for f in c.findings]
        if finding_filter and not ({_norm(ft) for ft in f_types} & finding_filter):
            continue
        if conf_filter and _norm(c.conformance) not in conf_filter:
            continue
        if status_filter and _norm(tr.status) != status_filter:
            continue
        if impact_filter and _norm(c.impact) not in impact_filter:
            continue

        attrs = case_attrs_map.get(tr.case_id, {})
        if search_q:
            haystack_parts = [
                tr.case_id,
                c.conformance,
                c.impact,
                tr.status,
                *tr.ordered_path,
                *f_types,
                *[str(v) for v in attrs.values() if v is not None],
            ]
            if search_q not in _norm(" ".join(haystack_parts)):
                continue

        longest_w_min = tr.longest_wait.minutes if tr.longest_wait is not None else 0.0
        rows.append(
            {
                "case_id": tr.case_id,
                "status": tr.status,
                "conformance": c.conformance,
                "impact": c.impact,
                "needs_human_approval": c.needs_human_approval,
                "start_ts": tr.start_ts,
                "end_ts": tr.end_ts,
                "elapsed_minutes": tr.elapsed_minutes,
                "baseline_median_minutes": c.baseline_median_minutes,
                "step_count": len(tr.ordered_path),
                "ordered_path": list(tr.ordered_path),
                "longest_wait": asdict(tr.longest_wait) if tr.longest_wait is not None else None,
                "longest_wait_minutes": longest_w_min,
                "finding_count": len(c.findings),
                "finding_types": f_types,
                "rework_repeat_total": int(sum(tr.repeat_counts.values())),
                "route_matched": c.route_matched,
                "route_authorization": c.route_authorization,
                "case_attributes": attrs,
                "event_ids": list(tr.event_ids),
            }
        )

    def _sort_val(item: dict[str, Any]) -> Any:
        val = item.get(sort_by)
        if sort_by == "case_id":
            return str(item["case_id"])
        if sort_by in {"start_ts", "conformance"}:
            return str(val or "")
        return float(val) if val is not None else 0.0

    # Deterministic primary sort + ascending case_id secondary tie-break.
    if sort_dir == "desc":
        if sort_by in {"case_id", "start_ts", "conformance"}:
            rows.sort(key=lambda r: r["case_id"])
            rows.sort(key=_sort_val, reverse=True)
        else:
            rows.sort(key=lambda r: (-_sort_val(r), r["case_id"]))
    else:
        rows.sort(key=lambda r: (_sort_val(r), r["case_id"]))

    total_items = len(rows)
    total_pages = max(1, math.ceil(total_items / page_size)) if page_size > 0 else 1
    start_idx = (page - 1) * page_size
    end_idx = start_idx + page_size

    return {
        "total_items": total_items,
        "total_pages": total_pages,
        "page": page,
        "page_size": page_size,
        "sort_by": sort_by,
        "sort_dir": sort_dir,
        "items": rows[start_idx:end_idx],
    }


def compute_case_detail_view(
    case_id: str,
    traces: list[CaseTrace],
    conformances: list[CaseConformance],
    events_df: pd.DataFrame,
    profile: DomainProfile,
    baseline: BaselineStats,
    case_attrs_map: dict[str, dict[str, Any]],
) -> dict[str, Any] | None:
    """Assemble full forensic view for a single case_id, or return None if absent."""
    trace = next((tr for tr in traces if tr.case_id == case_id), None)
    if trace is None:
        return None
    conf = next(c for c in conformances if c.case_id == case_id)

    case_events_df = events_df[events_df["case_id"].astype(str).str.strip() == case_id]
    event_order = {eid: idx for idx, eid in enumerate(trace.event_ids)}
    ev_records = case_events_df.to_dict(orient="records")
    ev_records.sort(key=lambda r: event_order.get(str(r.get("event_id", "")).strip(), 10**9))

    events_out: list[dict[str, Any]] = []
    for r in ev_records:
        raw_attrs = r.get("attributes")
        clean_attrs = (
            {str(k): _json_safe(v) for k, v in raw_attrs.items()}
            if isinstance(raw_attrs, dict)
            else {}
        )
        events_out.append(
            {
                "event_id": str(r.get("event_id", "")).strip(),
                "case_id": case_id,
                "activity": str(r.get("activity", "")).strip(),
                "timestamp": _json_safe(r.get("timestamp")),
                "resource": _json_safe(r.get("resource")),
                "lifecycle": _json_safe(r.get("lifecycle")),
                "attributes": clean_attrs,
            }
        )

    return {
        "case_id": case_id,
        "trace": trace.to_dict(),
        "conformance": asdict(conf),
        "case_attributes": case_attrs_map.get(case_id, {}),
        "events": events_out,
        "narrative": compute_case_narrative(trace, conf, baseline),
        "standard_vs_observed_diff": compute_standard_vs_observed_diff(trace, conf, profile),
    }


class _ListBuffer:
    """In-memory text sink supporting csv.writer without importing io."""

    def __init__(self) -> None:
        self._parts: list[str] = []

    def write(self, text: str) -> int:
        self._parts.append(text)
        return len(text)

    def getvalue(self) -> str:
        return "".join(self._parts)


def compute_unseen_batch_view(
    traces: list[CaseTrace],
    conformances: list[CaseConformance],
    quality_summary: dict[str, Any],
    baseline: BaselineStats,
    assumptions: ViewAssumptions,
    *,
    processing_ms: float = 0.0,
) -> dict[str, Any]:
    """Assemble unseen-batch per-case conformance rows, summary metrics, and CSV/JSON exports."""
    del assumptions  # Assumptions already reflected cleanly in meta and conformances.
    conf_by_id = {c.case_id: c for c in conformances}
    sorted_traces = sorted(traces, key=lambda t: t.case_id)

    rows: list[dict[str, Any]] = []
    conf_counts: Counter[str] = Counter()
    finding_counts: Counter[str] = Counter()
    unknown_acts: set[str] = set()
    complete_elapsed: list[float] = []

    for tr in sorted_traces:
        c = conf_by_id[tr.case_id]
        conf_counts[c.conformance] += 1
        if tr.status == "complete":
            complete_elapsed.append(tr.elapsed_minutes)

        f_dicts: list[dict[str, Any]] = []
        for f in c.findings:
            finding_counts[f.finding_type] += 1
            if f.finding_type == "UNKNOWN_ACTIVITY":
                unknown_acts.add(f.observed)
            f_dicts.append(asdict(f))

        lw_payload = (
            {
                "from": tr.longest_wait.from_activity,
                "to": tr.longest_wait.to_activity,
                "minutes": tr.longest_wait.minutes,
                "event_ids": list(tr.longest_wait.event_ids),
            }
            if tr.longest_wait is not None
            else None
        )

        rows.append(
            {
                "case_id": tr.case_id,
                "ordered_path": list(tr.ordered_path),
                "elapsed_minutes": tr.elapsed_minutes,
                "longest_wait": lw_payload,
                "status": tr.status,
                "conformance": c.conformance,
                "impact": c.impact,
                "needs_human_approval": c.needs_human_approval,
                "findings": f_dicts,
                "evidence": {
                    "event_ids": list(tr.event_ids),
                    "reconciliation_gap_minutes": tr.reconciliation_gap_minutes,
                    "clock_anomalies": [asdict(a) for a in tr.clock_anomalies],
                },
            }
        )

    n_total = len(sorted_traces)
    n_comp = len(complete_elapsed)
    batch_med = (
        float(pd.Series(complete_elapsed, dtype="float64").quantile(0.50, interpolation="linear"))
        if complete_elapsed
        else None
    )
    baseline_med = (
        baseline.standard_elapsed_minutes.p50
        if baseline.standard_elapsed_minutes is not None
        else baseline.complete_elapsed_minutes.p50
    )

    batch_summary = {
        "mode": "apply",
        "n_cases": n_total,
        "n_complete_cases": n_comp,
        "n_incomplete_cases": n_total - n_comp,
        "conformance_counts": {k: conf_counts[k] for k in sorted(conf_counts.keys())},
        "finding_counts": {ft: int(finding_counts.get(ft, 0)) for ft in ALL_FINDING_TYPES},
        "unknown_activities": sorted(unknown_acts),
        "batch_complete_median_minutes": batch_med,
        "baseline_reference_median_minutes": baseline_med,
        "median_delta_vs_baseline_minutes": (
            (batch_med - baseline_med) if batch_med is not None else None
        ),
        "processing_ms": round(float(processing_ms), 3),
        "epistemic_type": "computed statistic",
    }

    csv_buf = _ListBuffer()
    writer = csv.writer(csv_buf, lineterminator="\n")
    writer.writerow(
        [
            "case_id",
            "status",
            "conformance",
            "impact",
            "needs_human_approval",
            "elapsed_minutes",
            "step_count",
            "ordered_path",
            "longest_wait_from",
            "longest_wait_to",
            "longest_wait_minutes",
            "finding_count",
            "finding_types",
            "event_ids",
        ]
    )
    for row in rows:
        lw = row["longest_wait"]
        writer.writerow(
            [
                row["case_id"],
                row["status"],
                row["conformance"],
                row["impact"],
                row["needs_human_approval"],
                f"{row['elapsed_minutes']:.6f}",
                len(row["ordered_path"]),
                "|".join(row["ordered_path"]),
                (lw["from"] or "") if lw else "",
                lw["to"] if lw else "",
                f"{lw['minutes']:.6f}" if lw else "",
                len(row["findings"]),
                "|".join(f["finding_type"] for f in row["findings"]),
                "|".join(row["evidence"]["event_ids"]),
            ]
        )

    exports = {
        "csv": csv_buf.getvalue(),
        "json": json.dumps(
            {
                "rows": rows,
                "quality_summary": quality_summary,
                "batch_summary": batch_summary,
            },
            indent=2,
            ensure_ascii=False,
        ),
    }

    return {
        "rows": rows,
        "quality_summary": quality_summary,
        "batch_summary": batch_summary,
        "exports": exports,
    }


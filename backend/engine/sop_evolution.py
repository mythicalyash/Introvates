"""Pure-pandas desire-path candidate detection and versioned SOP overlay helpers (zero I/O).

Detects unauthorized-but-compliant fast paths exceeding a derived minimum sample
threshold, ranks candidates by cases * median_minutes_saved with bootstrap
quantification and supporting event_ids, constructs versioned DomainProfile
overlays without mutating workbook rules, and generates deterministic diffs and
Markdown changelogs.
"""

from __future__ import annotations

from collections import Counter
import copy
from dataclasses import asdict, dataclass
import hashlib
import math
from typing import Any

import numpy as np
import pandas as pd

from engine.conformance import BaselineStats, CaseConformance
from engine.optimize import (
    OptimizationAssumptions,
    determine_cost_assumptions,
)
from engine.reconstruct import CaseTrace
from profile import AuthorizedAlternative, DomainProfile, SopStep

_DISQUALIFYING_FINDINGS: frozenset[str] = frozenset(
    {
        "SKIPPED_MANDATORY_CONTROL",
        "REWORK_LOOP",
        "REPEATED_APPROVAL",
        "OUT_OF_ORDER",
        "EXTRA_ACTIVITY",
        "UNKNOWN_ACTIVITY",
    }
)


def _norm(value: Any) -> str:
    """Normalize arbitrary strings cleanly for case-insensitive comparisons."""
    if value is None:
        return ""
    return " ".join(str(value).strip().split()).casefold()


def _unique_preserve(items: list[str]) -> list[str]:
    """Deduplicate strings deterministically while preserving first-seen order."""
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            out.append(item)
    return out


def derive_candidate_min_support(n_cases: int, min_share: float = 0.04) -> int:
    """Derive minimum case support for SOP desire-path candidacy monotonically from N."""
    if n_cases <= 0:
        return 2
    return max(2, math.ceil(min_share * n_cases))


def candidate_id_for_path(path: list[str] | tuple[str, ...]) -> str:
    """Compute a deterministic identifier for an ordered activity path."""
    digest = hashlib.sha256("|".join(path).encode("utf-8")).hexdigest()[:12]
    return f"dp_{digest}"


@dataclass(frozen=True)
class AdoptedDesireRoute:
    """Adopted alternative route stored in a versioned SOP overlay."""

    candidate_id: str
    route_name: str
    path: list[str]
    adopted_in_version: str
    adopted_at_utc: str
    n_supporting_cases: int
    median_minutes_saved: float
    total_minutes_saved: float
    reason: str | None
    author: str | None
    supporting_case_ids: list[str]
    supporting_event_ids: list[str]


@dataclass(frozen=True)
class RejectedGuardrail:
    """Human-rejected desire-path candidate recorded so the path remains flagged."""

    candidate_id: str
    path: list[str]
    reason: str
    rejected_at_utc: str
    author: str | None
    n_supporting_cases: int
    supporting_case_ids: list[str]
    supporting_event_ids: list[str]


def detect_desire_path_candidates(
    traces: list[CaseTrace],
    conformances: list[CaseConformance],
    baseline: BaselineStats,
    profile: DomainProfile,
    *,
    min_variant_share: float = 0.04,
    rejected_guardrails: list[RejectedGuardrail] | None = None,
    optimization_assumptions: OptimizationAssumptions | None = None,
    bootstrap_seed: int = 42,
    n_bootstrap: int = 500,
) -> dict[str, Any]:
    """Detect and rank unauthorized-but-compliant faster variants backed by evidence."""
    opt_cfg = optimization_assumptions or OptimizationAssumptions()
    cost_info = determine_cost_assumptions(profile, traces, opt_cfg)
    rejected_by_id = {g.candidate_id: g for g in (rejected_guardrails or [])}

    complete_traces = sorted(
        [t for t in traces if t.status == "complete"],
        key=lambda t: t.case_id,
    )
    n_total = len(traces)
    n_complete = len(complete_traces)
    min_support = derive_candidate_min_support(n_total, min_variant_share)
    baseline_med = (
        baseline.standard_elapsed_minutes.p50
        if baseline.standard_elapsed_minutes is not None
        else baseline.complete_elapsed_minutes.p50
    )
    mand_norms = {_norm(m.activity) for m in (profile.mandatory_controls or [])}
    conf_by_cid = {c.case_id: c for c in conformances}

    # Group DEVIATING complete cases by ordered_path.
    dev_groups: dict[tuple[str, ...], list[tuple[CaseTrace, CaseConformance]]] = {}
    for tr in complete_traces:
        c = conf_by_cid.get(tr.case_id)
        if c is None or c.conformance != "DEVIATING":
            continue
        dev_groups.setdefault(tuple(tr.ordered_path), []).append((tr, c))

    eligible: list[dict[str, Any]] = []
    below_threshold: list[dict[str, Any]] = []
    rejected_list: list[dict[str, Any]] = []
    excluded_mandatory = 0
    excluded_rework_or_defect = 0
    excluded_not_faster = 0

    rng = np.random.default_rng(bootstrap_seed)

    for path_tup, items in dev_groups.items():
        path_norms = {_norm(a) for a in path_tup}
        if mand_norms and not mand_norms.issubset(path_norms):
            excluded_mandatory += 1
            continue

        all_ftypes = {f.finding_type for _, c in items for f in c.findings}
        if "SKIPPED_MANDATORY_CONTROL" in all_ftypes:
            excluded_mandatory += 1
            continue
        if all_ftypes & _DISQUALIFYING_FINDINGS:
            excluded_rework_or_defect += 1
            continue

        el_vals = np.asarray([tr.elapsed_minutes for tr, _ in items], dtype=np.float64)
        var_med = float(np.quantile(el_vals, 0.50, method="linear"))
        var_mean = float(np.mean(el_vals))
        var_p90 = float(np.quantile(el_vals, 0.90, method="linear"))

        if var_med >= baseline_med:
            excluded_not_faster += 1
            continue

        freq = len(items)
        med_saved_per_case = float(baseline_med - var_med)
        mean_saved_per_case = float(baseline_med - var_mean)
        total_cases_x_min = float(freq * med_saved_per_case)

        # Deterministic seeded bootstrap CI on median minutes saved vs baseline median
        idx_mat = rng.integers(0, freq, size=(n_bootstrap, freq))
        boot_meds = np.quantile(el_vals[idx_mat], 0.50, axis=1, method="linear")
        boot_saved = baseline_med - boot_meds
        ci_lo, ci_hi = np.quantile(boot_saved, [0.025, 0.975], method="linear")

        share_comp = (freq / n_complete) if n_complete > 0 else 0.0
        annual_cases_equiv = share_comp * cost_info.cases_per_year
        annual_hours_saved = (med_saved_per_case / 60.0) * annual_cases_equiv
        annual_cost_savings = annual_hours_saved * cost_info.cost_rate_per_hour

        cid = candidate_id_for_path(path_tup)
        case_ids = [tr.case_id for tr, _ in items]
        event_ids = _unique_preserve([eid for tr, _ in items for eid in tr.event_ids])
        confidence = "high" if freq >= 20 else ("medium" if freq >= max(min_support, 8) else "low")

        insufficient = freq < min_support
        guardrail = rejected_by_id.get(cid)

        entry = {
            "candidate_id": cid,
            "path": list(path_tup),
            "frequency": freq,
            "share_of_complete_cases": share_comp,
            "insufficient_evidence": insufficient,
            "rejected": guardrail is not None,
            "guardrail": asdict(guardrail) if guardrail is not None else None,
            "baseline_median_minutes": baseline_med,
            "variant_median_minutes": var_med,
            "variant_mean_minutes": var_mean,
            "variant_p90_minutes": var_p90,
            "median_minutes_saved_per_case": med_saved_per_case,
            "mean_minutes_saved_per_case": mean_saved_per_case,
            "cases_x_minutes_saved": total_cases_x_min,
            "median_saved_ci_95": [float(ci_lo), float(ci_hi)],
            "projected_benefit": {
                "annual_equivalent_cases": annual_cases_equiv,
                "annual_hours_saved": annual_hours_saved,
                "annual_cost_savings": annual_cost_savings,
                "cost_assumptions": asdict(cost_info),
            },
            "evidence": {
                "sample_size_n": freq,
                "min_support_threshold": min_support,
                "mandatory_controls_satisfied": sorted(
                    m.activity for m in (profile.mandatory_controls or [])
                ),
                "example_case_ids": case_ids[:10],
                "all_case_ids": case_ids,
                "event_ids": event_ids[:80],
            },
            "confidence": confidence,
            "epistemic_type": "computed statistic",
            "summary": (
                f"Unauthorized-but-compliant path (n={freq} cases, all mandatory controls satisfied, "
                f"median {var_med:.1f} min vs baseline median {baseline_med:.1f} min) is associated with "
                f"{med_saved_per_case:.1f} min/case faster turnaround "
                f"(cases * minutes_saved = {total_cases_x_min:.1f} min)."
            ),
            "caveat": (
                "Shorter turnaround on unapproved shortcuts may reflect lower case complexity or "
                "external routing selection; requires human governance sign-off before SOP promotion."
            ),
        }

        if guardrail is not None:
            rejected_list.append(entry)
        elif insufficient:
            below_threshold.append(entry)
        else:
            eligible.append(entry)

    eligible.sort(key=lambda c: (-c["cases_x_minutes_saved"], -c["frequency"], tuple(c["path"])))
    below_threshold.sort(key=lambda c: (-c["frequency"], tuple(c["path"])))
    rejected_list.sort(key=lambda c: (-c["cases_x_minutes_saved"], -c["frequency"], tuple(c["path"])))

    ranked_eligible = [{"rank": idx, **c} for idx, c in enumerate(eligible, start=1)]
    return {
        "support_rule": (
            f"min_support = max(2, ceil({min_variant_share} * n_cases)) = {min_support} cases "
            f"(evaluated across n={n_total} total / n={n_complete} complete cases)."
        ),
        "min_support_threshold": min_support,
        "ranking_rule": "Ranked descending by frequency * (baseline_median_minutes - variant_median_minutes).",
        "candidates": ranked_eligible,
        "below_threshold_candidates": below_threshold,
        "rejected_candidates": rejected_list,
        "excluded_variant_counts": {
            "skipped_mandatory_control": excluded_mandatory,
            "rework_or_structural_defect": excluded_rework_or_defect,
            "not_faster_than_baseline_median": excluded_not_faster,
        },
        "epistemic_type": "computed statistic",
    }


def apply_sop_adoption_overlay(
    base_profile: DomainProfile,
    adopted_routes: list[AdoptedDesireRoute],
    *,
    version_label: str,
) -> DomainProfile:
    """Create a new versioned DomainProfile overlay without mutating original workbook rules."""
    overlay_profile = copy.deepcopy(base_profile)
    overlay_profile.profile_version = version_label

    if not adopted_routes:
        return overlay_profile

    mand_norms = {_norm(m.activity) for m in (base_profile.mandatory_controls or [])}
    existing_alts = list(overlay_profile.authorized_alternatives or [])
    for ar in adopted_routes:
        steps = [
            SopStep(
                sequence=idx,
                activity=act,
                control="Mandatory" if _norm(act) in mand_norms else "Required",
                cell_ref=None,
            )
            for idx, act in enumerate(ar.path, start=1)
        ]
        existing_alts.append(
            AuthorizedAlternative(
                route=ar.route_name,
                steps=steps,
                authorization_rule=None,
                cell_ref=f"overlay:{version_label}:{ar.candidate_id}",
            )
        )
    overlay_profile.authorized_alternatives = existing_alts
    overlay_profile.verify_provenance()
    return overlay_profile


def conformance_class_counts(conformances: list[CaseConformance]) -> dict[str, int]:
    """Summarize deterministic case counts per conformance class."""
    c = Counter(res.conformance for res in conformances)
    return {
        "STANDARD": int(c.get("STANDARD", 0)),
        "AUTHORIZED_ALTERNATIVE": int(c.get("AUTHORIZED_ALTERNATIVE", 0)),
        "DEVIATING": int(c.get("DEVIATING", 0)),
        "INCOMPLETE": int(c.get("INCOMPLETE", 0)),
    }


def render_sop_changelog_markdown(
    *,
    domain_id: str,
    version: str,
    parent_version: str | None,
    action: str,
    timestamp_utc: str,
    summary_text: str,
    route_path: list[str] | None = None,
    evidence: dict[str, Any] | None = None,
    reason: str | None = None,
    author: str | None = None,
    before_counts: dict[str, int] | None = None,
    after_counts: dict[str, int] | None = None,
) -> str:
    """Generate deterministic Markdown changelog for a versioned SOP change."""
    lines = [
        f"### SOP {version} (`{action}`) — `{domain_id}`",
        "",
        f"- **Timestamp (UTC):** `{timestamp_utc}`",
        f"- **Parent Version:** `{parent_version or 'none'}`",
        f"- **Summary:** {summary_text}",
    ]
    if author:
        lines.append(f"- **Author:** `{author}`")
    if reason:
        lines.append(f"- **Rationale:** {reason}")
    if route_path:
        lines.append(f"- **Path:** `{' -> '.join(route_path)}`")
    if evidence:
        lines.append(
            f"- **Evidence:** `n={evidence.get('sample_size_n', 0)}` cases, "
            f"median saved `{evidence.get('median_minutes_saved', 0.0):.1f}` min/case, "
            f"sample cases `{', '.join(evidence.get('example_case_ids', [])[:5])}`, "
            f"sample events `{', '.join(evidence.get('event_ids', [])[:6])}`"
        )
    if before_counts is not None and after_counts is not None:
        lines.append(
            "- **Conformance Shift:** "
            f"`STANDARD`: {before_counts.get('STANDARD', 0)} -> {after_counts.get('STANDARD', 0)} | "
            f"`AUTHORIZED_ALTERNATIVE`: {before_counts.get('AUTHORIZED_ALTERNATIVE', 0)} -> {after_counts.get('AUTHORIZED_ALTERNATIVE', 0)} | "
            f"`DEVIATING`: {before_counts.get('DEVIATING', 0)} -> {after_counts.get('DEVIATING', 0)} | "
            f"`INCOMPLETE`: {before_counts.get('INCOMPLETE', 0)} -> {after_counts.get('INCOMPLETE', 0)}"
        )
    return "\n".join(lines) + "\n"


def compute_sop_diff_payload(
    *,
    domain_id: str,
    from_version: str,
    to_version: str,
    from_adopted: list[AdoptedDesireRoute],
    to_adopted: list[AdoptedDesireRoute],
    from_counts: dict[str, int],
    to_counts: dict[str, int],
    guardrails: list[RejectedGuardrail],
    base_profile: DomainProfile,
) -> dict[str, Any]:
    """Compute structural JSON diff and Markdown changelog between two SOP versions."""
    from_ids = {r.candidate_id: r for r in from_adopted}
    to_ids = {r.candidate_id: r for r in to_adopted}

    added = [asdict(to_ids[cid]) for cid in sorted(to_ids.keys() - from_ids.keys())]
    removed = [asdict(from_ids[cid]) for cid in sorted(from_ids.keys() - to_ids.keys())]
    unchanged_adopted = [asdict(to_ids[cid]) for cid in sorted(from_ids.keys() & to_ids.keys())]

    base_routes = [
        {"route": r.route, "steps": [s.activity for s in r.steps]}
        for r in (base_profile.standard_paths or [])
    ] + [
        {"route": a.route, "steps": [s.activity for s in a.steps]}
        for a in (base_profile.authorized_alternatives or [])
    ]

    deltas = {
        k: int(to_counts.get(k, 0)) - int(from_counts.get(k, 0))
        for k in ("STANDARD", "AUTHORIZED_ALTERNATIVE", "DEVIATING", "INCOMPLETE")
    }

    md_lines = [
        f"## SOP Diff `{from_version}` -> `{to_version}` (`{domain_id}`)",
        "",
        f"- **Base Workbook Routes Unchanged:** `{len(base_routes)}`",
        f"- **Added Adopted Desire Paths:** `{len(added)}`",
        f"- **Removed / Reverted Desire Paths:** `{len(removed)}`",
        f"- **Active Rejected Guardrails:** `{len(guardrails)}`",
        "",
        "### Conformance Count Deltas",
        "",
        "| Class | From | To | Delta |",
        "| :--- | ---: | ---: | ---: |",
    ]
    for cls in ("STANDARD", "AUTHORIZED_ALTERNATIVE", "DEVIATING", "INCOMPLETE"):
        md_lines.append(
            f"| `{cls}` | {from_counts.get(cls, 0)} | {to_counts.get(cls, 0)} | {deltas[cls]:+d} |"
        )
    if added:
        md_lines.extend(["", "### Added Desire Paths"])
        for r in added:
            md_lines.append(f"- `{r['candidate_id']}`: `{' -> '.join(r['path'])}` (n={r['n_supporting_cases']})")
    if removed:
        md_lines.extend(["", "### Reverted Desire Paths"])
        for r in removed:
            md_lines.append(f"- `{r['candidate_id']}`: `{' -> '.join(r['path'])}`")

    return {
        "from_version": from_version,
        "to_version": to_version,
        "base_workbook_routes": base_routes,
        "added_routes": added,
        "removed_routes": removed,
        "unchanged_adopted_routes": unchanged_adopted,
        "guardrails": [asdict(g) for g in guardrails],
        "from_conformance_counts": from_counts,
        "to_conformance_counts": to_counts,
        "conformance_count_deltas": deltas,
        "changelog_md": "\n".join(md_lines) + "\n",
        "epistemic_type": "computed statistic",
    }

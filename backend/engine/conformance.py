"""Pure-pandas conformance engine and frozen baseline statistics (zero I/O).

Evaluates reconstructed ``CaseTrace`` records against a ``DomainProfile``
(standard SOP, authorized alternatives, mandatory controls) and a frozen
``BaselineStats`` artifact fitted strictly on complete public cases.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import json
import re
from typing import Any, Literal

import pandas as pd

from engine.reconstruct import CaseTrace, reconstruct_log
from profile import DomainProfile

ConformanceLabel = Literal[
    "STANDARD",
    "AUTHORIZED_ALTERNATIVE",
    "DEVIATING",
    "INCOMPLETE",
]

FindingType = Literal[
    "SKIPPED_MANDATORY_CONTROL",
    "REPEATED_APPROVAL",
    "REWORK_LOOP",
    "OUT_OF_ORDER",
    "EXTRA_ACTIVITY",
    "UNKNOWN_ACTIVITY",
    "QUEUE_DELAY",
    "UNAUTHORIZED_FAST_PATH",
]

ImpactLabel = Literal[
    "harmful",
    "beneficial",
    "candidate_beneficial",
    "investigate",
    "neutral",
]

_STRUCTURAL_FINDINGS: frozenset[str] = frozenset(
    {
        "SKIPPED_MANDATORY_CONTROL",
        "REPEATED_APPROVAL",
        "REWORK_LOOP",
        "OUT_OF_ORDER",
        "EXTRA_ACTIVITY",
        "UNKNOWN_ACTIVITY",
        "UNAUTHORIZED_FAST_PATH",
    }
)


def _norm(value: Any) -> str:
    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value).strip()).casefold()


@dataclass(frozen=True)
class DistributionStats:
    """Empirical summary quantiles and sample size computed via pandas."""

    n: int
    min: float
    p25: float
    p50: float
    p75: float
    p90: float
    max: float
    mean: float

    @classmethod
    def from_values(cls, values: list[float]) -> DistributionStats:
        """Compute deterministic distribution summary over float values."""
        if not values:
            raise ValueError("Cannot compute DistributionStats over an empty list.")
        s = pd.Series(values, dtype="float64")
        return cls(
            n=int(len(s)),
            min=float(s.min()),
            p25=float(s.quantile(0.25, interpolation="linear")),
            p50=float(s.quantile(0.50, interpolation="linear")),
            p75=float(s.quantile(0.75, interpolation="linear")),
            p90=float(s.quantile(0.90, interpolation="linear")),
            max=float(s.max()),
            mean=float(s.mean()),
        )


@dataclass
class BaselineStats:
    """Frozen baseline statistics fitted on public complete cases."""

    schema_version: str
    domain_id: str | None
    sop_digest: str | None
    fitted_at_utc: str
    n_total_cases: int
    n_complete_cases: int
    n_incomplete_cases: int
    complete_elapsed_minutes: DistributionStats
    standard_elapsed_minutes: DistributionStats | None
    global_transition_wait: DistributionStats
    transition_waits: dict[str, DistributionStats]
    activity_processing: dict[str, DistributionStats]
    epistemic_type: str = "computed statistic"

    def to_dict(self) -> dict[str, Any]:
        """Serialize frozen baseline to a deterministic JSON-compatible dictionary."""
        return asdict(self)

    def to_json(self, indent: int = 2) -> str:
        """Serialize frozen baseline deterministically to JSON."""
        return json.dumps(self.to_dict(), indent=indent, ensure_ascii=False)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> BaselineStats:
        """Reconstruct frozen BaselineStats from a plain JSON dictionary."""
        std_el = data.get("standard_elapsed_minutes")
        return cls(
            schema_version=data["schema_version"],
            domain_id=data.get("domain_id"),
            sop_digest=data.get("sop_digest"),
            fitted_at_utc=data["fitted_at_utc"],
            n_total_cases=int(data["n_total_cases"]),
            n_complete_cases=int(data["n_complete_cases"]),
            n_incomplete_cases=int(data["n_incomplete_cases"]),
            complete_elapsed_minutes=DistributionStats(**data["complete_elapsed_minutes"]),
            standard_elapsed_minutes=(
                DistributionStats(**std_el) if std_el is not None else None
            ),
            global_transition_wait=DistributionStats(**data["global_transition_wait"]),
            transition_waits={
                k: DistributionStats(**v)
                for k, v in sorted(data["transition_waits"].items())
            },
            activity_processing={
                k: DistributionStats(**v)
                for k, v in sorted(data["activity_processing"].items())
            },
            epistemic_type=data.get("epistemic_type", "computed statistic"),
        )

    @classmethod
    def from_json(cls, raw_json: str) -> BaselineStats:
        """Deserialize frozen BaselineStats from JSON string."""
        return cls.from_dict(json.loads(raw_json))


@dataclass(frozen=True)
class ConformanceAssumptions:
    """Explicit, UI-editable assumptions for approval labels and queue thresholds."""

    approval_activities: list[str] | None = None
    allow_missing_approval_activities: bool = False
    wait_delay_percentile: Literal["p90", "p75"] = "p90"
    min_transition_samples: int = 3
    baseline_median_scope: Literal["standard_only", "all_complete"] = "standard_only"
    epistemic_type: str = "assumption"


@dataclass(frozen=True)
class ConformanceFinding:
    """Single evidence-backed finding attached to a case conformance summary."""

    finding_type: FindingType
    expected: str
    observed: str
    reason: str
    event_ids: list[str]
    epistemic_type: str = "observed fact"


@dataclass
class CaseConformance:
    """Multi-label conformance and impact summary for a single reconstructed case."""

    case_id: str
    conformance: ConformanceLabel
    impact: ImpactLabel
    needs_human_approval: bool
    findings: list[ConformanceFinding] = field(default_factory=list)
    route_matched: str | None = None
    route_authorization: str | None = None
    elapsed_minutes: float = 0.0
    baseline_median_minutes: float | None = None
    epistemic_type: str = "computed statistic"

    def to_dict(self) -> dict[str, Any]:
        """Serialize case conformance output to plain JSON-compatible dict."""
        return asdict(self)


def fit_baseline(
    traces_or_df: list[CaseTrace] | pd.DataFrame,
    profile: DomainProfile,
    *,
    cases: pd.DataFrame | None = None,
    fitted_at_utc: str = "1970-01-01T00:00:00+00:00",
) -> BaselineStats:
    """Fit frozen baseline distributions strictly over complete public cases."""
    if isinstance(traces_or_df, pd.DataFrame):
        traces = reconstruct_log(traces_or_df, profile, cases=cases)
    else:
        traces = list(traces_or_df)

    complete = [t for t in traces if t.status == "complete"]
    incomplete = [t for t in traces if t.status == "incomplete"]
    if not complete:
        raise ValueError("Cannot fit baseline with zero complete cases.")

    std_sequences: set[tuple[str, ...]] = set()
    if profile.standard_paths:
        for rt in profile.standard_paths:
            std_sequences.add(tuple(_norm(s.activity) for s in rt.steps))

    complete_elapsed = [t.elapsed_minutes for t in complete]
    std_elapsed = [
        t.elapsed_minutes
        for t in complete
        if tuple(_norm(a) for a in t.ordered_path) in std_sequences
    ]

    trans_buckets: dict[str, list[float]] = {}
    all_waits: list[float] = []
    proc_buckets: dict[str, list[float]] = {}

    for t in complete:
        for w in t.waits:
            key = f"{w.from_activity or '__OPENED__'} -> {w.to_activity}"
            trans_buckets.setdefault(key, []).append(w.minutes)
            all_waits.append(w.minutes)
        for p in t.processing:
            proc_buckets.setdefault(p.activity, []).append(p.minutes)

    if not all_waits:
        raise ValueError("Cannot fit baseline transition waits: no waits present in complete cases.")

    return BaselineStats(
        schema_version=profile.schema_version,
        domain_id=profile.domain_id,
        sop_digest=profile.sop_digest,
        fitted_at_utc=fitted_at_utc,
        n_total_cases=len(traces),
        n_complete_cases=len(complete),
        n_incomplete_cases=len(incomplete),
        complete_elapsed_minutes=DistributionStats.from_values(complete_elapsed),
        standard_elapsed_minutes=(
            DistributionStats.from_values(std_elapsed) if std_elapsed else None
        ),
        global_transition_wait=DistributionStats.from_values(all_waits),
        transition_waits={
            k: DistributionStats.from_values(trans_buckets[k])
            for k in sorted(trans_buckets.keys())
        },
        activity_processing={
            k: DistributionStats.from_values(proc_buckets[k])
            for k in sorted(proc_buckets.keys())
        },
    )


def _step_event_id_map(trace: CaseTrace) -> list[list[str]]:
    """Map each step index in trace.ordered_path to its supporting event_ids."""
    if len(trace.processing) == len(trace.ordered_path):
        return [list(p.event_ids) for p in trace.processing]

    # Fallback alignment when unpaired Start/Complete steps exist.
    proc_iter = iter(trace.processing)
    next_proc = next(proc_iter, None)
    unpaired_by_act: dict[str, list[list[str]]] = {}
    for anom in trace.clock_anomalies:
        if anom.anomaly_type in {"unpaired_start", "unpaired_complete"}:
            unpaired_by_act.setdefault(_norm(anom.activity), []).append(list(anom.event_ids))

    result: list[list[str]] = []
    for act in trace.ordered_path:
        if next_proc is not None and _norm(next_proc.activity) == _norm(act):
            result.append(list(next_proc.event_ids))
            next_proc = next(proc_iter, None)
        else:
            q = unpaired_by_act.get(_norm(act), [])
            result.append(q.pop(0) if q else list(trace.event_ids))
    return result


def _extract_auth_map(
    cases: pd.DataFrame | None,
    profile: DomainProfile,
    case_ids: set[str],
) -> tuple[str | None, str | None, dict[str, str]]:
    """Extract route authorization field/value rules and per-case values from Cases."""
    cond_field: str | None = None
    cond_value: str | None = None
    if profile.authorized_alternatives:
        for alt in profile.authorized_alternatives:
            if alt.authorization_rule is not None:
                cond_field = alt.authorization_rule.condition_field
                cond_value = alt.authorization_rule.condition_value
                break

    if cases is None or len(cases) == 0 or cond_field is None:
        return cond_field, cond_value, {}

    col_by_norm = {_norm(c): str(c) for c in cases.columns}
    auth_col = col_by_norm.get(_norm(cond_field))
    if auth_col is None:
        return cond_field, cond_value, {}

    case_col: str | None = None
    if profile.lifecycle_definition:
        for pk in profile.lifecycle_definition.pairing_keys:
            if _norm(pk) in col_by_norm:
                case_col = col_by_norm[_norm(pk)]
                break

    if case_col is None:
        best_ov = 0.0
        for c in cases.columns:
            vals = {str(v).strip() for v in cases[c].dropna().tolist()}
            if vals:
                ov = len(vals & case_ids) / len(vals)
                if ov > best_ov:
                    best_ov = ov
                    case_col = str(c)
        if best_ov < 0.50:
            case_col = None

    if case_col is None:
        return cond_field, cond_value, {}

    auth_map: dict[str, str] = {}
    for cid, aval in zip(cases[case_col].tolist(), cases[auth_col].tolist()):
        if cid is not None and aval is not None and not pd.isna(cid) and not pd.isna(aval):
            auth_map[str(cid).strip()] = str(aval).strip()
    return cond_field, cond_value, auth_map


def _determine_approval_set(
    profile: DomainProfile, assumptions: ConformanceAssumptions
) -> set[str]:
    """Determine approval_activities strictly from profile or explicit Assumption."""
    if assumptions.approval_activities is not None:
        return {_norm(a) for a in assumptions.approval_activities}
    if profile.approval_activities is not None:
        return {_norm(a) for a in profile.approval_activities}
    if assumptions.allow_missing_approval_activities:
        return set()
    raise ValueError(
        "DomainProfile.approval_activities is missing and no ConformanceAssumptions.approval_activities "
        "was supplied; provide explicit approval_activities or set allow_missing_approval_activities=True."
    )


def evaluate_case_conformance(
    trace: CaseTrace,
    baseline: BaselineStats,
    profile: DomainProfile,
    *,
    route_authorization: str | None = None,
    assumptions: ConformanceAssumptions | None = None,
) -> CaseConformance:
    """Evaluate multi-label SOP conformance and frozen-baseline queue delays for one case."""
    if not profile.standard_paths:
        raise ValueError("DomainProfile.standard_paths is missing; cannot check SOP conformance.")

    cfg = assumptions or ConformanceAssumptions()
    approval_set = _determine_approval_set(profile, cfg)

    std_routes = profile.standard_paths
    alt_routes = profile.authorized_alternatives or []

    std_steps_list = [[s.activity for s in rt.steps] for rt in std_routes]
    alt_steps_list = [(alt.route, [s.activity for s in alt.steps], alt.authorization_rule) for alt in alt_routes]

    std_vocab = {_norm(a) for steps in std_steps_list for a in steps}
    alt_vocab = {_norm(a) for _, steps, _ in alt_steps_list for a in steps}
    alt_only_vocab = alt_vocab - std_vocab
    allowed_vocab = std_vocab | alt_vocab

    mandatory_items = sorted(
        (m.activity, m.control) for m in (profile.mandatory_controls or [])
    )
    mandatory_norm_set = {_norm(act) for act, _ in mandatory_items}

    # Determine authorization status for alternative routes.
    auth_rule = next(
        (ar for _, _, ar in alt_steps_list if ar is not None), None
    )
    expected_auth_val = auth_rule.condition_value if auth_rule is not None else None
    route_auth_valid = (
        expected_auth_val is not None
        and route_authorization is not None
        and _norm(route_authorization) == _norm(expected_auth_val)
    )

    step_eids = _step_event_id_map(trace)
    observed_norm = [_norm(a) for a in trace.ordered_path]
    observed_norm_set = set(observed_norm)

    findings: list[ConformanceFinding] = []

    # 1. SKIPPED_MANDATORY_CONTROL (only on completed cases per Policy P4)
    if trace.status == "complete":
        for act_name, ctrl_label in mandatory_items:
            if _norm(act_name) not in observed_norm_set:
                findings.append(
                    ConformanceFinding(
                        finding_type="SKIPPED_MANDATORY_CONTROL",
                        expected=f"{act_name} (control={ctrl_label})",
                        observed="omitted",
                        reason=f"Mandatory control '{act_name}' was skipped in completed case.",
                        event_ids=list(trace.event_ids),
                        epistemic_type="observed fact",
                    )
                )

    # 2. EXTRA_ACTIVITY (outside SOP) and UNKNOWN_ACTIVITY (absent from SOP + fitted baseline)
    baseline_act_vocab: set[str] = {_norm(a) for a in baseline.activity_processing.keys()}
    for t_key in baseline.transition_waits.keys():
        if " -> " in t_key:
            left_act, right_act = t_key.split(" -> ", 1)
            if left_act != "__OPENED__":
                baseline_act_vocab.add(_norm(left_act))
            baseline_act_vocab.add(_norm(right_act))

    for idx, act in enumerate(trace.ordered_path):
        act_norm = _norm(act)
        if act_norm not in allowed_vocab:
            findings.append(
                ConformanceFinding(
                    finding_type="EXTRA_ACTIVITY",
                    expected="activity in defined SOP routes",
                    observed=act,
                    reason=f"Observed step {idx + 1} activity '{act}' is not in the workbook SOP.",
                    event_ids=list(step_eids[idx]),
                    epistemic_type="observed fact",
                )
            )
            if act_norm not in baseline_act_vocab:
                findings.append(
                    ConformanceFinding(
                        finding_type="UNKNOWN_ACTIVITY",
                        expected="activity present in domain SOP or fitted baseline",
                        observed=act,
                        reason=(
                            f"Observed step {idx + 1} activity '{act}' has not been observed "
                            f"in the domain SOP or frozen baseline vocabulary."
                        ),
                        event_ids=list(step_eids[idx]),
                        epistemic_type="observed fact",
                    )
                )

    # 3. REPEATED_APPROVAL and REWORK_LOOP
    first_idx_by_act: dict[str, int] = {}
    for idx, act in enumerate(trace.ordered_path):
        na = _norm(act)
        if na not in first_idx_by_act:
            first_idx_by_act[na] = idx
            continue
        prev_idx = first_idx_by_act[na]
        span_eids: list[str] = []
        seen_eid: set[str] = set()
        for j in range(prev_idx, idx + 1):
            for eid in step_eids[j]:
                if eid not in seen_eid:
                    seen_eid.add(eid)
                    span_eids.append(eid)

        if na in approval_set:
            findings.append(
                ConformanceFinding(
                    finding_type="REPEATED_APPROVAL",
                    expected=f"single execution of '{act}'",
                    observed=f"repeated at step {idx + 1} (prior step {prev_idx + 1})",
                    reason=f"Approval activity '{act}' repeated at step {idx + 1} after step {prev_idx + 1}.",
                    event_ids=span_eids,
                    epistemic_type="observed fact",
                )
            )
        else:
            findings.append(
                ConformanceFinding(
                    finding_type="REWORK_LOOP",
                    expected=f"no revisit of '{act}'",
                    observed=f"revisited '{act}' at step {idx + 1} (first at step {prev_idx + 1})",
                    reason=f"Activity '{act}' revisited at step {idx + 1} forming a loop from step {prev_idx + 1}.",
                    event_ids=span_eids,
                    epistemic_type="observed fact",
                )
            )

    # 4. OUT_OF_ORDER (checked on first-occurrence sequence against reference route)
    matched_alt_name: str | None = None
    matched_alt_steps: list[str] | None = None
    matched_alt_rule: AuthorizationRule | None = None
    matched_alt_found = False
    matched_alt_auth_valid = False
    for alt_name, alt_steps, alt_rule in alt_steps_list:
        if tuple(observed_norm) == tuple(_norm(s) for s in alt_steps):
            rule_ok = (
                True
                if alt_rule is None
                else (
                    route_authorization is not None
                    and _norm(route_authorization) == _norm(alt_rule.condition_value)
                )
            )
            if not matched_alt_found or rule_ok:
                matched_alt_name = alt_name
                matched_alt_steps = alt_steps
                matched_alt_rule = alt_rule
                matched_alt_found = True
                matched_alt_auth_valid = rule_ok
            if rule_ok:
                break

    uses_alt_vocab = any(_norm(a) in alt_only_vocab for a in trace.ordered_path)
    if matched_alt_steps is not None and matched_alt_auth_valid:
        ref_steps = matched_alt_steps
    elif uses_alt_vocab and alt_steps_list and route_auth_valid:
        ref_steps = alt_steps_list[0][1]
    else:
        ref_steps = std_steps_list[0]

    ref_pos = {_norm(act): pos for pos, act in enumerate(ref_steps)}
    max_pos = -1
    max_act = ""
    max_eids: list[str] = []
    seen_for_order: set[str] = set()
    for idx, act in enumerate(trace.ordered_path):
        na = _norm(act)
        if na in seen_for_order or na not in ref_pos:
            continue
        seen_for_order.add(na)
        pos = ref_pos[na]
        if pos < max_pos:
            findings.append(
                ConformanceFinding(
                    finding_type="OUT_OF_ORDER",
                    expected=f"'{act}' (step {pos + 1}) before '{max_act}' (step {max_pos + 1})",
                    observed=f"'{max_act}' preceded '{act}'",
                    reason=f"Activity '{act}' (SOP position {pos + 1}) executed after later step '{max_act}' (position {max_pos + 1}).",
                    event_ids=max_eids + list(step_eids[idx]),
                    epistemic_type="observed fact",
                )
            )
        else:
            max_pos = pos
            max_act = act
            max_eids = list(step_eids[idx])

    # 5. UNAUTHORIZED_FAST_PATH
    if matched_alt_found and not matched_alt_auth_valid:
        expected_rule_str = (
            f"{matched_alt_rule.condition_field}={matched_alt_rule.condition_value}"
            if matched_alt_rule is not None
            else "route_authorization=Approved"
        )
        findings.append(
            ConformanceFinding(
                finding_type="UNAUTHORIZED_FAST_PATH",
                expected=expected_rule_str,
                observed=f"{route_authorization or 'missing'} on '{matched_alt_name}'",
                reason=(
                    f"Alternative path '{matched_alt_name}' executed without valid authorization "
                    f"({route_authorization or 'missing'})."
                ),
                event_ids=list(trace.event_ids),
                epistemic_type="observed fact",
            )
        )
    elif uses_alt_vocab and not matched_alt_found and not route_auth_valid:
        alt_eids: list[str] = []
        alt_names_used: list[str] = []
        for idx, act in enumerate(trace.ordered_path):
            if _norm(act) in alt_only_vocab:
                alt_names_used.append(act)
                alt_eids.extend(step_eids[idx])
        findings.append(
            ConformanceFinding(
                finding_type="UNAUTHORIZED_FAST_PATH",
                expected=f"{auth_rule.condition_field if auth_rule else 'route_authorization'}={expected_auth_val or 'Approved'}",
                observed=f"{route_authorization or 'missing'} with {', '.join(sorted(set(alt_names_used)))}",
                reason=(
                    f"Alternative path activity ({', '.join(sorted(set(alt_names_used)))}) executed without "
                    f"valid authorization ({route_authorization or 'missing'})."
                ),
                event_ids=alt_eids,
                epistemic_type="observed fact",
            )
        )
    elif trace.status == "complete":
        matches_std = any(
            tuple(observed_norm) == tuple(_norm(s) for s in steps) for steps in std_steps_list
        )
        if not matches_std and not (matched_alt_found and matched_alt_auth_valid):
            # Check for omitted non-mandatory (Required) Standard SOP steps.
            skipped_required = [
                s
                for s in std_steps_list[0]
                if _norm(s) not in mandatory_norm_set and _norm(s) not in observed_norm_set
            ]
            if skipped_required and not uses_alt_vocab:
                findings.append(
                    ConformanceFinding(
                        finding_type="UNAUTHORIZED_FAST_PATH",
                        expected="full Standard SOP or authorized alternative",
                        observed=f"omitted non-mandatory step(s): {', '.join(skipped_required)}",
                        reason=(
                            f"Case omitted required non-mandatory SOP step(s) ({', '.join(skipped_required)}) "
                            f"without an authorized alternative."
                        ),
                        event_ids=list(trace.event_ids),
                        epistemic_type="observed fact",
                    )
                )

    # 6. QUEUE_DELAY against frozen BaselineStats
    pct_field = cfg.wait_delay_percentile
    for w in trace.waits:
        t_key = f"{w.from_activity or '__OPENED__'} -> {w.to_activity}"
        stat = baseline.transition_waits.get(t_key)
        if stat is not None and stat.n >= cfg.min_transition_samples:
            threshold = getattr(stat, pct_field)
            source_desc = f"baseline transition {pct_field} (n={stat.n})"
        else:
            stat = baseline.global_transition_wait
            threshold = getattr(stat, pct_field)
            source_desc = f"fallback_global_transition_{pct_field} (n={stat.n})"

        if w.minutes > threshold:
            findings.append(
                ConformanceFinding(
                    finding_type="QUEUE_DELAY",
                    expected=f"<= {threshold:.2f} min ({source_desc})",
                    observed=f"{w.minutes:.2f} min",
                    reason=(
                        f"Transition '{t_key}' waited {w.minutes:.2f} min, exceeding "
                        f"{source_desc} threshold of {threshold:.2f} min."
                    ),
                    event_ids=list(w.event_ids),
                    epistemic_type="computed statistic",
                )
            )

    # Conformance label (control-flow + authorization + mandatory controls)
    has_structural = any(f.finding_type in _STRUCTURAL_FINDINGS for f in findings)
    matches_any_std = any(
        tuple(observed_norm) == tuple(_norm(s) for s in steps) for steps in std_steps_list
    )

    conformance_label: ConformanceLabel
    route_matched: str | None = None
    if trace.status == "incomplete":
        conformance_label = "INCOMPLETE"
    elif matches_any_std and not has_structural:
        conformance_label = "STANDARD"
        route_matched = std_routes[0].route
    elif matched_alt_found and matched_alt_auth_valid and not has_structural:
        conformance_label = "AUTHORIZED_ALTERNATIVE"
        route_matched = matched_alt_name
    else:
        conformance_label = "DEVIATING"

    # Baseline median reference
    if (
        cfg.baseline_median_scope == "standard_only"
        and baseline.standard_elapsed_minutes is not None
    ):
        baseline_median = baseline.standard_elapsed_minutes.p50
    else:
        baseline_median = baseline.complete_elapsed_minutes.p50

    # Impact classification
    has_skipped_mandatory = any(
        f.finding_type == "SKIPPED_MANDATORY_CONTROL" for f in findings
    )
    has_unauth = any(
        f.finding_type == "UNAUTHORIZED_FAST_PATH" for f in findings
    )
    faster_than_median = trace.elapsed_minutes < baseline_median

    impact: ImpactLabel
    needs_human_approval = False
    if has_skipped_mandatory:
        impact = "harmful"
    elif has_unauth:
        if trace.status == "complete" and not has_skipped_mandatory and faster_than_median:
            impact = "candidate_beneficial"
            needs_human_approval = True
        else:
            impact = "harmful"
    elif conformance_label == "AUTHORIZED_ALTERNATIVE":
        impact = "beneficial" if faster_than_median else "neutral"
    elif findings:
        impact = "investigate"
    else:
        impact = "neutral"

    return CaseConformance(
        case_id=trace.case_id,
        conformance=conformance_label,
        impact=impact,
        needs_human_approval=needs_human_approval,
        findings=findings,
        route_matched=route_matched,
        route_authorization=route_authorization,
        elapsed_minutes=trace.elapsed_minutes,
        baseline_median_minutes=baseline_median,
    )


def evaluate_log_conformance(
    traces: list[CaseTrace],
    baseline: BaselineStats,
    profile: DomainProfile,
    *,
    cases: pd.DataFrame | None = None,
    assumptions: ConformanceAssumptions | None = None,
) -> list[CaseConformance]:
    """Evaluate conformance for a deterministic sorted list of reconstructed traces."""
    case_ids = {t.case_id for t in traces}
    _, _, auth_map = _extract_auth_map(cases, profile, case_ids)
    results = [
        evaluate_case_conformance(
            tr,
            baseline,
            profile,
            route_authorization=auth_map.get(tr.case_id),
            assumptions=assumptions,
        )
        for tr in sorted(traces, key=lambda x: x.case_id)
    ]
    return results


def apply_baseline(
    traces_or_df: list[CaseTrace] | pd.DataFrame,
    baseline: BaselineStats,
    profile: DomainProfile,
    *,
    cases: pd.DataFrame | None = None,
    assumptions: ConformanceAssumptions | None = None,
) -> list[CaseConformance]:
    """Apply a frozen BaselineStats artifact to traces or canonical events without refitting."""
    if isinstance(traces_or_df, pd.DataFrame):
        traces = reconstruct_log(traces_or_df, profile, cases=cases)
    else:
        traces = list(traces_or_df)
    return evaluate_log_conformance(
        traces, baseline, profile, cases=cases, assumptions=assumptions
    )

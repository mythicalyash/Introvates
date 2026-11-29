"""Pure-pandas process analytics engine (zero I/O, zero global mutable state).

Computes directly-follows graphs (DFGs), delay bottlenecks, trace variants,
rework burden, resource/actor workloads, handoffs, and weekly trends across
fit (baseline dataset) and apply (frozen baseline on unseen batch) modes.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import asdict, dataclass
import json
import math
from typing import Any, Literal

import pandas as pd

from engine.conformance import (
    BaselineStats,
    CaseConformance,
    ConformanceAssumptions,
    _step_event_id_map,
    apply_baseline,
    fit_baseline,
)
from engine.reconstruct import (
    ActivityProcessing,
    CaseTrace,
    TransitionWait,
    reconstruct_log,
)
from profile import DomainProfile


def _norm(value: Any) -> str:
    """Normalize text for case-insensitive activity and key matching."""
    if value is None:
        return ""
    return " ".join(str(value).strip().split()).casefold()


def _series_quantiles(values: list[float]) -> tuple[float, float, float]:
    """Compute (mean, median, p90) deterministically via pandas Series."""
    s = pd.Series(values, dtype="float64")
    return (
        float(s.mean()),
        float(s.quantile(0.50, interpolation="linear")),
        float(s.quantile(0.90, interpolation="linear")),
    )


def _unique_preserve(items: list[str]) -> list[str]:
    """Deduplicate string IDs deterministically while preserving order."""
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            out.append(item)
    return out


def _ts_utc(value: Any) -> pd.Timestamp:
    """Parse an ISO timestamp string or Timestamp into canonical UTC."""
    ts = pd.Timestamp(value)
    if ts.tzinfo is None:
        return ts.tz_localize("UTC")
    return ts.tz_convert("UTC")


@dataclass(frozen=True)
class AnalyticsAssumptions:
    """Explicit user-editable assumptions controlling analytics thresholds."""

    min_variant_share: float = 0.04
    min_absolute_variant_cases: int = 2
    min_transition_samples: int = 3
    example_case_limit: int = 5
    epistemic_type: str = "assumption"


@dataclass(frozen=True)
class StartNodeWait:
    """Wait distribution from case anchor timestamp to first observed step."""

    activity: str
    frequency: int
    mean_wait_minutes: float
    median_wait_minutes: float
    p90_wait_minutes: float
    total_delay_minutes: float
    example_case_ids: list[str]
    event_ids: list[str]


@dataclass(frozen=True)
class DfgNode:
    """Activity node inside the observed directly-follows graph."""

    activity: str
    frequency: int
    case_count: int
    start_frequency: int
    end_frequency: int
    mean_processing_minutes: float | None
    median_processing_minutes: float | None
    p90_processing_minutes: float | None
    total_processing_minutes: float
    mean_initial_wait_minutes: float | None
    p90_initial_wait_minutes: float | None
    event_ids: list[str]


@dataclass(frozen=True)
class DfgEdge:
    """Directed edge between adjacent steps in reconstructed case paths."""

    from_activity: str
    to_activity: str
    frequency: int
    case_count: int
    mean_wait_minutes: float
    median_wait_minutes: float
    p90_wait_minutes: float
    total_delay_minutes: float
    baseline_p90_wait_minutes: float | None
    exceeds_baseline_p90: bool | None
    example_case_ids: list[str]
    event_ids: list[str]


@dataclass(frozen=True)
class BottleneckEntry:
    """Transition ranked by total accumulated wait minutes (frequency * mean_wait)."""

    rank: int
    from_activity: str
    to_activity: str
    frequency: int
    mean_wait_minutes: float
    p90_wait_minutes: float
    total_delay_minutes: float
    baseline_p90_wait_minutes: float | None
    example_case_ids: list[str]
    event_ids: list[str]
    insufficient_evidence: bool = False
    evidence_note: str | None = None
    epistemic_type: str = "computed statistic"


@dataclass(frozen=True)
class VariantSummary:
    """Observed sequence variant aggregated deterministically with evidence threshold."""

    variant_id: str
    path: list[str]
    frequency: int
    share_of_cases: float
    conformance: str
    conformance_breakdown: dict[str, int]
    mean_elapsed_minutes: float | None
    median_elapsed_minutes: float | None
    observed_span_mean_minutes: float
    insufficient_evidence: bool
    evidence_note: str
    example_case_ids: list[str]


@dataclass(frozen=True)
class ReworkSummary:
    """Direct repeated-step duration burden across evaluated complete cases."""

    n_evaluated_cases: int
    n_rework_cases: int
    rework_rate: float
    total_extra_minutes: float
    mean_extra_minutes_per_rework_case: float | None
    per_activity_repeat_counts: dict[str, int]
    example_case_ids: list[str]
    event_ids: list[str]
    epistemic_type: str = "computed statistic"


@dataclass(frozen=True)
class ActorStepWorkload:
    """Correlational workload and wait association per actor or (actor, step)."""

    actor_id: str
    activity: str | None
    step_count: int
    case_count: int
    total_processing_minutes: float
    mean_processing_minutes: float | None
    incoming_wait_count: int
    total_incoming_wait_minutes: float
    mean_incoming_wait_minutes: float | None
    p90_incoming_wait_minutes: float | None
    outgoing_handoff_count: int
    mean_outgoing_handoff_minutes: float | None
    event_ids: list[str]
    note: str


@dataclass(frozen=True)
class ResourceHandoff:
    """Directed handoff between distinct consecutive step actors."""

    from_actor: str
    to_actor: str
    frequency: int
    total_wait_minutes: float
    mean_wait_minutes: float
    p90_wait_minutes: float
    example_case_ids: list[str]
    event_ids: list[str]
    note: str


@dataclass(frozen=True)
class WeeklyTrendPoint:
    """Weekly ISO-UTC throughput, elapsed turnaround, wait, and rework trend."""

    week_start_utc: str
    iso_week: str
    opened_cases: int
    completed_throughput: int
    mean_elapsed_minutes: float | None
    median_elapsed_minutes: float | None
    transition_count: int
    mean_wait_minutes: float | None
    p90_wait_minutes: float | None
    conformance_counts: dict[str, int]
    rework_cases: int = 0
    rework_rate: float | None = None
    insufficient_evidence: bool = False
    evidence_note: str | None = None


@dataclass
class ProcessAnalytics:
    """Full deterministic process analytics output for fit or apply mode."""

    mode: Literal["fit", "apply"]
    domain_id: str | None
    n_total_cases: int
    n_complete_cases: int
    n_incomplete_cases: int
    min_variant_cases_threshold: int
    baseline_reference: BaselineStats
    start_node_waits: list[StartNodeWait]
    dfg_nodes: list[DfgNode]
    dfg_edges: list[DfgEdge]
    bottlenecks: list[BottleneckEntry]
    variants: list[VariantSummary]
    rework: ReworkSummary
    actor_workloads: list[ActorStepWorkload]
    actor_step_workloads: list[ActorStepWorkload]
    handoffs: list[ResourceHandoff]
    weekly_trends: list[WeeklyTrendPoint]
    batch_vs_baseline: dict[str, Any] | None
    epistemic_type: str = "computed statistic"

    def to_dict(self) -> dict[str, Any]:
        """Serialize analytics bundle to a plain JSON-compatible dictionary."""
        return asdict(self)

    def to_json(self, indent: int = 2) -> str:
        """Serialize analytics bundle deterministically to JSON."""
        return json.dumps(self.to_dict(), indent=indent, ensure_ascii=False)


def derive_min_variant_cases(
    n_cases: int,
    assumptions: AnalyticsAssumptions | None = None,
) -> int:
    """Derive minimum variant sample threshold monotonically from dataset size."""
    cfg = assumptions or AnalyticsAssumptions()
    if n_cases <= 0:
        return cfg.min_absolute_variant_cases
    return max(cfg.min_absolute_variant_cases, math.ceil(cfg.min_variant_share * n_cases))


def _align_trace_steps(
    trace: CaseTrace,
) -> tuple[
    list[list[str]],
    list[ActivityProcessing | None],
    list[TransitionWait | None],
    TransitionWait | None,
]:
    """Align step indices in trace.ordered_path with processing and wait objects."""
    step_eids = _step_event_id_map(trace)
    n_steps = len(trace.ordered_path)

    proc_matched: list[ActivityProcessing | None] = [None] * n_steps
    proc_idx = 0
    for idx, act in enumerate(trace.ordered_path):
        if proc_idx < len(trace.processing) and _norm(trace.processing[proc_idx].activity) == _norm(act):
            proc_matched[idx] = trace.processing[proc_idx]
            proc_idx += 1

    init_wait: TransitionWait | None = None
    non_init_waits: list[TransitionWait] = []
    for w in trace.waits:
        if w.from_activity is None:
            if init_wait is None:
                init_wait = w
        else:
            non_init_waits.append(w)

    incoming_waits: list[TransitionWait | None] = [None] * n_steps
    w_idx = 0
    for idx in range(1, n_steps):
        if w_idx >= len(non_init_waits):
            break
        cand = non_init_waits[w_idx]
        if _norm(cand.from_activity) == _norm(trace.ordered_path[idx - 1]) and _norm(
            cand.to_activity
        ) == _norm(trace.ordered_path[idx]):
            incoming_waits[idx] = cand
            w_idx += 1

    return step_eids, proc_matched, incoming_waits, init_wait


def compute_dfg(
    traces: list[CaseTrace],
    events_df: pd.DataFrame | None = None,
    *,
    baseline: BaselineStats | None = None,
    example_case_limit: int = 5,
) -> tuple[list[DfgNode], list[DfgEdge], list[StartNodeWait]]:
    """Compute DFG nodes, directed edges, and start-anchor waits via pandas."""
    del events_df  # All frequencies, waits, processing, and event_ids reside cleanly in CaseTrace.
    sorted_traces = sorted(traces, key=lambda t: t.case_id)

    node_freq: Counter[str] = Counter()
    node_cases: dict[str, set[str]] = {}
    node_start_freq: Counter[str] = Counter()
    node_end_freq: Counter[str] = Counter()
    node_proc_vals: dict[str, list[float]] = {}
    node_event_ids: dict[str, list[str]] = {}

    start_wait_vals: dict[str, list[float]] = {}
    start_wait_cases: dict[str, dict[str, float]] = {}
    start_wait_eids: dict[str, list[str]] = {}

    edge_freq: Counter[tuple[str, str]] = Counter()
    edge_cases: dict[tuple[str, str], set[str]] = {}
    edge_wait_vals: dict[tuple[str, str], list[float]] = {}
    edge_case_max_wait: dict[tuple[str, str], dict[str, float]] = {}
    edge_eids: dict[tuple[str, str], list[str]] = {}

    for tr in sorted_traces:
        if not tr.ordered_path:
            continue
        step_eids, proc_matched, incoming_waits, init_wait = _align_trace_steps(tr)

        first_act = tr.ordered_path[0]
        last_act = tr.ordered_path[-1]
        node_start_freq[first_act] += 1
        node_end_freq[last_act] += 1

        if init_wait is not None:
            start_wait_vals.setdefault(first_act, []).append(init_wait.minutes)
            prev_max = start_wait_cases.setdefault(first_act, {}).get(tr.case_id)
            if prev_max is None or init_wait.minutes > prev_max:
                start_wait_cases[first_act][tr.case_id] = init_wait.minutes
            start_wait_eids.setdefault(first_act, []).extend(init_wait.event_ids)

        for idx, act in enumerate(tr.ordered_path):
            node_freq[act] += 1
            node_cases.setdefault(act, set()).add(tr.case_id)
            node_event_ids.setdefault(act, []).extend(step_eids[idx])
            proc = proc_matched[idx]
            if proc is not None:
                node_proc_vals.setdefault(act, []).append(proc.minutes)

            if idx > 0:
                edge_key = (tr.ordered_path[idx - 1], act)
                edge_freq[edge_key] += 1
                edge_cases.setdefault(edge_key, set()).add(tr.case_id)
                w = incoming_waits[idx]
                if w is not None:
                    edge_wait_vals.setdefault(edge_key, []).append(w.minutes)
                    prev_edge_max = edge_case_max_wait.setdefault(edge_key, {}).get(tr.case_id)
                    if prev_edge_max is None or w.minutes > prev_edge_max:
                        edge_case_max_wait[edge_key][tr.case_id] = w.minutes
                    edge_eids.setdefault(edge_key, []).extend(w.event_ids)
                else:
                    edge_case_max_wait.setdefault(edge_key, {}).setdefault(tr.case_id, 0.0)
                    edge_eids.setdefault(edge_key, []).extend(step_eids[idx - 1] + step_eids[idx])

    start_node_waits: list[StartNodeWait] = []
    start_wait_lookup: dict[str, StartNodeWait] = {}
    for act in sorted(start_wait_vals.keys()):
        vals = start_wait_vals[act]
        mean_w, med_w, p90_w = _series_quantiles(vals)
        freq = len(vals)
        top_cases = [
            cid
            for cid, _ in sorted(
                start_wait_cases[act].items(), key=lambda item: (-item[1], item[0])
            )[:example_case_limit]
        ]
        snw = StartNodeWait(
            activity=act,
            frequency=freq,
            mean_wait_minutes=mean_w,
            median_wait_minutes=med_w,
            p90_wait_minutes=p90_w,
            total_delay_minutes=float(freq) * mean_w,
            example_case_ids=top_cases,
            event_ids=_unique_preserve(start_wait_eids[act]),
        )
        start_node_waits.append(snw)
        start_wait_lookup[act] = snw

    dfg_nodes: list[DfgNode] = []
    for act in sorted(node_freq.keys(), key=lambda a: (-node_freq[a], a)):
        proc_vals = node_proc_vals.get(act, [])
        if proc_vals:
            mean_p, med_p, p90_p = _series_quantiles(proc_vals)
            total_p = float(pd.Series(proc_vals, dtype="float64").sum())
        else:
            mean_p = med_p = p90_p = None
            total_p = 0.0
        snw = start_wait_lookup.get(act)
        dfg_nodes.append(
            DfgNode(
                activity=act,
                frequency=node_freq[act],
                case_count=len(node_cases[act]),
                start_frequency=node_start_freq[act],
                end_frequency=node_end_freq[act],
                mean_processing_minutes=mean_p,
                median_processing_minutes=med_p,
                p90_processing_minutes=p90_p,
                total_processing_minutes=total_p,
                mean_initial_wait_minutes=snw.mean_wait_minutes if snw else None,
                p90_initial_wait_minutes=snw.p90_wait_minutes if snw else None,
                event_ids=_unique_preserve(node_event_ids[act]),
            )
        )

    dfg_edges: list[DfgEdge] = []
    for edge_key in sorted(edge_freq.keys(), key=lambda k: (-edge_freq[k], k[0], k[1])):
        from_act, to_act = edge_key
        freq = edge_freq[edge_key]
        w_vals = edge_wait_vals.get(edge_key, [])
        if w_vals:
            mean_w, med_w, p90_w = _series_quantiles(w_vals)
        else:
            mean_w = med_w = p90_w = 0.0
        total_delay = float(freq) * mean_w

        base_p90: float | None = None
        exceeds: bool | None = None
        if baseline is not None:
            t_key = f"{from_act} -> {to_act}"
            base_stat = baseline.transition_waits.get(t_key)
            if base_stat is not None:
                base_p90 = base_stat.p90
                exceeds = p90_w > base_p90

        top_cases = [
            cid
            for cid, _ in sorted(
                edge_case_max_wait[edge_key].items(), key=lambda item: (-item[1], item[0])
            )[:example_case_limit]
        ]
        dfg_edges.append(
            DfgEdge(
                from_activity=from_act,
                to_activity=to_act,
                frequency=freq,
                case_count=len(edge_cases[edge_key]),
                mean_wait_minutes=mean_w,
                median_wait_minutes=med_w,
                p90_wait_minutes=p90_w,
                total_delay_minutes=total_delay,
                baseline_p90_wait_minutes=base_p90,
                exceeds_baseline_p90=exceeds,
                example_case_ids=top_cases,
                event_ids=_unique_preserve(edge_eids[edge_key]),
            )
        )

    return dfg_nodes, dfg_edges, start_node_waits


def rank_bottlenecks(
    dfg_edges: list[DfgEdge],
    *,
    baseline: BaselineStats | None = None,
    min_samples: int = 3,
) -> list[BottleneckEntry]:
    """Rank directed transitions by total_delay_minutes desc, then p90 desc."""
    ordered = sorted(
        dfg_edges,
        key=lambda e: (-e.total_delay_minutes, -e.p90_wait_minutes, e.from_activity, e.to_activity),
    )
    entries: list[BottleneckEntry] = []
    for idx, edge in enumerate(ordered, start=1):
        base_p90 = edge.baseline_p90_wait_minutes
        if base_p90 is None and baseline is not None:
            t_stat = baseline.transition_waits.get(f"{edge.from_activity} -> {edge.to_activity}")
            base_p90 = t_stat.p90 if t_stat is not None else None
        insuff = edge.frequency < min_samples
        ev_note = (
            f"insufficient evidence: n={edge.frequency} transition occurrences below min={min_samples}"
            if insuff
            else f"n={edge.frequency} transition occurrences meets min={min_samples}"
        )
        entries.append(
            BottleneckEntry(
                rank=idx,
                from_activity=edge.from_activity,
                to_activity=edge.to_activity,
                frequency=edge.frequency,
                mean_wait_minutes=edge.mean_wait_minutes,
                p90_wait_minutes=edge.p90_wait_minutes,
                total_delay_minutes=edge.total_delay_minutes,
                baseline_p90_wait_minutes=base_p90,
                example_case_ids=list(edge.example_case_ids),
                event_ids=list(edge.event_ids),
                insufficient_evidence=insuff,
                evidence_note=ev_note,
            )
        )
    return entries


def compute_variants(
    traces: list[CaseTrace],
    conformance_results: list[CaseConformance],
    *,
    assumptions: AnalyticsAssumptions | None = None,
) -> list[VariantSummary]:
    """Group traces into path variants sorted deterministically with evidence tagging."""
    cfg = assumptions or AnalyticsAssumptions()
    conf_by_case = {c.case_id: c for c in conformance_results}
    sorted_traces = sorted(traces, key=lambda t: t.case_id)
    n_cases = len(sorted_traces)
    min_thresh = derive_min_variant_cases(n_cases, cfg)

    grouped: dict[tuple[str, ...], list[CaseTrace]] = {}
    for tr in sorted_traces:
        grouped.setdefault(tuple(tr.ordered_path), []).append(tr)

    ordered_groups = sorted(
        grouped.items(),
        key=lambda item: (-len(item[1]), item[0]),
    )

    variants: list[VariantSummary] = []
    for idx, (path_tup, group) in enumerate(ordered_groups, start=1):
        freq = len(group)
        share = freq / max(n_cases, 1)

        conf_counts: Counter[str] = Counter()
        for tr in group:
            c_res = conf_by_case.get(tr.case_id)
            label = c_res.conformance if c_res is not None else (
                "INCOMPLETE" if tr.status == "incomplete" else "DEVIATING"
            )
            conf_counts[label] += 1

        breakdown = {k: conf_counts[k] for k in sorted(conf_counts.keys())}
        dominant_conf = min(conf_counts.items(), key=lambda kv: (-kv[1], kv[0]))[0]

        complete_elapsed = [tr.elapsed_minutes for tr in group if tr.status == "complete"]
        if complete_elapsed:
            mean_el, med_el, _ = _series_quantiles(complete_elapsed)
        else:
            mean_el = None
            med_el = None

        all_spans = [tr.elapsed_minutes for tr in group]
        span_mean = float(pd.Series(all_spans, dtype="float64").mean()) if all_spans else 0.0

        insufficient = freq < min_thresh
        status_phrase = (
            f"insufficient evidence below derived minimum threshold min={min_thresh} cases"
            if insufficient
            else f"meets derived minimum threshold min={min_thresh} cases"
        )
        evidence_note = (
            f"Observed n={freq} of {n_cases} cases ({share:.1%}); {status_phrase}."
        )

        variants.append(
            VariantSummary(
                variant_id=f"V{idx:02d}",
                path=list(path_tup),
                frequency=freq,
                share_of_cases=share,
                conformance=dominant_conf,
                conformance_breakdown=breakdown,
                mean_elapsed_minutes=mean_el,
                median_elapsed_minutes=med_el,
                observed_span_mean_minutes=span_mean,
                insufficient_evidence=insufficient,
                evidence_note=evidence_note,
                example_case_ids=[tr.case_id for tr in group[: cfg.example_case_limit]],
            )
        )

    return variants


def compute_rework_stats(
    traces: list[CaseTrace],
    *,
    example_case_limit: int = 5,
) -> ReworkSummary:
    """Compute rework rate and direct repeated-step (wait + processing) duration burden."""
    complete_traces = sorted(
        [t for t in traces if t.status == "complete"],
        key=lambda t: t.case_id,
    )
    n_eval = len(complete_traces)
    rework_case_extra: list[tuple[str, float]] = []
    per_act_repeats: Counter[str] = Counter()
    rework_eids: list[str] = []

    for tr in complete_traces:
        if not tr.repeat_counts:
            continue
        step_eids, proc_matched, incoming_waits, _ = _align_trace_steps(tr)
        seen_act: Counter[str] = Counter()
        case_extra = 0.0
        has_repeated_exec = False

        for idx, act in enumerate(tr.ordered_path):
            na = _norm(act)
            seen_act[na] += 1
            if seen_act[na] < 2:
                continue
            has_repeated_exec = True
            per_act_repeats[act] += 1

            proc = proc_matched[idx]
            wait = incoming_waits[idx]
            proc_min = proc.minutes if proc is not None else 0.0
            wait_min = wait.minutes if wait is not None else 0.0
            case_extra += proc_min + wait_min

            rework_eids.extend(step_eids[idx])
            if wait is not None:
                rework_eids.extend(wait.event_ids)

        if has_repeated_exec:
            rework_case_extra.append((tr.case_id, case_extra))

    n_rework = len(rework_case_extra)
    rework_rate = n_rework / n_eval if n_eval > 0 else 0.0
    total_extra = (
        float(pd.Series([x[1] for x in rework_case_extra], dtype="float64").sum())
        if rework_case_extra
        else 0.0
    )
    mean_extra = (
        float(pd.Series([x[1] for x in rework_case_extra], dtype="float64").mean())
        if rework_case_extra
        else None
    )
    example_cases = [
        cid
        for cid, _ in sorted(rework_case_extra, key=lambda item: (-item[1], item[0]))[
            :example_case_limit
        ]
    ]

    return ReworkSummary(
        n_evaluated_cases=n_eval,
        n_rework_cases=n_rework,
        rework_rate=rework_rate,
        total_extra_minutes=total_extra,
        mean_extra_minutes_per_rework_case=mean_extra,
        per_activity_repeat_counts={k: per_act_repeats[k] for k in sorted(per_act_repeats.keys())},
        example_case_ids=example_cases,
        event_ids=_unique_preserve(rework_eids),
    )


def _index_event_resources(
    events_df: pd.DataFrame | None,
) -> dict[str, tuple[pd.Timestamp, str | None]]:
    """Index canonical event_id -> (UTC timestamp, normalized non-empty actor string)."""
    if events_df is None or len(events_df) == 0:
        return {}
    has_res = "resource" in events_df.columns
    lookup: dict[str, tuple[pd.Timestamp, str | None]] = {}
    for row in events_df.to_dict(orient="records"):
        eid_raw = row.get("event_id")
        if eid_raw is None or (isinstance(eid_raw, float) and math.isnan(eid_raw)):
            continue
        eid = str(eid_raw).strip()
        ts = _ts_utc(row["timestamp"])
        actor_raw = row.get("resource") if has_res else None
        if actor_raw is None or (isinstance(actor_raw, float) and math.isnan(actor_raw)):
            actor = None
        else:
            txt = str(actor_raw).strip()
            actor = txt if txt and txt.casefold() not in {"nan", "none", "null"} else None
        lookup[eid] = (ts, actor)
    return lookup


def compute_resource_analytics(
    events_df: pd.DataFrame | None,
    traces: list[CaseTrace],
    profile: DomainProfile | None = None,
    *,
    example_case_limit: int = 5,
) -> tuple[list[ActorStepWorkload], list[ActorStepWorkload], list[ResourceHandoff]]:
    """Compute correlational actor workloads, actor-step waits, and inter-actor handoffs."""
    del profile
    ev_lookup = _index_event_resources(events_df)
    if not ev_lookup or not any(v[1] is not None for v in ev_lookup.values()):
        return [], [], []

    sorted_traces = sorted(traces, key=lambda t: t.case_id)

    def _new_bucket() -> dict[str, Any]:
        return {
            "step_count": 0,
            "cases": set(),
            "proc_vals": [],
            "in_waits": [],
            "out_waits": [],
            "event_ids": [],
        }

    actor_buckets: dict[str, dict[str, Any]] = {}
    actor_step_buckets: dict[tuple[str, str], dict[str, Any]] = {}
    handoff_buckets: dict[tuple[str, str], dict[str, Any]] = {}

    for tr in sorted_traces:
        if not tr.ordered_path:
            continue
        step_eids, proc_matched, incoming_waits, _ = _align_trace_steps(tr)

        step_actors: list[str | None] = []
        for idx in range(len(tr.ordered_path)):
            found_actor: str | None = None
            for eid in step_eids[idx]:
                meta = ev_lookup.get(eid)
                if meta is not None and meta[1] is not None:
                    found_actor = meta[1]
                    break
            step_actors.append(found_actor)

        for idx, act in enumerate(tr.ordered_path):
            actor = step_actors[idx]
            if actor is None:
                continue

            ab = actor_buckets.setdefault(actor, _new_bucket())
            asb = actor_step_buckets.setdefault((actor, act), _new_bucket())

            for b in (ab, asb):
                b["step_count"] += 1
                b["cases"].add(tr.case_id)
                b["event_ids"].extend(step_eids[idx])
                proc = proc_matched[idx]
                if proc is not None:
                    b["proc_vals"].append(proc.minutes)

            if idx > 0 and incoming_waits[idx] is not None:
                wt_in = incoming_waits[idx]
                assert wt_in is not None
                for b in (ab, asb):
                    b["in_waits"].append(wt_in.minutes)

                prev_actor = step_actors[idx - 1]
                if prev_actor is not None and prev_actor != actor:
                    hb = handoff_buckets.setdefault(
                        (prev_actor, actor),
                        {"waits": [], "case_max": {}, "event_ids": []},
                    )
                    hb["waits"].append(wt_in.minutes)
                    prev_m = hb["case_max"].get(tr.case_id)
                    if prev_m is None or wt_in.minutes > prev_m:
                        hb["case_max"][tr.case_id] = wt_in.minutes
                    hb["event_ids"].extend(wt_in.event_ids)

            if idx + 1 < len(tr.ordered_path) and incoming_waits[idx + 1] is not None:
                wt_out = incoming_waits[idx + 1]
                assert wt_out is not None
                for b in (ab, asb):
                    b["out_waits"].append(wt_out.minutes)

    def _finalize_workload(actor_id: str, act_name: str | None, b: dict[str, Any]) -> ActorStepWorkload:
        p_vals = b["proc_vals"]
        in_vals = b["in_waits"]
        out_vals = b["out_waits"]

        total_proc = float(pd.Series(p_vals, dtype="float64").sum()) if p_vals else 0.0
        mean_proc = float(pd.Series(p_vals, dtype="float64").mean()) if p_vals else None

        in_cnt = len(in_vals)
        total_in = float(pd.Series(in_vals, dtype="float64").sum()) if in_vals else 0.0
        mean_in, _, p90_in = _series_quantiles(in_vals) if in_vals else (None, None, None)

        out_cnt = len(out_vals)
        mean_out = float(pd.Series(out_vals, dtype="float64").mean()) if out_vals else None

        scope_desc = f"step '{act_name}'" if act_name is not None else "all executed steps"
        note = (
            f"Actor '{actor_id}' on {scope_desc} (n={b['step_count']} steps across "
            f"{len(b['cases'])} cases) is associated with {total_in:.1f} min total incoming queue wait "
            f"(n={in_cnt} transitions)."
        )
        return ActorStepWorkload(
            actor_id=actor_id,
            activity=act_name,
            step_count=b["step_count"],
            case_count=len(b["cases"]),
            total_processing_minutes=total_proc,
            mean_processing_minutes=mean_proc,
            incoming_wait_count=in_cnt,
            total_incoming_wait_minutes=total_in,
            mean_incoming_wait_minutes=mean_in,
            p90_incoming_wait_minutes=p90_in,
            outgoing_handoff_count=out_cnt,
            mean_outgoing_handoff_minutes=mean_out,
            event_ids=_unique_preserve(b["event_ids"]),
            note=note,
        )

    actor_workloads = sorted(
        [_finalize_workload(aid, None, b) for aid, b in actor_buckets.items()],
        key=lambda x: (-x.step_count, -x.total_incoming_wait_minutes, x.actor_id),
    )
    actor_step_workloads = sorted(
        [_finalize_workload(aid, act, b) for (aid, act), b in actor_step_buckets.items()],
        key=lambda x: (-x.total_incoming_wait_minutes, -x.step_count, x.actor_id, x.activity or ""),
    )

    handoffs: list[ResourceHandoff] = []
    for from_actor, to_actor in handoff_buckets:
        hb = handoff_buckets[(from_actor, to_actor)]
        waits = hb["waits"]
        mean_w, _, p90_w = _series_quantiles(waits)
        total_w = float(pd.Series(waits, dtype="float64").sum())
        top_cases = [
            cid
            for cid, _ in sorted(hb["case_max"].items(), key=lambda item: (-item[1], item[0]))[
                :example_case_limit
            ]
        ]
        note = (
            f"Handoff '{from_actor}' -> '{to_actor}' (n={len(waits)}) is associated with "
            f"mean wait {mean_w:.1f} min (total {total_w:.1f} min)."
        )
        handoffs.append(
            ResourceHandoff(
                from_actor=from_actor,
                to_actor=to_actor,
                frequency=len(waits),
                total_wait_minutes=total_w,
                mean_wait_minutes=mean_w,
                p90_wait_minutes=p90_w,
                example_case_ids=top_cases,
                event_ids=_unique_preserve(hb["event_ids"]),
                note=note,
            )
        )

    handoffs.sort(key=lambda h: (-h.total_wait_minutes, -h.frequency, h.from_actor, h.to_actor))
    return actor_workloads, actor_step_workloads, handoffs


def _iso_week_key(ts: pd.Timestamp) -> tuple[str, str]:
    """Return (YYYY-MM-DD Monday UTC, YYYY-Www) for any UTC timestamp."""
    utc_ts = ts.tz_convert("UTC") if ts.tzinfo is not None else ts.tz_localize("UTC")
    iso = utc_ts.isocalendar()
    monday = (utc_ts - pd.Timedelta(days=int(iso.weekday) - 1)).strftime("%Y-%m-%d")
    return monday, f"{int(iso.year):04d}-W{int(iso.week):02d}"


def compute_weekly_trends(
    traces: list[CaseTrace],
    conformance_results: list[CaseConformance] | None = None,
    *,
    events_df: pd.DataFrame | None = None,
    min_samples: int = 3,
) -> list[WeeklyTrendPoint]:
    """Aggregate opened volume, completed throughput, cycle time, and waits into ISO weeks."""
    conf_by_case = {c.case_id: c for c in conformance_results} if conformance_results else {}
    ev_lookup = _index_event_resources(events_df)
    sorted_traces = sorted(traces, key=lambda t: t.case_id)

    weeks: dict[str, dict[str, Any]] = {}

    def _bucket(wk_start: str, wk_iso: str) -> dict[str, Any]:
        return weeks.setdefault(
            wk_start,
            {
                "iso_week": wk_iso,
                "opened": 0,
                "completed_elapsed": [],
                "rework_cases": 0,
                "waits": [],
                "conformance_counts": Counter(),
            },
        )

    for tr in sorted_traces:
        start_ts = _ts_utc(tr.start_ts)
        end_ts = _ts_utc(tr.end_ts)
        w_start, w_iso = _iso_week_key(start_ts)
        b_open = _bucket(w_start, w_iso)
        b_open["opened"] += 1

        c_res = conf_by_case.get(tr.case_id)
        if c_res is not None:
            b_open["conformance_counts"][c_res.conformance] += 1

        if tr.status == "complete":
            e_start, e_iso = _iso_week_key(end_ts)
            b_end = _bucket(e_start, e_iso)
            b_end["completed_elapsed"].append(tr.elapsed_minutes)
            if sum(tr.repeat_counts.values()) > 0:
                b_end["rework_cases"] += 1

        for w in tr.waits:
            if w.from_activity is None:
                continue
            target_ts = end_ts
            if len(w.event_ids) >= 2 and w.event_ids[1] in ev_lookup:
                target_ts = ev_lookup[w.event_ids[1]][0]
            elif w.event_ids and w.event_ids[-1] in ev_lookup:
                target_ts = ev_lookup[w.event_ids[-1]][0]
            t_start, t_iso = _iso_week_key(target_ts)
            _bucket(t_start, t_iso)["waits"].append(w.minutes)

    out: list[WeeklyTrendPoint] = []
    for wk_start in sorted(weeks.keys()):
        b = weeks[wk_start]
        comp_vals = b["completed_elapsed"]
        wait_vals = b["waits"]
        if comp_vals:
            mean_el, med_el, _ = _series_quantiles(comp_vals)
        else:
            mean_el = med_el = None

        if wait_vals:
            mean_w, _, p90_w = _series_quantiles(wait_vals)
        else:
            mean_w = p90_w = None

        conf_dict = {k: b["conformance_counts"][k] for k in sorted(b["conformance_counts"].keys())}
        n_comp_wk = len(comp_vals)
        rew_cnt = int(b["rework_cases"])
        rew_rate = (rew_cnt / n_comp_wk) if n_comp_wk > 0 else None
        insuff = n_comp_wk < min_samples and b["opened"] < min_samples
        ev_note = (
            f"insufficient evidence: opened={b['opened']}, completed={n_comp_wk} below min={min_samples}"
            if insuff
            else f"opened={b['opened']}, completed={n_comp_wk}"
        )
        out.append(
            WeeklyTrendPoint(
                week_start_utc=wk_start,
                iso_week=b["iso_week"],
                opened_cases=b["opened"],
                completed_throughput=n_comp_wk,
                mean_elapsed_minutes=mean_el,
                median_elapsed_minutes=med_el,
                transition_count=len(wait_vals),
                mean_wait_minutes=mean_w,
                p90_wait_minutes=p90_w,
                conformance_counts=conf_dict,
                rework_cases=rew_cnt,
                rework_rate=rew_rate,
                insufficient_evidence=insuff,
                evidence_note=ev_note,
            )
        )
    return out


def analyze_traces(
    traces: list[CaseTrace],
    conformance_results: list[CaseConformance],
    baseline: BaselineStats,
    profile: DomainProfile,
    *,
    events_df: pd.DataFrame | None = None,
    mode: Literal["fit", "apply"] = "fit",
    analytics_assumptions: AnalyticsAssumptions | None = None,
) -> ProcessAnalytics:
    """Compute ProcessAnalytics from pre-reconstructed traces and frozen/fitted conformance."""
    cfg = analytics_assumptions or AnalyticsAssumptions()
    complete_traces = [t for t in traces if t.status == "complete"]
    incomplete_traces = [t for t in traces if t.status == "incomplete"]

    dfg_nodes, dfg_edges, start_waits = compute_dfg(
        traces,
        events_df,
        baseline=baseline,
        example_case_limit=cfg.example_case_limit,
    )
    bottlenecks = rank_bottlenecks(
        dfg_edges,
        baseline=baseline,
        min_samples=cfg.min_transition_samples,
    )
    variants = compute_variants(traces, conformance_results, assumptions=cfg)
    rework = compute_rework_stats(traces, example_case_limit=cfg.example_case_limit)
    actor_workloads, actor_step_workloads, handoffs = compute_resource_analytics(
        events_df, traces, profile, example_case_limit=cfg.example_case_limit
    )
    weekly_trends = compute_weekly_trends(
        traces,
        conformance_results,
        events_df=events_df,
        min_samples=cfg.min_transition_samples,
    )

    batch_vs_baseline: dict[str, Any] | None = None
    if mode == "apply":
        comp_elapsed = [t.elapsed_minutes for t in complete_traces]
        if comp_elapsed:
            b_mean, b_p50, _ = _series_quantiles(comp_elapsed)
        else:
            b_mean = b_p50 = None
        std_p50 = (
            baseline.standard_elapsed_minutes.p50
            if baseline.standard_elapsed_minutes is not None
            else None
        )
        batch_vs_baseline = {
            "n_baseline_complete_cases": baseline.n_complete_cases,
            "n_batch_complete_cases": len(complete_traces),
            "baseline_complete_p50_minutes": baseline.complete_elapsed_minutes.p50,
            "baseline_standard_p50_minutes": std_p50,
            "batch_complete_p50_minutes": b_p50,
            "batch_complete_mean_minutes": b_mean,
            "delta_complete_p50_minutes": (
                b_p50 - baseline.complete_elapsed_minutes.p50 if b_p50 is not None else None
            ),
            "delta_vs_standard_p50_minutes": (
                b_p50 - std_p50 if (b_p50 is not None and std_p50 is not None) else None
            ),
        }

    return ProcessAnalytics(
        mode=mode,
        domain_id=profile.domain_id,
        n_total_cases=len(traces),
        n_complete_cases=len(complete_traces),
        n_incomplete_cases=len(incomplete_traces),
        min_variant_cases_threshold=derive_min_variant_cases(len(traces), cfg),
        baseline_reference=baseline,
        start_node_waits=start_waits,
        dfg_nodes=dfg_nodes,
        dfg_edges=dfg_edges,
        bottlenecks=bottlenecks,
        variants=variants,
        rework=rework,
        actor_workloads=actor_workloads,
        actor_step_workloads=actor_step_workloads,
        handoffs=handoffs,
        weekly_trends=weekly_trends,
        batch_vs_baseline=batch_vs_baseline,
    )


def analyze_process(
    events_df: pd.DataFrame,
    profile: DomainProfile,
    *,
    cases: pd.DataFrame | None = None,
    mode: Literal["fit", "apply"] = "fit",
    baseline: BaselineStats | None = None,
    conformance_assumptions: ConformanceAssumptions | None = None,
    analytics_assumptions: AnalyticsAssumptions | None = None,
    fitted_at_utc: str = "1970-01-01T00:00:00+00:00",
) -> tuple[ProcessAnalytics, BaselineStats]:
    """Run trace reconstruction, fit/apply baseline conformance, and compute process analytics."""
    if mode not in {"fit", "apply"}:
        raise ValueError(f"Unsupported mode {mode!r}; expected 'fit' or 'apply'.")

    traces = reconstruct_log(events_df, profile, cases=cases)
    if mode == "fit":
        active_baseline = fit_baseline(traces, profile, fitted_at_utc=fitted_at_utc)
    else:
        if baseline is None:
            raise ValueError("Frozen BaselineStats is required when mode='apply'.")
        active_baseline = baseline

    conf_results = apply_baseline(
        traces,
        active_baseline,
        profile,
        cases=cases,
        assumptions=conformance_assumptions,
    )
    analytics = analyze_traces(
        traces,
        conf_results,
        active_baseline,
        profile,
        events_df=events_df,
        mode=mode,
        analytics_assumptions=analytics_assumptions,
    )
    return analytics, active_baseline

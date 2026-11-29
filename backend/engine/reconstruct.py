"""Pure-pandas case reconstruction engine (zero I/O, zero domain literals).

Transforms canonical UTC event tables into deterministic ``CaseTrace`` records
strictly governed by the supplied ``DomainProfile`` definitions.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import asdict, dataclass, field
import json
import math
import re
from typing import Any, Literal

import pandas as pd

from profile import DomainProfile


@dataclass(frozen=True)
class TransitionWait:
    """Waiting interval immediately preceding an activity start."""

    from_activity: str | None
    to_activity: str
    minutes: float
    event_ids: list[str]


@dataclass(frozen=True)
class ActivityProcessing:
    """Active processing duration between paired Start and Complete events."""

    activity: str
    step_instance: int | str | None
    minutes: float
    event_ids: list[str]


@dataclass(frozen=True)
class LongestWait:
    """Maximum waiting transition observed inside a reconstructed case."""

    from_activity: str | None
    to_activity: str
    minutes: float
    event_ids: list[str]


@dataclass(frozen=True)
class ClockAnomaly:
    """Flagged timing or lifecycle pairing anomaly (never hidden or clamped)."""

    anomaly_type: str
    minutes: float | None
    step_instance: int | str | None
    activity: str
    event_ids: list[str]


@dataclass
class CaseTrace:
    """Reconstructed deterministic trace and time decomposition for one case."""

    case_id: str
    ordered_path: list[str]
    event_ids: list[str]
    start_ts: str
    end_ts: str
    elapsed_minutes: float
    waits: list[TransitionWait]
    processing: list[ActivityProcessing]
    longest_wait: LongestWait | None
    repeat_counts: dict[str, int]
    status: Literal["complete", "incomplete"]
    reconciliation_gap_minutes: float
    clock_anomalies: list[ClockAnomaly] = field(default_factory=list)
    epistemic_type: str = "computed statistic"

    def to_dict(self) -> dict[str, Any]:
        """Serialize trace to a deterministic plain JSON-compatible dictionary."""
        return asdict(self)

    def to_json(self, indent: int = 2) -> str:
        """Serialize trace to a deterministic JSON string."""
        return json.dumps(self.to_dict(), indent=indent, ensure_ascii=False)


@dataclass(frozen=True)
class _NormEvent:
    event_id: str
    case_id: str
    activity: str
    ts: pd.Timestamp
    lifecycle: str | None
    lifecycle_rank: int
    step_raw: int | str | None
    step_sort_key: tuple[int, int, str]


@dataclass(frozen=True)
class _StepExecution:
    step_instance: int | str | None
    step_sort_key: tuple[int, int, str]
    activity: str
    start_ts: pd.Timestamp | None
    complete_ts: pd.Timestamp | None
    start_event_id: str | None
    complete_event_id: str | None


def _norm(value: Any) -> str:
    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value).strip()).casefold()


def _is_missing(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, float) and math.isnan(value):
        return True
    return value is pd.NA or value is pd.NaT


def _to_utc_ts(value: Any) -> pd.Timestamp:
    ts = pd.Timestamp(value)
    if ts.tzinfo is None:
        return ts.tz_localize("UTC")
    return ts.tz_convert("UTC")


def _parse_step_sort_key(raw_val: Any) -> tuple[int | str | None, tuple[int, int, str]]:
    """Produce a numeric-first sort key for step_instance values."""
    if _is_missing(raw_val):
        return None, (2, 0, "")
    if isinstance(raw_val, (int,)) and not isinstance(raw_val, bool):
        return int(raw_val), (0, int(raw_val), "")
    if isinstance(raw_val, float) and raw_val.is_integer():
        return int(raw_val), (0, int(raw_val), "")
    text = str(raw_val).strip()
    if not text:
        return None, (2, 0, "")
    if re.match(r"^-?\d+$", text):
        val = int(text)
        return val, (0, val, "")
    return text, (1, 0, text)


def _check_profile_definitions(profile: DomainProfile) -> None:
    """Stop immediately if required profile definitions are marked missing."""
    if profile.lifecycle_definition is None:
        raise ValueError(
            "DomainProfile.lifecycle_definition is missing; cannot reconstruct lifecycle events."
        )
    if profile.wait_definition is None:
        raise ValueError(
            "DomainProfile.wait_definition is missing; cannot compute waiting times."
        )
    if profile.processing_definition is None:
        raise ValueError(
            "DomainProfile.processing_definition is missing; supply an inferred or assumed definition first."
        )
    if not profile.terminal_activities:
        raise ValueError(
            "DomainProfile.terminal_activities is missing; supply terminal_activities via inference or assumption first."
        )


def _select_step_key(events: pd.DataFrame, pairing_keys: list[str]) -> str | None:
    """Pick the step pairing key inside row attributes from profile pairing_keys."""
    if len(events) == 0 or "attributes" not in events.columns:
        return None
    attr_keys: set[str] = set()
    for d in events["attributes"].tolist():
        if isinstance(d, dict):
            attr_keys.update(str(k) for k in d.keys())
    norm_to_actual = {_norm(k): k for k in attr_keys}
    for pk in pairing_keys:
        npk = _norm(pk)
        if npk in norm_to_actual:
            return norm_to_actual[npk]
    return None


def _pair_steps(
    sorted_events: list[_NormEvent],
    *,
    has_step_key: bool,
    start_marker_norm: str,
    complete_marker_norm: str,
    anomalies: list[ClockAnomaly],
) -> list[_StepExecution]:
    """Pair Start and Complete events deterministically per step instance or activity FIFO."""
    executions: list[_StepExecution] = []

    if has_step_key and all(ev.step_raw is not None for ev in sorted_events):
        grouped: dict[Any, list[_NormEvent]] = {}
        for ev in sorted_events:
            grouped.setdefault(ev.step_raw, []).append(ev)

        for step_val, group in grouped.items():
            starts = [e for e in group if _norm(e.lifecycle) == start_marker_norm]
            completes = [e for e in group if _norm(e.lifecycle) == complete_marker_norm]
            others = [
                e
                for e in group
                if _norm(e.lifecycle) not in {start_marker_norm, complete_marker_norm}
            ]

            if len(starts) > 1:
                anomalies.append(
                    ClockAnomaly(
                        anomaly_type="duplicate_start_in_step",
                        minutes=None,
                        step_instance=step_val,
                        activity=starts[0].activity,
                        event_ids=[e.event_id for e in starts],
                    )
                )
            if len(completes) > 1:
                anomalies.append(
                    ClockAnomaly(
                        anomaly_type="duplicate_complete_in_step",
                        minutes=None,
                        step_instance=step_val,
                        activity=completes[0].activity,
                        event_ids=[e.event_id for e in completes],
                    )
                )

            if starts or completes:
                n_pairs = max(len(starts), len(completes))
                for idx in range(n_pairs):
                    s_ev = starts[idx] if idx < len(starts) else None
                    c_ev = completes[idx] if idx < len(completes) else None
                    act = s_ev.activity if s_ev is not None else c_ev.activity  # type: ignore[union-attr]
                    step_sk = s_ev.step_sort_key if s_ev is not None else c_ev.step_sort_key  # type: ignore[union-attr]
                    if s_ev is not None and c_ev is None:
                        anomalies.append(
                            ClockAnomaly(
                                anomaly_type="unpaired_start",
                                minutes=None,
                                step_instance=step_val,
                                activity=act,
                                event_ids=[s_ev.event_id],
                            )
                        )
                    elif c_ev is not None and s_ev is None:
                        anomalies.append(
                            ClockAnomaly(
                                anomaly_type="unpaired_complete",
                                minutes=None,
                                step_instance=step_val,
                                activity=act,
                                event_ids=[c_ev.event_id],
                            )
                        )
                    executions.append(
                        _StepExecution(
                            step_instance=step_val,
                            step_sort_key=step_sk,
                            activity=act,
                            start_ts=s_ev.ts if s_ev else None,
                            complete_ts=c_ev.ts if c_ev else None,
                            start_event_id=s_ev.event_id if s_ev else None,
                            complete_event_id=c_ev.event_id if c_ev else None,
                        )
                    )
            for o_ev in others:
                executions.append(
                    _StepExecution(
                        step_instance=step_val,
                        step_sort_key=o_ev.step_sort_key,
                        activity=o_ev.activity,
                        start_ts=o_ev.ts,
                        complete_ts=o_ev.ts,
                        start_event_id=o_ev.event_id,
                        complete_event_id=o_ev.event_id,
                    )
                )
    else:
        # Fallback when step_instance is absent: FIFO pairing by activity, or point events.
        open_starts: dict[str, list[_NormEvent]] = {}
        seq_counter = 0
        for ev in sorted_events:
            lc_n = _norm(ev.lifecycle)
            if lc_n == start_marker_norm:
                open_starts.setdefault(ev.activity, []).append(ev)
            elif lc_n == complete_marker_norm:
                queue = open_starts.get(ev.activity, [])
                if queue:
                    s_ev = queue.pop(0)
                    seq_counter += 1
                    executions.append(
                        _StepExecution(
                            step_instance=seq_counter,
                            step_sort_key=(0, seq_counter, ""),
                            activity=ev.activity,
                            start_ts=s_ev.ts,
                            complete_ts=ev.ts,
                            start_event_id=s_ev.event_id,
                            complete_event_id=ev.event_id,
                        )
                    )
                else:
                    seq_counter += 1
                    anomalies.append(
                        ClockAnomaly(
                            anomaly_type="unpaired_complete",
                            minutes=None,
                            step_instance=seq_counter,
                            activity=ev.activity,
                            event_ids=[ev.event_id],
                        )
                    )
                    executions.append(
                        _StepExecution(
                            step_instance=seq_counter,
                            step_sort_key=(0, seq_counter, ""),
                            activity=ev.activity,
                            start_ts=None,
                            complete_ts=ev.ts,
                            start_event_id=None,
                            complete_event_id=ev.event_id,
                        )
                    )
            else:
                seq_counter += 1
                executions.append(
                    _StepExecution(
                        step_instance=seq_counter,
                        step_sort_key=(0, seq_counter, ""),
                        activity=ev.activity,
                        start_ts=ev.ts,
                        complete_ts=ev.ts,
                        start_event_id=ev.event_id,
                        complete_event_id=ev.event_id,
                    )
                )

        for act, leftover in sorted(open_starts.items()):
            for s_ev in leftover:
                seq_counter += 1
                anomalies.append(
                    ClockAnomaly(
                        anomaly_type="unpaired_start",
                        minutes=None,
                        step_instance=seq_counter,
                        activity=act,
                        event_ids=[s_ev.event_id],
                    )
                )
                executions.append(
                    _StepExecution(
                        step_instance=seq_counter,
                        step_sort_key=(0, seq_counter, ""),
                        activity=act,
                        start_ts=s_ev.ts,
                        complete_ts=None,
                        start_event_id=s_ev.event_id,
                        complete_event_id=None,
                    )
                )

    executions.sort(
        key=lambda ex: (
            ex.start_ts if ex.start_ts is not None else ex.complete_ts,  # type: ignore[arg-type]
            ex.complete_ts if ex.complete_ts is not None else ex.start_ts,  # type: ignore[arg-type]
            ex.step_sort_key,
            ex.start_event_id or ex.complete_event_id or "",
        )
    )
    return executions


def reconstruct_case(
    events: pd.DataFrame,
    profile: DomainProfile,
    *,
    opened_at: pd.Timestamp | Any | None = None,
) -> CaseTrace:
    """Reconstruct a single case trace from canonical UTC events and a DomainProfile."""
    _check_profile_definitions(profile)
    if len(events) == 0:
        raise ValueError("Cannot reconstruct a case from an empty events DataFrame.")

    lc_def = profile.lifecycle_definition
    assert lc_def is not None
    start_marker_norm = _norm(lc_def.start_marker)
    complete_marker_norm = _norm(lc_def.complete_marker)
    step_key = _select_step_key(events, lc_def.pairing_keys)

    case_ids = {str(v).strip() for v in events["case_id"].tolist() if not _is_missing(v)}
    if len(case_ids) != 1:
        raise ValueError(f"reconstruct_case expects exactly 1 case_id; got {sorted(case_ids)}")
    case_id = next(iter(case_ids))

    norm_events: list[_NormEvent] = []
    has_attrs = "attributes" in events.columns
    has_lc = "lifecycle" in events.columns

    for row in events.to_dict(orient="records"):
        ts_utc = _to_utc_ts(row["timestamp"])
        lc_raw = row.get("lifecycle") if has_lc else None
        lc_str = None if _is_missing(lc_raw) else str(lc_raw).strip()
        lc_n = _norm(lc_str)
        if lc_n == start_marker_norm:
            lc_rank = 0
        elif lc_n == complete_marker_norm:
            lc_rank = 1
        else:
            lc_rank = 2

        attrs = row.get("attributes") if has_attrs else None
        raw_step = attrs.get(step_key) if (step_key and isinstance(attrs, dict)) else None
        step_val, step_sk = _parse_step_sort_key(raw_step)

        norm_events.append(
            _NormEvent(
                event_id=str(row["event_id"]).strip(),
                case_id=case_id,
                activity=str(row["activity"]).strip(),
                ts=ts_utc,
                lifecycle=lc_str,
                lifecycle_rank=lc_rank,
                step_raw=step_val,
                step_sort_key=step_sk,
            )
        )

    # Shuffle-invariant deterministic event ordering.
    norm_events.sort(key=lambda e: (e.ts, e.lifecycle_rank, e.step_sort_key, e.event_id))
    sorted_event_ids = [e.event_id for e in norm_events]

    anomalies: list[ClockAnomaly] = []
    steps = _pair_steps(
        norm_events,
        has_step_key=step_key is not None,
        start_marker_norm=start_marker_norm,
        complete_marker_norm=complete_marker_norm,
        anomalies=anomalies,
    )

    ordered_path = [s.activity for s in steps]
    counts = Counter(ordered_path)
    repeat_counts = {act: cnt - 1 for act, cnt in sorted(counts.items()) if cnt > 1}

    opened_utc = _to_utc_ts(opened_at) if not _is_missing(opened_at) else None
    first_event_ts = norm_events[0].ts
    last_event_ts = norm_events[-1].ts

    case_start_ts = opened_utc if opened_utc is not None else first_event_ts
    case_end_ts = last_event_ts
    elapsed_minutes = (case_end_ts - case_start_ts).total_seconds() / 60.0

    if opened_utc is not None and first_event_ts < opened_utc:
        anomalies.append(
            ClockAnomaly(
                anomaly_type="event_before_opened_at",
                minutes=(first_event_ts - opened_utc).total_seconds() / 60.0,
                step_instance=steps[0].step_instance if steps else None,
                activity=norm_events[0].activity,
                event_ids=[norm_events[0].event_id],
            )
        )

    # Per-activity processing durations.
    processing_list: list[ActivityProcessing] = []
    for st in steps:
        if st.start_ts is not None and st.complete_ts is not None:
            proc_min = (st.complete_ts - st.start_ts).total_seconds() / 60.0
            ev_ids = (
                [st.start_event_id]
                if st.start_event_id == st.complete_event_id
                else [eid for eid in (st.start_event_id, st.complete_event_id) if eid is not None]
            )
            if proc_min < 0:
                anomalies.append(
                    ClockAnomaly(
                        anomaly_type="negative_processing",
                        minutes=proc_min,
                        step_instance=st.step_instance,
                        activity=st.activity,
                        event_ids=ev_ids,
                    )
                )
            processing_list.append(
                ActivityProcessing(
                    activity=st.activity,
                    step_instance=st.step_instance,
                    minutes=proc_min,
                    event_ids=ev_ids,
                )
            )

    # Per-transition waiting durations strictly per profile.wait_definition (Policy P2).
    waits_list: list[TransitionWait] = []
    if steps and opened_utc is not None and steps[0].start_ts is not None and steps[0].start_event_id is not None:
        w1_min = (steps[0].start_ts - opened_utc).total_seconds() / 60.0
        if w1_min < 0:
            anomalies.append(
                ClockAnomaly(
                    anomaly_type="negative_initial_wait",
                    minutes=w1_min,
                    step_instance=steps[0].step_instance,
                    activity=steps[0].activity,
                    event_ids=[steps[0].start_event_id],
                )
            )
        waits_list.append(
            TransitionWait(
                from_activity=None,
                to_activity=steps[0].activity,
                minutes=w1_min,
                event_ids=[steps[0].start_event_id],
            )
        )

    for idx in range(1, len(steps)):
        prev_st = steps[idx - 1]
        curr_st = steps[idx]
        if (
            prev_st.complete_ts is not None
            and curr_st.start_ts is not None
            and prev_st.complete_event_id is not None
            and curr_st.start_event_id is not None
        ):
            wt_min = (curr_st.start_ts - prev_st.complete_ts).total_seconds() / 60.0
            wt_ev_ids = [prev_st.complete_event_id, curr_st.start_event_id]
            if wt_min < 0:
                anomalies.append(
                    ClockAnomaly(
                        anomaly_type="negative_transition_wait",
                        minutes=wt_min,
                        step_instance=curr_st.step_instance,
                        activity=curr_st.activity,
                        event_ids=wt_ev_ids,
                    )
                )
            waits_list.append(
                TransitionWait(
                    from_activity=prev_st.activity,
                    to_activity=curr_st.activity,
                    minutes=wt_min,
                    event_ids=wt_ev_ids,
                )
            )

    longest_wait: LongestWait | None = None
    if waits_list:
        _, best_wait = min(
            enumerate(waits_list),
            key=lambda item: (-item[1].minutes, item[0], item[1].from_activity or "", item[1].to_activity),
        )
        longest_wait = LongestWait(
            from_activity=best_wait.from_activity,
            to_activity=best_wait.to_activity,
            minutes=best_wait.minutes,
            event_ids=list(best_wait.event_ids),
        )

    total_wait = sum(w.minutes for w in waits_list)
    total_proc = sum(p.minutes for p in processing_list)
    reconciliation_gap = elapsed_minutes - (total_wait + total_proc)

    terminal_set = {_norm(a) for a in (profile.terminal_activities or [])}
    has_unpaired = any(
        a.anomaly_type in {"unpaired_start", "unpaired_complete"} for a in anomalies
    )
    last_is_terminal = bool(steps) and _norm(steps[-1].activity) in terminal_set
    status: Literal["complete", "incomplete"] = (
        "complete" if (last_is_terminal and not has_unpaired) else "incomplete"
    )

    return CaseTrace(
        case_id=case_id,
        ordered_path=ordered_path,
        event_ids=sorted_event_ids,
        start_ts=case_start_ts.isoformat(),
        end_ts=case_end_ts.isoformat(),
        elapsed_minutes=elapsed_minutes,
        waits=waits_list,
        processing=processing_list,
        longest_wait=longest_wait,
        repeat_counts=repeat_counts,
        status=status,
        reconciliation_gap_minutes=reconciliation_gap,
        clock_anomalies=anomalies,
    )


def _extract_opened_map(
    cases: pd.DataFrame | None,
    event_case_ids: set[str],
    profile: DomainProfile,
) -> dict[str, pd.Timestamp]:
    """Lookup opened_at timestamps from an auxiliary Cases DataFrame using profile keys."""
    if cases is None or len(cases) == 0:
        return {}
    if profile.wait_definition is None or not profile.wait_definition.first_step_anchor:
        return {}

    anchor_norm = _norm(profile.wait_definition.first_step_anchor)
    col_by_norm = {_norm(c): str(c) for c in cases.columns}
    anchor_col = col_by_norm.get(anchor_norm)
    if anchor_col is None:
        return {}

    case_col: str | None = None
    if profile.lifecycle_definition:
        for pk in profile.lifecycle_definition.pairing_keys:
            if _norm(pk) in col_by_norm:
                case_col = col_by_norm[_norm(pk)]
                break

    if case_col is None:
        best_overlap = 0.0
        for col in cases.columns:
            vals = {str(v).strip() for v in cases[col].tolist() if not _is_missing(v)}
            if not vals:
                continue
            overlap = len(vals & event_case_ids) / max(len(vals), 1)
            if overlap > best_overlap:
                best_overlap = overlap
                case_col = str(col)
        if best_overlap < 0.50:
            case_col = None

    if case_col is None:
        return {}

    opened_map: dict[str, pd.Timestamp] = {}
    for cid, ts_val in zip(cases[case_col].tolist(), cases[anchor_col].tolist()):
        if not _is_missing(cid) and not _is_missing(ts_val):
            opened_map[str(cid).strip()] = _to_utc_ts(ts_val)
    return opened_map


def reconstruct_log(
    df: pd.DataFrame,
    profile: DomainProfile,
    *,
    cases: pd.DataFrame | None = None,
) -> list[CaseTrace]:
    """Reconstruct all cases from a canonical UTC event table deterministically."""
    _check_profile_definitions(profile)
    if len(df) == 0:
        return []

    df_work = df.copy()
    df_work["_case_key"] = df_work["case_id"].astype(str).str.strip()
    event_case_ids = set(df_work["_case_key"].tolist())
    opened_map = _extract_opened_map(cases, event_case_ids, profile)

    traces: list[CaseTrace] = []
    for cid in sorted(event_case_ids):
        sub_df = df_work[df_work["_case_key"] == cid].drop(columns=["_case_key"])
        traces.append(reconstruct_case(sub_df, profile, opened_at=opened_map.get(cid)))
    return traces


def summarize_cycle_stats(traces: list[CaseTrace]) -> dict[str, Any]:
    """Compute cycle-time statistics strictly across complete cases (open excluded)."""
    complete = [t for t in traces if t.status == "complete"]
    incomplete = [t for t in traces if t.status == "incomplete"]

    elapsed_series = pd.Series([t.elapsed_minutes for t in complete], dtype="float64")
    wait_series = pd.Series(
        [sum(w.minutes for w in t.waits) for t in complete], dtype="float64"
    )
    proc_series = pd.Series(
        [sum(p.minutes for p in t.processing) for t in complete], dtype="float64"
    )

    def _dist(s: pd.Series) -> dict[str, float] | None:
        if len(s) == 0:
            return None
        return {
            "min": float(s.min()),
            "p50": float(s.quantile(0.50)),
            "p90": float(s.quantile(0.90)),
            "max": float(s.max()),
            "mean": float(s.mean()),
        }

    return {
        "epistemic_type": "computed statistic",
        "n_total_cases": len(traces),
        "n_complete_cases": len(complete),
        "n_incomplete_cases": len(incomplete),
        "incomplete_case_ids": [t.case_id for t in incomplete],
        "complete_case_ids": [t.case_id for t in complete],
        "elapsed_minutes": _dist(elapsed_series),
        "total_wait_minutes": _dist(wait_series),
        "total_processing_minutes": _dist(proc_series),
    }

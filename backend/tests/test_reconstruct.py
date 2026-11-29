"""Tests for pure-pandas case reconstruction engine across all 4 PS-03 domains."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest

from engine.reconstruct import reconstruct_case, reconstruct_log, summarize_cycle_stats
from ingest import ingest_file
from profile import infer_missing_profile_fields, load_domain_profile

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
WORKBOOKS = sorted(p for p in DATA_DIR.glob("*.xlsx") if p.is_file())


def test_reconstruct_all_500_real_cases_invariants_and_shuffle_determinism() -> None:
    """Reconstruct every case across all 4 workbooks and verify all invariants."""
    assert len(WORKBOOKS) == 4
    for wb_path in WORKBOOKS:
        ing = ingest_file(wb_path)
        prof = infer_missing_profile_fields(ing.profile, wb_path)  # type: ignore[arg-type]
        traces = reconstruct_log(ing.events, prof, cases=ing.cases)

        assert len(traces) == len(ing.cases) == 125

        # Cross-check status classification vs Cases sheet status
        ca_status = dict(zip(ing.cases["case_id"], ing.cases["status"]))  # type: ignore[index]
        for tr in traces:
            expected_status = "complete" if ca_status[tr.case_id] == "Completed" else "incomplete"
            assert tr.status == expected_status
            assert len(tr.clock_anomalies) == 0
            assert tr.elapsed_minutes > 0
            assert all(w.minutes >= 0 for w in tr.waits)
            assert all(p.minutes >= 0 for p in tr.processing)
            # Waits + processing reconcile exactly to elapsed_minutes (0.0 gap)
            assert abs(tr.reconciliation_gap_minutes) < 1e-9

        # Shuffle invariance across random row permutations
        shuffled_events = ing.events.sample(frac=1.0, random_state=99).reset_index(drop=True)
        shuffled_traces = reconstruct_log(shuffled_events, prof, cases=ing.cases)
        assert [t.to_dict() for t in shuffled_traces] == [t.to_dict() for t in traces]

        # Open/incomplete cases excluded from cycle-time statistics
        stats = summarize_cycle_stats(traces)
        assert stats["n_total_cases"] == 125
        assert stats["n_complete_cases"] + stats["n_incomplete_cases"] == 125
        assert stats["n_incomplete_cases"] > 0
        expected_complete_elapsed = [t.elapsed_minutes for t in traces if t.status == "complete"]
        assert abs(stats["elapsed_minutes"]["mean"] - (sum(expected_complete_elapsed) / len(expected_complete_elapsed))) < 1e-9


def test_event_log_only_without_opened_at_still_reconciles() -> None:
    """When Cases/opened_at is absent (Event_Log-only), waits+processing still reconcile."""
    wb_path = WORKBOOKS[0]
    ing = ingest_file(wb_path)
    prof = infer_missing_profile_fields(ing.profile, wb_path)  # type: ignore[arg-type]

    traces_no_cases = reconstruct_log(ing.events, prof, cases=None)
    assert len(traces_no_cases) == 125
    for tr in traces_no_cases:
        assert len(tr.clock_anomalies) == 0
        assert abs(tr.reconciliation_gap_minutes) < 1e-9
        # Without opened_at, first wait W1 is absent, so number of waits == len(ordered_path) - 1
        assert len(tr.waits) == len(tr.ordered_path) - 1


def test_missing_profile_definitions_raise_instead_of_silently_assuming() -> None:
    """Raw profile missing processing_definition/terminal_activities raises ValueError."""
    wb_path = WORKBOOKS[0]
    ing = ingest_file(wb_path)
    raw_prof = load_domain_profile(wb_path)
    assert raw_prof.processing_definition is None
    assert raw_prof.terminal_activities is None

    with pytest.raises(ValueError, match="missing"):
        reconstruct_log(ing.events, raw_prof, cases=ing.cases)


def test_clock_anomalies_and_timestamp_ties_shuffle_invariance() -> None:
    """Negative durations & unpaired events are flagged explicitly and ties are deterministic."""
    wb_path = WORKBOOKS[0]
    prof = infer_missing_profile_fields(load_domain_profile(wb_path), wb_path)

    # Synthetic events with timestamp ties, negative wait (overlap), negative proc, unpaired start
    t0 = pd.Timestamp("2026-06-01T10:00:00Z")
    rows = [
        {
            "event_id": "Z1-01-S",
            "case_id": "Z1",
            "activity": "StepOne",
            "timestamp": t0,
            "resource": "R1",
            "lifecycle": "Start",
            "attributes": {"step_instance": 1},
        },
        {
            "event_id": "Z1-01-E",
            "case_id": "Z1",
            "activity": "StepOne",
            "timestamp": t0 + pd.Timedelta(minutes=10),
            "resource": "R1",
            "lifecycle": "Complete",
            "attributes": {"step_instance": 1},
        },
        {
            "event_id": "Z1-02-S",
            "case_id": "Z1",
            "activity": "StepTwo",
            "timestamp": t0 + pd.Timedelta(minutes=5),  # starts before StepOne finishes -> -5m wait
            "resource": "R2",
            "lifecycle": "Start",
            "attributes": {"step_instance": 2},
        },
        {
            "event_id": "Z1-02-E",
            "case_id": "Z1",
            "activity": "StepTwo",
            "timestamp": t0 + pd.Timedelta(minutes=5),  # 0-min tie
            "resource": "R2",
            "lifecycle": "Complete",
            "attributes": {"step_instance": 2},
        },
        {
            "event_id": "Z1-03-S",
            "case_id": "Z1",
            "activity": "StepThree",
            "timestamp": t0 + pd.Timedelta(minutes=20),
            "resource": "R2",
            "lifecycle": "Start",
            "attributes": {"step_instance": 3},
        },
        {
            "event_id": "Z1-03-E",
            "case_id": "Z1",
            "activity": "StepThree",
            "timestamp": t0 + pd.Timedelta(minutes=12),  # negative proc -> -8m
            "resource": "R2",
            "lifecycle": "Complete",
            "attributes": {"step_instance": 3},
        },
        {
            "event_id": "Z1-04-S",
            "case_id": "Z1",
            "activity": "StepOne",
            "timestamp": t0 + pd.Timedelta(minutes=25),  # unpaired Start -> incomplete
            "resource": "R1",
            "lifecycle": "Start",
            "attributes": {"step_instance": 4},
        },
    ]
    df_case = pd.DataFrame(rows)
    tr1 = reconstruct_case(df_case, prof, opened_at=t0 - pd.Timedelta(minutes=20))
    tr2 = reconstruct_case(df_case.sample(frac=1.0, random_state=11), prof, opened_at=t0 - pd.Timedelta(minutes=20))

    assert json.dumps(tr1.to_dict(), sort_keys=True) == json.dumps(tr2.to_dict(), sort_keys=True)
    assert tr1.status == "incomplete"
    anomaly_types = {a.anomaly_type for a in tr1.clock_anomalies}
    assert {"negative_transition_wait", "negative_processing", "unpaired_start"}.issubset(anomaly_types)
    assert tr1.repeat_counts == {"StepOne": 1}
    assert any(w.minutes == -5.0 for w in tr1.waits)
    assert any(p.minutes == -8.0 for p in tr1.processing)

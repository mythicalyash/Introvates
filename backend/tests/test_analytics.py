"""Tests for the pure-pandas process analytics engine across real PS-03 workbooks."""

from __future__ import annotations

import ast
import math
from pathlib import Path

import pandas as pd
import pytest

from baseline_io import load_baseline, save_baseline
from crosscheck import crosscheck_dfg_counts
from engine.analytics import AnalyticsAssumptions, analyze_process
from engine.conformance import ConformanceAssumptions
from engine.reconstruct import reconstruct_log
from ingest import ingest_file
from profile import infer_missing_profile_fields

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
ENGINE_DIR = Path(__file__).resolve().parents[1] / "engine"


def _workbooks() -> list[Path]:
    return sorted(p for p in DATA_DIR.glob("*.xlsx") if p.is_file())


def test_real_workbooks_analytics_and_pm4py_dfg_exact_match() -> None:
    """Verify DFG counts match PM4Py 1:1, bottleneck math, variants, rework, and determinism."""
    workbooks = _workbooks()
    assert len(workbooks) == 4

    conf_cfg = ConformanceAssumptions(
        approval_activities=[],
        allow_missing_approval_activities=True,
    )

    for wb in workbooks:
        ing = ingest_file(wb)
        assert ing.profile is not None
        prof = infer_missing_profile_fields(ing.profile, wb)

        analytics, baseline = analyze_process(
            ing.events,
            prof,
            cases=ing.cases,
            mode="fit",
            conformance_assumptions=conf_cfg,
        )

        # 1. Exact DFG match against pm4py.discover_dfg
        dfg_check = crosscheck_dfg_counts(wb)
        assert dfg_check["exact_match"] is True
        assert dfg_check["total_transitions"] > 0

        # 2. Bottleneck mathematical invariant: total_delay_minutes == frequency * mean_wait_minutes
        for edge in analytics.dfg_edges:
            assert edge.total_delay_minutes == pytest.approx(
                edge.frequency * edge.mean_wait_minutes, abs=1e-9
            )
            assert edge.example_case_ids
            assert edge.event_ids

        b_keys = [
            (-b.total_delay_minutes, -b.p90_wait_minutes, b.from_activity, b.to_activity)
            for b in analytics.bottlenecks
        ]
        assert b_keys == sorted(b_keys)
        assert [b.rank for b in analytics.bottlenecks] == list(
            range(1, len(analytics.bottlenecks) + 1)
        )

        # 3. Variants evidence threshold derived monotonically from dataset size
        expected_thresh = max(2, math.ceil(AnalyticsAssumptions().min_variant_share * analytics.n_total_cases))
        assert analytics.min_variant_cases_threshold == expected_thresh
        for var in analytics.variants:
            assert var.insufficient_evidence == (var.frequency < expected_thresh)
            if var.conformance == "INCOMPLETE":
                assert var.mean_elapsed_minutes is None
                assert var.median_elapsed_minutes is None
            else:
                assert var.mean_elapsed_minutes is not None
                assert var.median_elapsed_minutes is not None

        # 4. Rework summary reconciles cleanly against traces with repeated steps
        traces = reconstruct_log(ing.events, prof, cases=ing.cases)
        expected_rework_cases = sum(
            1 for t in traces if t.status == "complete" and bool(t.repeat_counts)
        )
        assert analytics.rework.n_evaluated_cases == analytics.n_complete_cases
        assert analytics.rework.n_rework_cases == expected_rework_cases
        assert analytics.rework.total_extra_minutes > 0.0
        assert analytics.rework.mean_extra_minutes_per_rework_case is not None
        assert analytics.rework.mean_extra_minutes_per_rework_case > 0.0
        assert analytics.rework.event_ids

        # 5. Actor & handoff summaries carry sample size & correlational phrasing
        assert analytics.actor_workloads
        assert analytics.actor_step_workloads
        for w in analytics.actor_workloads + analytics.actor_step_workloads:
            assert "associated with" in w.note
            assert "n=" in w.note
        for h in analytics.handoffs:
            assert h.from_actor != h.to_actor
            assert "associated with" in h.note
            assert f"n={h.frequency}" in h.note

        # 6. Weekly trends ordered chronologically and cover all cases
        week_starts = [p.week_start_utc for p in analytics.weekly_trends]
        assert week_starts == sorted(week_starts)
        assert sum(p.opened_cases for p in analytics.weekly_trends) == analytics.n_total_cases
        assert (
            sum(p.completed_throughput for p in analytics.weekly_trends)
            == analytics.n_complete_cases
        )

        # 7. Shuffle determinism: byte-identical JSON output under shuffled event rows
        shuffled_events = ing.events.sample(frac=1.0, random_state=42).reset_index(drop=True)
        shuffled_cases = (
            ing.cases.sample(frac=1.0, random_state=42).reset_index(drop=True)
            if ing.cases is not None
            else None
        )
        analytics_shuf, baseline_shuf = analyze_process(
            shuffled_events,
            prof,
            cases=shuffled_cases,
            mode="fit",
            conformance_assumptions=conf_cfg,
        )
        assert analytics_shuf.to_json() == analytics.to_json()
        assert baseline_shuf.to_json() == baseline.to_json()


def test_apply_mode_keeps_baseline_frozen_and_scales_threshold(tmp_path: Path) -> None:
    """Verify fit/apply split keeps baseline stats frozen on an unseen batch."""
    wb = _workbooks()[0]
    ing = ingest_file(wb)
    assert ing.profile is not None
    assert ing.cases is not None
    prof = infer_missing_profile_fields(ing.profile, wb)

    all_cids = sorted(ing.events["case_id"].astype(str).unique().tolist())
    split_idx = len(all_cids) - 25
    fit_cids = set(all_cids[:split_idx])
    batch_cids = set(all_cids[split_idx:])

    fit_events = ing.events[ing.events["case_id"].isin(fit_cids)].copy()
    fit_cases = ing.cases[ing.cases["case_id"].isin(fit_cids)].copy()
    batch_events = ing.events[ing.events["case_id"].isin(batch_cids)].copy()
    batch_cases = ing.cases[ing.cases["case_id"].isin(batch_cids)].copy()

    conf_cfg = ConformanceAssumptions(
        approval_activities=[],
        allow_missing_approval_activities=True,
    )

    _, fitted_baseline = analyze_process(
        fit_events,
        prof,
        cases=fit_cases,
        mode="fit",
        conformance_assumptions=conf_cfg,
    )
    bl_path = save_baseline(fitted_baseline, tmp_path / "frozen_baseline.json")
    frozen = load_baseline(bl_path)

    with pytest.raises(ValueError, match="Frozen BaselineStats is required"):
        analyze_process(
            batch_events,
            prof,
            cases=batch_cases,
            mode="apply",
            conformance_assumptions=conf_cfg,
        )

    batch_analytics, returned_bl = analyze_process(
        batch_events,
        prof,
        cases=batch_cases,
        mode="apply",
        baseline=frozen,
        conformance_assumptions=conf_cfg,
    )

    assert returned_bl.to_json() == frozen.to_json()
    assert batch_analytics.mode == "apply"
    assert batch_analytics.n_total_cases == len(batch_cids)
    assert batch_analytics.baseline_reference.n_total_cases == len(fit_cids)
    assert batch_analytics.min_variant_cases_threshold == max(2, math.ceil(0.04 * len(batch_cids)))
    assert batch_analytics.batch_vs_baseline is not None
    assert batch_analytics.batch_vs_baseline["n_baseline_complete_cases"] == frozen.n_complete_cases


def test_missing_resource_column_graceful() -> None:
    """Verify resource analytics return empty lists cleanly when resource is absent."""
    wb = _workbooks()[1]
    ing = ingest_file(wb)
    assert ing.profile is not None
    prof = infer_missing_profile_fields(ing.profile, wb)

    events_no_res = ing.events.drop(columns=["resource"]).copy()
    analytics, _ = analyze_process(
        events_no_res,
        prof,
        cases=ing.cases,
        mode="fit",
        conformance_assumptions=ConformanceAssumptions(
            approval_activities=[],
            allow_missing_approval_activities=True,
        ),
    )
    assert analytics.actor_workloads == []
    assert analytics.actor_step_workloads == []
    assert analytics.handoffs == []
    assert analytics.dfg_edges


def test_engine_ast_zero_io_and_zero_pm4py() -> None:
    """Assert pure-pandas engine modules have zero I/O or pm4py imports."""
    forbidden_modules = {"os", "pathlib", "io", "shutil", "socket", "urllib", "requests", "httpx", "pm4py"}
    forbidden_calls = {"open", "read_excel", "read_csv", "to_csv", "to_excel"}
    for py_path in sorted(ENGINE_DIR.glob("*.py")):
        tree = ast.parse(py_path.read_text(encoding="utf-8"), filename=str(py_path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    root = alias.name.split(".")[0]
                    assert root not in forbidden_modules, f"{py_path.name} imports {root}"
            elif isinstance(node, ast.ImportFrom) and node.module:
                root = node.module.split(".")[0]
                assert root not in forbidden_modules, f"{py_path.name} imports from {root}"
            elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                assert node.func.id not in forbidden_calls, f"{py_path.name} calls {node.func.id}"
            elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                assert node.func.attr not in forbidden_calls, f"{py_path.name} calls .{node.func.attr}"

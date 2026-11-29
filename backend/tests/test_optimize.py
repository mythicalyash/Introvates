"""Tests for pure replay simulation, bootstrap CIs, cost assumptions, and recommendations."""

from __future__ import annotations

from dataclasses import replace
import json
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from app.main import create_app
from engine.conformance import ConformanceAssumptions, fit_baseline
from engine.optimize import (
    OptimizationAssumptions,
    SimulationSpec,
    determine_cost_assumptions,
    simulate_intervention,
)
from engine.reconstruct import reconstruct_log
from ingest import ingest_file
from profile import infer_missing_profile_fields

DATA_DIR = Path(__file__).resolve().parents[2] / "data"


def _workbooks() -> list[Path]:
    return sorted(p for p in DATA_DIR.glob("*.xlsx") if p.is_file())


def test_simulate_zero_pct_and_100_pct_wait_invariants_and_recommendations_all_domains() -> None:
    """Verify 0% invariance, 100% wait-only exact subtraction, mandatory warning, and rankings."""
    isolated_app = create_app()
    with TestClient(isolated_app) as client:
        domains = client.get("/api/domains").json()["domains"]
        assert len(domains) == 4

        for d_item in domains:
            did = d_item["domain_id"]
            wb_path = DATA_DIR / d_item["source_file"]
            ing = ingest_file(wb_path)
            assert ing.profile is not None
            prof = infer_missing_profile_fields(ing.profile, wb_path)
            traces = reconstruct_log(ing.events, prof, cases=ing.cases)
            complete_traces = [t for t in traces if t.status == "complete"]

            # Inspect bottlenecks dynamically (zero activity literals)
            bn = client.get("/api/bottlenecks", params={"domain": did}).json()["bottlenecks"]
            top_b = bn[0]
            from_act = top_b["from_activity"]
            to_act = top_b["to_activity"]

            # 1. Speedup 0% -> exact unchanged baseline mean, median, p90, and [0, 0] delta CIs
            r_zero = client.post(
                "/api/simulate",
                params={"domain": did},
                json={
                    "action": "scale",
                    "target_type": "transition",
                    "from_activity": from_act,
                    "to_activity": to_act,
                    "wait_speedup_pct": 0.0,
                },
            )
            assert r_zero.status_code == 200, r_zero.text
            zero = r_zero.json()
            assert zero["after"]["mean_minutes"] == zero["before"]["mean_minutes"]
            assert zero["after"]["median_minutes"] == zero["before"]["median_minutes"]
            assert zero["after"]["p90_minutes"] == zero["before"]["p90_minutes"]
            assert zero["delta"]["mean_saved_minutes"] == 0.0
            assert zero["delta"]["median_saved_minutes"] == 0.0
            assert zero["delta"]["p90_saved_minutes"] == 0.0
            assert zero["delta"]["mean_saved_ci_95"] == [0.0, 0.0]
            assert zero["delta"]["median_saved_ci_95"] == [0.0, 0.0]
            assert zero["delta"]["p90_saved_ci_95"] == [0.0, 0.0]

            # 2. Speedup 100% wait-only -> exact reduction per affected case and exact replay quantiles
            r_full_1 = client.post(
                "/api/simulate",
                params={"domain": did},
                json={
                    "action": "scale",
                    "target_type": "transition",
                    "from_activity": from_act,
                    "to_activity": to_act,
                    "wait_speedup_pct": 100.0,
                },
            )
            r_full_2 = client.post(
                "/api/simulate",
                params={"domain": did},
                json={
                    "action": "scale",
                    "target_type": "transition",
                    "from_activity": from_act,
                    "to_activity": to_act,
                    "wait_speedup_pct": 100.0,
                },
            )
            assert r_full_1.status_code == 200, r_full_1.text
            # Determinism across repeated calls
            assert r_full_1.content == r_full_2.content
            full = r_full_1.json()

            # Compute independent exact per-case wait sums directly from complete traces
            expected_saved_by_case = {}
            for tr in complete_traces:
                wt_sum = sum(
                    w.minutes
                    for w in tr.waits
                    if w.from_activity == from_act and w.to_activity == to_act
                )
                if wt_sum > 0:
                    expected_saved_by_case[tr.case_id] = wt_sum

            assert full["n_affected_cases"] == len(expected_saved_by_case)
            assert full["delta"]["mean_saved_minutes"] == pytest.approx(
                sum(expected_saved_by_case.values()) / len(complete_traces), abs=1e-9
            )
            for row in full["affected_cases_sample"]:
                cid = row["case_id"]
                assert row["saved_minutes"] == pytest.approx(expected_saved_by_case[cid], abs=1e-9)
                assert row["before_minutes"] - row["after_minutes"] == pytest.approx(
                    expected_saved_by_case[cid], abs=1e-9
                )

            ci_mean = full["delta"]["mean_saved_ci_95"]
            assert ci_mean[0] <= full["delta"]["mean_saved_minutes"] <= ci_mean[1]
            assert full["cost_assumptions"]["cost_rate_source"] == "assumption"
            assert full["cost_assumptions"]["cases_per_year_source"] == "assumption"
            assert full["cost_assumptions"]["cost_rate_per_hour"] > 0.0

            # 3. Removing a mandatory control is allowed but must return a compliance warning
            assert prof.mandatory_controls
            mand_act = prof.mandatory_controls[0].activity
            r_rm = client.post(
                "/api/simulate",
                params={"domain": did},
                json={
                    "action": "remove_step",
                    "target_type": "activity",
                    "activity": mand_act,
                },
            )
            assert r_rm.status_code == 200, r_rm.text
            rm = r_rm.json()
            assert rm["delta"]["mean_saved_minutes"] > 0.0
            assert rm["compliance_warnings"]
            warn = rm["compliance_warnings"][0]
            assert warn["code"] == "MANDATORY_CONTROL_REMOVED"
            assert warn["severity"] == "high"
            assert warn["activity"] == mand_act
            assert warn["cell_refs"]

            # 4. Recommendations cover bottlenecks, rework, automation, and skipped controls cleanly
            r_rec = client.get("/api/recommendations", params={"domain": did})
            assert r_rec.status_code == 200, r_rec.text
            rec_body = r_rec.json()
            recs = rec_body["recommendations"]
            assert recs
            assert [r["rank"] for r in recs] == list(range(1, len(recs) + 1))

            cats = {r["category"] for r in recs}
            assert {
                "cut_bottleneck_wait",
                "remove_avoidable_rework",
                "automate_step",
                "enforce_skipped_control",
            }.issubset(cats)

            serialized = json.dumps(rec_body).casefold()
            assert "caused by" not in serialized
            for rec in recs:
                assert "associated with" in rec["summary"].casefold()
                assert rec["evidence"]["sample_size_n"] > 0
                assert rec["evidence"]["event_ids"]
                assert rec["confidence"] in {"high", "medium", "low"}
                assert rec["caveat"]
                assert rec["epistemic_type"] in {"observed fact", "computed statistic", "assumption"}


def test_editable_cost_assumptions_and_workbook_cost_precedence() -> None:
    """Verify workbook cost precedence, POST /api/simulate overrides, and PUT /api/assumptions."""
    isolated_app = create_app()
    with TestClient(isolated_app) as client:
        domains = client.get("/api/domains").json()["domains"]
        d0 = domains[0]
        did = d0["domain_id"]
        bn = client.get("/api/bottlenecks", params={"domain": did}).json()["bottlenecks"][0]

        # Override money assumptions directly on POST /api/simulate
        r_ov = client.post(
            "/api/simulate",
            params={"domain": did},
            json={
                "action": "scale",
                "target_type": "transition",
                "from_activity": bn["from_activity"],
                "to_activity": bn["to_activity"],
                "wait_speedup_pct": 100.0,
                "cost_rate_per_hour": 160.0,
                "cases_per_year": 1000,
            },
        )
        assert r_ov.status_code == 200
        ov = r_ov.json()
        assert ov["cost_assumptions"]["cost_rate_per_hour"] == 160.0
        assert ov["cost_assumptions"]["cases_per_year"] == 1000
        assert ov["cost_assumptions"]["cost_rate_source"] == "assumption"
        expected_ann = (ov["delta"]["mean_saved_minutes"] / 60.0) * 1000 * 160.0
        assert ov["money_saved"]["annual_cost_savings"] == pytest.approx(expected_ann, abs=1e-9)

        # Updating domain assumptions via PUT /api/assumptions flows into /api/recommendations
        put_r = client.put(
            "/api/assumptions",
            params={"domain": did},
            json={"cost_rate_per_hour": 200.0, "cases_per_year": 2000, "automation_speedup_pct": 60.0},
        )
        assert put_r.status_code == 200
        recs_after = client.get("/api/recommendations", params={"domain": did}).json()
        assert recs_after["cost_assumptions"]["cost_rate_per_hour"] == 200.0
        assert recs_after["cost_assumptions"]["cases_per_year"] == 2000

        # Invalid simulation inputs return structured 400 invalid_assumptions
        bad = client.post(
            "/api/simulate",
            params={"domain": did},
            json={
                "action": "scale",
                "target_type": "activity",
                "activity": "NON_EXISTENT_STEP",
                "processing_speedup_pct": 50.0,
            },
        )
        assert bad.status_code == 400
        assert bad.json()["error"] == "invalid_assumptions"

    # Unit check: DomainProfile with explicit workbook cost_rates uses workbook source first
    wb = _workbooks()[0]
    ing = ingest_file(wb)
    assert ing.profile is not None
    prof = infer_missing_profile_fields(ing.profile, wb)
    traces = reconstruct_log(ing.events, prof, cases=ing.cases)
    bl = fit_baseline(traces, prof)

    prof_with_cost = replace(
        prof,
        cost_rates={"cost_rate_per_hour": 95.0},
        source_of_each_field={**prof.source_of_each_field, "cost_rates": "workbook:Policies!A6:B6"},
    )
    resolved = determine_cost_assumptions(prof_with_cost, traces, OptimizationAssumptions())
    assert resolved.cost_rate_per_hour == 95.0
    assert resolved.cost_rate_source == "workbook:Policies!A6:B6"

    act_target = prof.standard_paths[0].steps[1].activity  # type: ignore[index]
    sim_res = simulate_intervention(
        traces,
        prof_with_cost,
        bl,
        SimulationSpec(action="scale", target_type="activity", activity=act_target, processing_speedup_pct=0.0),
    )
    assert sim_res["after"]["mean_minutes"] == sim_res["before"]["mean_minutes"]
    assert sim_res["cost_assumptions"]["cost_rate_source"] == "workbook:Policies!A6:B6"

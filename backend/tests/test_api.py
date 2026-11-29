"""Integration and contract tests for the thin FastAPI layer across all PS-03 domains."""

from __future__ import annotations

import ast
import math
from pathlib import Path

from fastapi.testclient import TestClient
import pandas as pd
import pytest

from app.main import app, create_app
from app.registry import DataQualityError
from engine.views import ALL_FINDING_TYPES
from ingest import ColumnCandidate, QualitySummary, SchemaDetectionError

BACKEND_DIR = Path(__file__).resolve().parents[1]


def _assert_meta(payload: dict, expected_domain: str | None = None) -> None:
    meta = payload["meta"]
    for key in (
        "domain",
        "analysis_id",
        "generated_at",
        "baseline_version",
        "n_cases",
        "assumptions_used",
    ):
        assert key in meta
    if expected_domain is not None:
        assert meta["domain"] == expected_domain
        assert meta["n_cases"] > 0


def test_all_endpoints_across_all_four_domains() -> None:
    """Exercise every GET endpoint across all startup-loaded PS-03 domains."""
    with TestClient(app) as client:
        assert client.get("/health").json() == {"status": "ok"}

        domains_resp = client.get("/api/domains")
        assert domains_resp.status_code == 200
        domains_body = domains_resp.json()
        _assert_meta(domains_body)
        domains = domains_body["domains"]
        expected_wbs = sorted(p.name for p in (BACKEND_DIR.parent / "data").glob("*.xlsx") if p.is_file())
        assert len(domains) == len(expected_wbs)

        domain_ids = [d["domain_id"] for d in domains]
        assert domain_ids == sorted(domain_ids)

        for d_item in domains:
            did = d_item["domain_id"]
            assert d_item["quality_summary"]["counts"]["events"] > 0
            assert d_item["known_activities"]

            # 1. KPIs + deterministic repeat check
            kpis_r1 = client.get("/api/kpis", params={"domain": did})
            kpis_r2 = client.get("/api/kpis", params={"domain": did})
            assert kpis_r1.status_code == 200
            assert kpis_r1.content == kpis_r2.content
            kpis = kpis_r1.json()
            _assert_meta(kpis, did)
            assert kpis["sla_metrics"]["breach_count"] is None
            assert kpis["sla_metrics"]["epistemic_type"] == "assumption"
            assert kpis["cost_metrics"]["estimated_rework_cost"] is None
            assert kpis["cost_metrics"]["epistemic_type"] == "assumption"
            assert kpis["cost_metrics"]["projected_wait_debt"] > 0.0
            assert kpis["cost_metrics"]["effective_cost_rate_per_hour"] > 0.0
            assert kpis["rework_summary"]["rework_rate"] > 0.0

            # 2. Process graph layers: observed, standard, diff
            for layer in ("observed", "standard", "diff"):
                pg_r = client.get("/api/process-graph", params={"domain": did, "layer": layer})
                assert pg_r.status_code == 200
                pg = pg_r.json()
                _assert_meta(pg, did)
                assert pg["layer"] == layer
                assert pg["nodes"]
                assert pg["edges"]
                assert any(n["skipped_case_count"] > 0 for n in pg["nodes"] if n.get("control_label"))
                if layer in ("observed", "diff"):
                    assert any(e["is_rework_edge"] for e in pg["edges"])
                    assert all(
                        e["wait_severity"] in {"low", "elevated", "critical", "unknown"}
                        for e in pg["edges"]
                    )

            # 3. Bottlenecks
            bn_r = client.get("/api/bottlenecks", params={"domain": did, "limit": 5})
            assert bn_r.status_code == 200
            bn = bn_r.json()
            _assert_meta(bn, did)
            assert len(bn["bottlenecks"]) <= 5
            top_b = bn["bottlenecks"][0]
            assert top_b["total_delay_minutes"] == pytest.approx(
                top_b["frequency"] * top_b["mean_wait_minutes"], abs=1e-9
            )

            # 4. Variants
            var_r = client.get("/api/variants", params={"domain": did})
            assert var_r.status_code == 200
            var_body = var_r.json()
            _assert_meta(var_body, did)
            expected_min_thresh = max(
                2,
                math.ceil(
                    var_body["meta"]["assumptions_used"]["min_variant_share"]
                    * kpis["case_counts"]["n_total_cases"]
                ),
            )
            assert var_body["min_variant_cases_threshold"] == expected_min_thresh
            assert any(v["insufficient_evidence"] for v in var_body["variants"])

            # 5. Deviations
            dev_r = client.get("/api/deviations", params={"domain": did})
            assert dev_r.status_code == 200
            dev_body = dev_r.json()
            _assert_meta(dev_body, did)
            assert {r["finding_type"] for r in dev_body["by_finding_type"]} == set(ALL_FINDING_TYPES)
            assert all("impact_counts" in r and "primary_impact" in r for r in dev_body["by_finding_type"])
            assert len(dev_body["by_impact"]) == 5

            # 6. Cases listing (pagination + filters + search + sort)
            cases_r = client.get(
                "/api/cases",
                params={
                    "domain": did,
                    "conformance": "DEVIATING",
                    "status": "complete",
                    "sort_by": "elapsed_minutes",
                    "sort_dir": "desc",
                    "page": 1,
                    "page_size": 10,
                },
            )
            assert cases_r.status_code == 200
            cases_body = cases_r.json()
            _assert_meta(cases_body, did)
            assert cases_body["total_items"] > 0
            assert 1 <= len(cases_body["items"]) <= 10
            el_list = [it["elapsed_minutes"] for it in cases_body["items"]]
            assert el_list == sorted(el_list, reverse=True)

            # 7. Single case deep forensics
            sample_cid = cases_body["items"][0]["case_id"]
            detail_r = client.get(f"/api/cases/{sample_cid}", params={"domain": did})
            assert detail_r.status_code == 200
            detail = detail_r.json()
            _assert_meta(detail, did)
            assert detail["case_id"] == sample_cid
            assert detail["events"]
            assert detail["narrative"]["paragraphs"]
            assert detail["narrative"]["facts"]
            assert detail["standard_vs_observed_diff"]["steps"]

            # 8. 6-dimension health radar
            radar_r = client.get("/api/health-radar", params={"domain": did})
            assert radar_r.status_code == 200
            radar = radar_r.json()
            _assert_meta(radar, did)
            assert len(radar["dimensions"]) == 6
            assert 0.0 <= radar["baseline_overall_score"] <= 100.0
            for dim in radar["dimensions"]:
                assert dim["formula"]
                assert dim["inputs"]
                assert 0.0 <= dim["value"] <= 100.0
                assert 0.0 <= dim["baseline_value"] <= 100.0

            # 9. Volume heatmap (weekday_hour & activity_week & avg_wait)
            hm_ev_r = client.get(
                "/api/volume-heatmap",
                params={"domain": did, "mode": "weekday_hour", "metric": "events"},
            )
            assert hm_ev_r.status_code == 200
            hm_ev = hm_ev_r.json()
            _assert_meta(hm_ev, did)
            assert len(hm_ev["rows"]) == 7
            assert len(hm_ev["cols"]) == 24
            assert sum(c["count"] for c in hm_ev["cells"]) == d_item["quality_summary"]["counts"]["events"]

            hm_cs_r = client.get(
                "/api/volume-heatmap",
                params={"domain": did, "mode": "weekday_hour", "metric": "case_starts"},
            )
            assert hm_cs_r.status_code == 200
            assert sum(c["count"] for c in hm_cs_r.json()["cells"]) == kpis["case_counts"]["n_total_cases"]

            hm_aw_r = client.get(
                "/api/volume-heatmap",
                params={"domain": did, "mode": "weekday_hour", "metric": "avg_wait"},
            )
            assert hm_aw_r.status_code == 200
            hm_aw = hm_aw_r.json()
            assert hm_aw["max_avg_wait_minutes"] is None or hm_aw["max_avg_wait_minutes"] >= 0.0
            assert sum(c["case_start_count"] for c in hm_aw["cells"]) == kpis["case_counts"]["n_total_cases"]

            # 10. Weekly trends
            tr_r = client.get("/api/trends", params={"domain": did})
            assert tr_r.status_code == 200
            tr_body = tr_r.json()
            _assert_meta(tr_body, did)
            assert sum(pt["opened_cases"] for pt in tr_body["weekly_trends"]) == kpis["case_counts"]["n_total_cases"]
            for pt in tr_body["weekly_trends"]:
                assert "rework_cases" in pt
                assert "rework_rate" in pt

            # 11. Assumptions read
            as_r = client.get("/api/assumptions", params={"domain": did})
            assert as_r.status_code == 200
            as_body = as_r.json()
            _assert_meta(as_body, did)
            assert as_body["known_activities"]


def test_assumptions_put_updates_views_without_refitting_baseline() -> None:
    """Verify PUT /api/assumptions triggers recomputation against frozen BaselineStats."""
    isolated_app = create_app()
    with TestClient(isolated_app) as client:
        domains = client.get("/api/domains").json()["domains"]
        d0 = domains[0]
        did = d0["domain_id"]
        baseline_before = d0["baseline_summary"]
        kpis_before = client.get("/api/kpis", params={"domain": did}).json()

        # Select the activity in this domain that exhibits self-repeats without hardcoding literals.
        cases_all = client.get(
            "/api/cases", params={"domain": did, "finding": "REWORK_LOOP", "page_size": 100}
        ).json()["items"]
        assert cases_all
        first_cid = cases_all[0]["case_id"]
        first_trace = client.get(f"/api/cases/{first_cid}", params={"domain": did}).json()["trace"]
        repeated_acts = sorted(first_trace["repeat_counts"].keys())
        assert repeated_acts

        put_r = client.put(
            "/api/assumptions",
            params={"domain": did},
            json={
                "approval_activities": [repeated_acts[0]],
                "hourly_cost_rate": 120.0,
                "sla_target_minutes": 1000.0,
                "wait_delay_percentile": "p75",
            },
        )
        assert put_r.status_code == 200
        put_body = put_r.json()
        assert put_body["meta"]["analysis_id"] != kpis_before["meta"]["analysis_id"]
        assert put_body["meta"]["baseline_version"] == kpis_before["meta"]["baseline_version"]

        # Baseline summary remained completely frozen (strict fit/apply split)
        d0_after = client.get("/api/domains", params={"domain": did}).json()["domains"][0]
        assert d0_after["baseline_summary"] == baseline_before

        kpis_after = client.get("/api/kpis", params={"domain": did}).json()
        assert kpis_after["cost_metrics"]["hourly_cost_rate"] == 120.0
        assert kpis_after["cost_metrics"]["estimated_rework_cost"] > 0.0
        assert kpis_after["sla_metrics"]["sla_target_minutes"] == 1000.0
        assert kpis_after["sla_metrics"]["breach_count"] is not None
        assert kpis_after["findings_summary"]["by_finding_type"]["REPEATED_APPROVAL"] > 0


def test_structured_errors_cors_and_openapi() -> None:
    """Verify 404/400/422 structured errors, OpenAPI spec, and CORS headers."""
    with TestClient(app) as client:
        oa = client.get("/openapi.json")
        assert oa.status_code == 200
        paths = oa.json()["paths"]
        for expected_path in (
            "/api/domains",
            "/api/kpis",
            "/api/process-graph",
            "/api/bottlenecks",
            "/api/variants",
            "/api/deviations",
            "/api/cases",
            "/api/cases/{case_id}",
            "/api/health-radar",
            "/api/volume-heatmap",
            "/api/trends",
            "/api/assumptions",
        ):
            assert expected_path in paths

        # CORS preflight
        opt = client.options(
            "/api/kpis",
            headers={
                "Origin": "http://localhost:5173",
                "Access-Control-Request-Method": "GET",
            },
        )
        assert opt.status_code == 200
        assert opt.headers.get("access-control-allow-origin") == "*"

        # Unknown domain
        bad_dom = client.get("/api/kpis", params={"domain": "unknown_domain"})
        assert bad_dom.status_code == 404
        assert bad_dom.json()["error"] == "domain_not_found"
        assert len(bad_dom.json()["details"]["available_domains"]) == 4

        # Missing domain query parameter
        miss_dom = client.get("/api/kpis")
        assert miss_dom.status_code == 404
        assert miss_dom.json()["error"] == "domain_not_found"

        # Unknown case id
        did = bad_dom.json()["details"]["available_domains"][0]
        bad_case = client.get("/api/cases/NO_SUCH_CASE", params={"domain": did})
        assert bad_case.status_code == 404
        assert bad_case.json()["error"] == "case_not_found"

        # Invalid approval_activities in PUT /api/assumptions
        bad_assump = client.put(
            "/api/assumptions",
            params={"domain": did},
            json={"approval_activities": ["NON_EXISTENT_ACTIVITY"]},
        )
        assert bad_assump.status_code == 400
        assert bad_assump.json()["error"] == "invalid_assumptions"
        assert bad_assump.json()["details"]["unknown_activities"] == ["NON_EXISTENT_ACTIVITY"]


def test_data_quality_and_schema_error_handlers() -> None:
    """Verify 422 handlers serialize QualitySummary and SchemaDetectionError cleanly."""
    test_app = create_app()

    @test_app.get("/_test/dq-error")
    def _raise_dq() -> None:
        qs = QualitySummary(
            source_file="bad.xlsx",
            file_format="xlsx",
            domain_id=None,
            timezone_used="UTC",
            timezone_source="default_utc",
            sheet_selected="Log",
            cases_sheet_selected=None,
            resource_sheet_selected=None,
            column_mapping={"case_id": "c1", "activity": "c2", "timestamp": "c3"},
            detection_confidence={"case_id": 0.9, "activity": 0.9, "timestamp": 0.9},
            detection_reasons={},
            tie_break_rule="original_row_order",
            counts={"raw_event_rows": 2, "events": 0, "quarantined_rows": 2},
        )
        raise DataQualityError("No valid rows.", quality_summary=qs.to_dict())

    @test_app.get("/_test/schema-error")
    def _raise_schema() -> None:
        raise SchemaDetectionError(
            "Low confidence column detection.",
            ambiguous_fields=["timestamp"],
            field_confidences={"timestamp": 0.45},
            candidates_by_field={
                "timestamp": [
                    ColumnCandidate(
                        column="col_t",
                        confidence=0.45,
                        reasons=["partial date signal"],
                        sample_values=["2026-01-01"],
                    )
                ]
            },
            sheet_candidates=[],
        )

    client = TestClient(test_app)
    r_dq = client.get("/_test/dq-error")
    assert r_dq.status_code == 422
    assert r_dq.json()["error"] == "data_quality_error"
    assert r_dq.json()["quality_summary"]["counts"]["quarantined_rows"] == 2

    r_sc = client.get("/_test/schema-error")
    assert r_sc.status_code == 422
    assert r_sc.json()["error"] == "schema_detection_low_confidence"
    assert "timestamp" in r_sc.json()["candidates_by_field"]


def test_kpis_recomputed_directly_against_raw_excel() -> None:
    """Spot-check median turnaround and completion counts independently via pandas."""
    with TestClient(app) as client:
        domains = client.get("/api/domains").json()["domains"]
        d0 = domains[0]
        did = d0["domain_id"]
        wb_path = Path(BACKEND_DIR).parent / "data" / d0["source_file"]

        raw_events = pd.read_excel(wb_path, sheet_name="Event_Log")
        raw_cases = pd.read_excel(wb_path, sheet_name="Cases")
        terminal_acts = set(d0["profile_summary"]["terminal_activities"])

        ev_ts = pd.to_datetime(raw_events["timestamp"], utc=True)
        raw_events["ts_utc"] = ev_ts
        cases_opened = dict(
            zip(
                raw_cases["case_id"].astype(str),
                pd.to_datetime(raw_cases["opened_at"], utc=True),
            )
        )
        end_by_case = raw_events.groupby("case_id")["ts_utc"].max()
        last_act_by_case = (
            raw_events.sort_values(["case_id", "ts_utc", "step_instance", "event_id"])
            .groupby("case_id")["activity"]
            .last()
        )
        comp_cids = [cid for cid, act in last_act_by_case.items() if act in terminal_acts]
        comp_elapsed = pd.Series(
            [
                (end_by_case[cid] - cases_opened[str(cid)]).total_seconds() / 60.0
                for cid in comp_cids
            ],
            dtype="float64",
        )

        api_kpis = client.get("/api/kpis", params={"domain": did}).json()
        assert api_kpis["case_counts"]["n_total_cases"] == len(raw_cases)
        assert api_kpis["case_counts"]["n_complete_cases"] == len(comp_cids)
        assert d0["quality_summary"]["counts"]["events"] == len(raw_events)
        assert api_kpis["cycle_time"]["median_elapsed_minutes"] == pytest.approx(
            float(comp_elapsed.quantile(0.50, interpolation="linear")), abs=1e-9
        )
        assert api_kpis["cycle_time"]["mean_elapsed_minutes"] == pytest.approx(
            float(comp_elapsed.mean()), abs=1e-9
        )


def test_routes_contain_zero_io_or_pandas_imports() -> None:
    """Enforce architectural boundary: routes must remain thin without pandas/openpyxl/pm4py."""
    forbidden = {"pandas", "openpyxl", "pm4py"}
    for py_path in sorted((BACKEND_DIR / "app" / "routes").glob("*.py")):
        tree = ast.parse(py_path.read_text(encoding="utf-8"), filename=str(py_path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert alias.name.split(".")[0] not in forbidden, f"{py_path.name} imports {alias.name}"
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert node.module.split(".")[0] not in forbidden, f"{py_path.name} imports {node.module}"


def test_unseen_malformed_file_returns_structured_422() -> None:
    """Uploading corrupt binary bytes with .xlsx extension must return structured 422 JSON, not 500."""
    with TestClient(app) as client:
        domains = client.get("/api/domains").json()["domains"]
        did = domains[0]["domain_id"]
        resp = client.post(
            "/api/unseen/run",
            data={"domain": did},
            files={
                "file": (
                    "corrupt.xlsx",
                    b"not-a-valid-zip-excel",
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )
            },
        )
        assert resp.status_code == 422
        payload = resp.json()
        assert payload["error"] == "data_quality_error"
        assert "quality_summary" in payload
        assert len(payload["quality_summary"]["warnings"]) >= 1


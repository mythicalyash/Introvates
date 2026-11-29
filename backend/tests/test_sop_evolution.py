"""Tests for human-in-the-loop SOP evolution, desire-path adoption, guardrails, and revert."""

from __future__ import annotations

import io
from pathlib import Path

from fastapi.testclient import TestClient
import openpyxl
import pandas as pd
import pytest

from app.main import create_app
from engine.reconstruct import reconstruct_log
from ingest import ingest_file
from profile import infer_missing_profile_fields

DATA_DIR = Path(__file__).resolve().parents[2] / "data"


def _make_holdout_and_desire_xlsx(
    wb_path: Path,
    *,
    n_shortcut_cases: int = 8,
) -> tuple[bytes, list[str]]:
    """Construct an unseen .xlsx containing clean SOP cases + compliant unapproved fast-path cases."""
    ing = ingest_file(wb_path)
    assert ing.profile is not None
    prof = infer_missing_profile_fields(ing.profile, wb_path)
    alt_spec = prof.authorized_alternatives[0]  # type: ignore[index]
    std_steps = [s.activity for s in prof.standard_paths[0].steps]  # type: ignore[index]
    alt_steps = [s.activity for s in alt_spec.steps]
    auth_field = alt_spec.authorization_rule.condition_field  # type: ignore[union-attr]

    raw_ev = pd.read_excel(wb_path, sheet_name="Event_Log")
    raw_cs = pd.read_excel(wb_path, sheet_name="Cases")
    base_ev_rows: list[dict] = []
    base_cs_rows: list[dict] = []

    sample_res = str(raw_ev["actor_id"].dropna().iloc[0])
    sample_dept = str(raw_ev["department"].dropna().iloc[0])
    sample_sys = str(raw_ev["system"].dropna().iloc[0])

    t_anchor = pd.Timestamp("2026-11-10T09:00:00Z")
    created_ids: list[str] = []

    for i in range(n_shortcut_cases):
        cid = f"UNSEEN_DP_{i + 1:02d}"
        created_ids.append(cid)
        opened = t_anchor + pd.Timedelta(hours=i * 2)
        base_cs_rows.append(
            {
                "case_id": cid,
                "priority": "Medium",
                "complexity": "Low",
                "opened_at": opened.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "status": "Completed",
                auth_field: "Standard",  # Unauthorized for SOP v1 Expedited gate, yet compliant with mandatory controls!
                "channel": "Portal",
                "site": "BLR",
            }
        )
        cur = opened + pd.Timedelta(minutes=10)
        for s_idx, act in enumerate(alt_steps, start=1):
            base_ev_rows.append(
                {
                    "event_id": f"{cid}-{s_idx:02d}-S",
                    "case_id": cid,
                    "activity": act,
                    "lifecycle": "Start",
                    "timestamp": cur.strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "actor_id": sample_res,
                    "department": sample_dept,
                    "system": sample_sys,
                    "step_instance": s_idx,
                }
            )
            cur = cur + pd.Timedelta(minutes=10)
            base_ev_rows.append(
                {
                    "event_id": f"{cid}-{s_idx:02d}-C",
                    "case_id": cid,
                    "activity": act,
                    "lifecycle": "Complete",
                    "timestamp": cur.strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "actor_id": sample_res,
                    "department": sample_dept,
                    "system": sample_sys,
                    "step_instance": s_idx,
                }
            )
            cur = cur + pd.Timedelta(minutes=15)

    # Add 1 low-support variant (omits first optional non-mandatory step if distinct from alt_steps)
    mand_set = {m.activity for m in (prof.mandatory_controls or [])}
    non_mand_interior = [a for a in std_steps[1:-1] if a not in mand_set]
    if non_mand_interior:
        drop_step = non_mand_interior[0]
        short_steps = [a for a in std_steps if a != drop_step]
        cid_low = "UNSEEN_LOW_01"
        opened_l = t_anchor + pd.Timedelta(days=1)
        base_cs_rows.append(
            {
                "case_id": cid_low,
                "priority": "Low",
                "complexity": "Low",
                "opened_at": opened_l.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "status": "Completed",
                auth_field: "Standard",
                "channel": "Portal",
                "site": "BLR",
            }
        )
        cur = opened_l + pd.Timedelta(minutes=5)
        for s_idx, act in enumerate(short_steps, start=1):
            base_ev_rows.append(
                {
                    "event_id": f"{cid_low}-{s_idx:02d}-S",
                    "case_id": cid_low,
                    "activity": act,
                    "lifecycle": "Start",
                    "timestamp": cur.strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "actor_id": sample_res,
                    "department": sample_dept,
                    "system": sample_sys,
                    "step_instance": s_idx,
                }
            )
            cur = cur + pd.Timedelta(minutes=8)
            base_ev_rows.append(
                {
                    "event_id": f"{cid_low}-{s_idx:02d}-C",
                    "case_id": cid_low,
                    "activity": act,
                    "lifecycle": "Complete",
                    "timestamp": cur.strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "actor_id": sample_res,
                    "department": sample_dept,
                    "system": sample_sys,
                    "step_instance": s_idx,
                }
            )
            cur = cur + pd.Timedelta(minutes=10)

    ev_df = pd.DataFrame(base_ev_rows)
    cs_df = pd.DataFrame(base_cs_rows)
    wb = openpyxl.Workbook()
    w1 = wb.active
    w1.title = "Event_Log"
    w1.append(list(ev_df.columns))
    for r in ev_df.itertuples(index=False, name=None):
        w1.append(list(r))
    w2 = wb.create_sheet("Cases")
    w2.append(list(cs_df.columns))
    for r in cs_df.itertuples(index=False, name=None):
        w2.append(list(r))
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue(), created_ids


def test_public_workbooks_zero_false_promotions_on_mandatory_skips() -> None:
    """Confirm startup workbooks never misclassify skipped-mandatory shortcuts as desire paths."""
    app = create_app()
    with TestClient(app) as client:
        domains = client.get("/api/domains").json()["domains"]
        assert len(domains) == 4
        for d in domains:
            did = d["domain_id"]
            r = client.get("/api/sop/candidates", params={"domain": did})
            assert r.status_code == 200
            body = r.json()
            assert body["active_sop_version"] == "v1"
            assert body["candidates"] == []
            assert body["excluded_variant_counts"]["skipped_mandatory_control"] >= 1


def test_adopt_version_diff_and_exact_revert_across_all_four_domains() -> None:
    """Detect desire path, adopt to v2 (count shift), diff/versions, revert cleanly to v1 exact counts."""
    app = create_app()
    with TestClient(app) as client:
        domains = client.get("/api/domains").json()["domains"]
        for d in domains:
            did = d["domain_id"]
            wb_path = DATA_DIR / d["source_file"]
            batch_bytes, shortcut_cids = _make_holdout_and_desire_xlsx(wb_path, n_shortcut_cases=8)

            # 1. Submit unseen batch containing 8 compliant unauthorized fast-path cases
            up_r = client.post(
                "/api/unseen/run",
                data={"domain": did},
                files={
                    "file": (
                        f"{did}_desire.xlsx",
                        batch_bytes,
                        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    )
                },
            )
            assert up_r.status_code == 200, up_r.text
            up_body = up_r.json()
            row_map_v1 = {r["case_id"]: r for r in up_body["rows"]}
            for scid in shortcut_cids:
                assert row_map_v1[scid]["conformance"] == "DEVIATING"

            # 2. Detect candidates ranked by cases * minutes_saved
            cand_r = client.get("/api/sop/candidates", params={"domain": did})
            assert cand_r.status_code == 200
            cand_body = cand_r.json()
            assert cand_body["candidates"]
            assert cand_body["below_threshold_candidates"]  # 1-case fast path tagged below min support
            assert cand_body["below_threshold_candidates"][0]["insufficient_evidence"] is True

            top_cand = cand_body["candidates"][0]
            cid = top_cand["candidate_id"]
            assert top_cand["frequency"] == len(shortcut_cids)
            assert top_cand["cases_x_minutes_saved"] == pytest.approx(
                top_cand["frequency"] * top_cand["median_minutes_saved_per_case"], abs=1e-6
            )
            assert top_cand["projected_benefit"]["annual_cost_savings"] > 0.0
            assert "associated with" in top_cand["summary"]
            assert top_cand["evidence"]["event_ids"]

            # Snapshot original conformance counts before adopt
            ver_v1 = client.get("/api/sop/versions", params={"domain": did}).json()
            assert ver_v1["active_sop_version"] == "v1"

            # 3. Adopt candidate -> creates SOP v2, shifts DEVIATING -> AUTHORIZED_ALTERNATIVE
            adopt_r = client.post(
                "/api/sop/adopt",
                params={"domain": did},
                json={"candidate_id": cid, "reason": "Compliant fast track", "author": "ops_owner"},
            )
            assert adopt_r.status_code == 200, adopt_r.text
            adopt_body = adopt_r.json()
            assert adopt_body["action"] == "adopt"
            assert adopt_body["active_sop_version"] == "v2"
            assert adopt_body["previous_sop_version"] == "v1"
            assert cid in adopt_body["changelog_md"]

            before_counts = adopt_body["before_conformance_counts"]
            after_counts = adopt_body["after_conformance_counts"]
            assert after_counts["DEVIATING"] == before_counts["DEVIATING"] - len(shortcut_cids)
            assert (
                after_counts["AUTHORIZED_ALTERNATIVE"]
                == before_counts["AUTHORIZED_ALTERNATIVE"] + len(shortcut_cids)
            )
            assert after_counts["STANDARD"] == before_counts["STANDARD"]
            assert after_counts["INCOMPLETE"] == before_counts["INCOMPLETE"]

            # Re-evaluating unseen batch under SOP v2 confirms AUTHORIZED_ALTERNATIVE
            up_v2 = client.post(
                "/api/unseen/run",
                data={"domain": did},
                files={
                    "file": (
                        f"{did}_desire.xlsx",
                        batch_bytes,
                        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    )
                },
            ).json()
            for scid in shortcut_cids:
                assert next(r for r in up_v2["rows"] if r["case_id"] == scid)["conformance"] == "AUTHORIZED_ALTERNATIVE"

            # Inspect /api/sop/versions and /api/sop/diff?from_version=v1&to_version=v2
            vers = client.get("/api/sop/versions", params={"domain": did}).json()
            assert vers["active_sop_version"] == "v2"
            assert len(vers["versions"]) == 2
            diff = client.get(
                "/api/sop/diff",
                params={"domain": did, "from_version": "v1", "to_version": "v2"},
            ).json()
            assert len(diff["added_routes"]) == 1
            assert diff["conformance_count_deltas"]["AUTHORIZED_ALTERNATIVE"] == len(shortcut_cids)
            assert diff["conformance_count_deltas"]["DEVIATING"] == -len(shortcut_cids)

            # 4. Revert -> exact restoration of original conformance class counts
            rev_r = client.post("/api/sop/revert", params={"domain": did}, json={"author": "ops_owner"})
            assert rev_r.status_code == 200, rev_r.text
            rev_body = rev_r.json()
            assert rev_body["active_sop_version"] == "v1"
            assert rev_body["after_conformance_counts"] == before_counts
            assert rev_body["loaded_after_conformance_counts"] == adopt_body["loaded_before_conformance_counts"]
            assert rev_body["unseen_after_conformance_counts"] == adopt_body["unseen_before_conformance_counts"]


def test_reject_guardrail_keeps_flagged_and_rejects_bad_candidate() -> None:
    """Verify POST /api/sop/reject records guardrail and keeps path DEVIATING."""
    app = create_app()
    with TestClient(app) as client:
        d0 = client.get("/api/domains").json()["domains"][0]
        did = d0["domain_id"]
        wb_path = DATA_DIR / d0["source_file"]
        batch_bytes, shortcut_cids = _make_holdout_and_desire_xlsx(wb_path, n_shortcut_cases=8)

        client.post(
            "/api/unseen/run",
            data={"domain": did},
            files={
                "file": (
                    f"{did}_desire.xlsx",
                    batch_bytes,
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )
            },
        )
        cands = client.get("/api/sop/candidates", params={"domain": did}).json()["candidates"]
        cid = cands[0]["candidate_id"]

        rej_r = client.post(
            "/api/sop/reject",
            params={"domain": did},
            json={"candidate_id": cid, "reason": "Requires compliance lead sign-off.", "author": "auditor"},
        )
        assert rej_r.status_code == 200
        rej_body = rej_r.json()
        assert rej_body["active_sop_version"] == "v1"
        assert rej_body["after_conformance_counts"] == rej_body["before_conformance_counts"]

        cands_after = client.get("/api/sop/candidates", params={"domain": did}).json()
        assert all(c["candidate_id"] != cid for c in cands_after["candidates"])
        assert any(c["candidate_id"] == cid and c["rejected"] for c in cands_after["rejected_candidates"])

        up_after = client.post(
            "/api/unseen/run",
            data={"domain": did},
            files={
                "file": (
                    f"{did}_desire.xlsx",
                    batch_bytes,
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )
            },
        ).json()
        for scid in shortcut_cids:
            assert next(r for r in up_after["rows"] if r["case_id"] == scid)["conformance"] == "DEVIATING"

        bad_adopt = client.post(
            "/api/sop/adopt",
            params={"domain": did},
            json={"candidate_id": "dp_does_not_exist"},
        )
        assert bad_adopt.status_code == 400

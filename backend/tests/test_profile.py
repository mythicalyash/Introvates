"""Tests for backend/profile.py against real PS-03 workbooks and edge cases."""

from __future__ import annotations

import json
from pathlib import Path

import openpyxl
import pandas as pd

from profile import DomainProfile, infer_missing_profile_fields, load_domain_profile

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
WORKBOOKS = sorted(p for p in DATA_DIR.glob("*.xlsx") if p.is_file())


def test_all_four_real_workbooks_discovered() -> None:
    """Verify all four PS-03 workbooks are present for non-mocked testing."""
    assert len(WORKBOOKS) == 4


def test_raw_profile_loads_workbook_rules_without_silent_inference() -> None:
    """Every workbook loads exact SOP/Policy rules while keeping missing fields null."""
    for wb_path in WORKBOOKS:
        prof = load_domain_profile(wb_path)
        assert prof.domain_id == wb_path.stem
        assert prof.source_of_each_field["domain_id"] == "workbook:Readme!A1"

        df_sop = pd.read_excel(wb_path, sheet_name="SOP", engine="openpyxl")
        expected_std = (
            df_sop[df_sop["route"] == "Standard"]
            .sort_values("sequence")["activity"]
            .tolist()
        )
        expected_alt = (
            df_sop[df_sop["route"] == "Approved alternative"]
            .sort_values("sequence")["activity"]
            .tolist()
        )
        expected_mand = sorted(
            df_sop[df_sop["control"] == "Mandatory"]["activity"].unique().tolist()
        )

        assert prof.standard_paths is not None
        assert len(prof.standard_paths) == 1
        assert [s.activity for s in prof.standard_paths[0].steps] == expected_std
        assert prof.source_of_each_field["standard_paths"].startswith("workbook:SOP!")

        assert prof.authorized_alternatives is not None
        assert len(prof.authorized_alternatives) == 1
        assert [s.activity for s in prof.authorized_alternatives[0].steps] == expected_alt
        assert prof.authorized_alternatives[0].authorization_rule is not None
        assert prof.authorized_alternatives[0].authorization_rule.condition_field == "route_authorization"
        assert prof.authorized_alternatives[0].authorization_rule.condition_value == "Approved"
        assert prof.source_of_each_field["authorized_alternatives"].startswith("workbook:SOP!")

        assert prof.mandatory_controls is not None
        assert sorted(m.activity for m in prof.mandatory_controls) == expected_mand
        assert prof.source_of_each_field["mandatory_controls"].startswith("workbook:SOP!")

        assert prof.lifecycle_definition is not None
        assert prof.lifecycle_definition.start_marker == "Start"
        assert prof.lifecycle_definition.complete_marker == "Complete"
        assert prof.lifecycle_definition.pairing_keys == ["case_id", "step_instance"]
        assert prof.lifecycle_definition.sort_key == "timestamp"
        assert prof.source_of_each_field["lifecycle_definition"].startswith("workbook:Policies!")

        assert prof.wait_definition is not None
        assert prof.wait_definition.first_step_anchor == "opened_at"
        assert prof.wait_definition.unit == "minutes"
        assert prof.source_of_each_field["wait_definition"].startswith("workbook:Policies!")

        for missing_field in (
            "approval_activities",
            "terminal_activities",
            "processing_definition",
            "targets",
            "cost_rates",
        ):
            assert getattr(prof, missing_field) is None
            assert prof.source_of_each_field[missing_field] == "missing"


def test_json_serialization_and_determinism() -> None:
    """Serialized profiles must be deterministic byte-for-byte and round-trip cleanly."""
    for wb_path in WORKBOOKS:
        p1 = load_domain_profile(wb_path)
        p2 = load_domain_profile(wb_path)
        j1 = p1.to_json()
        j2 = p2.to_json()
        assert j1 == j2
        reconstructed = DomainProfile.from_dict(json.loads(j1))
        assert reconstructed.to_json() == j1


def test_opt_in_inference_tags_only_missing_fields_inferred() -> None:
    """Opt-in inference never overwrites workbook fields and tags new ones inferred."""
    for wb_path in WORKBOOKS:
        raw = load_domain_profile(wb_path)
        inferred = infer_missing_profile_fields(raw, wb_path)

        # Raw profile remains untouched
        assert raw.terminal_activities is None
        assert raw.source_of_each_field["terminal_activities"] == "missing"

        # Workbook-sourced fields keep exact workbook provenance
        for wb_field in (
            "domain_id",
            "standard_paths",
            "authorized_alternatives",
            "mandatory_controls",
            "lifecycle_definition",
            "wait_definition",
        ):
            assert inferred.source_of_each_field[wb_field] == raw.source_of_each_field[wb_field]

        # Expected terminal activity from real completed cases
        df_ca = pd.read_excel(wb_path, sheet_name="Cases", engine="openpyxl")
        df_ev = pd.read_excel(wb_path, sheet_name="Event_Log", engine="openpyxl")
        completed_ids = set(df_ca.loc[df_ca["status"] == "Completed", "case_id"])
        df_sub = df_ev[(df_ev["case_id"].isin(completed_ids)) & (df_ev["lifecycle"] == "Start")].copy()
        df_sub["_ts"] = pd.to_datetime(df_sub["timestamp"])
        last_acts = sorted(
            df_sub.sort_values(["case_id", "_ts", "step_instance"])
            .groupby("case_id")["activity"]
            .last()
            .unique()
            .tolist()
        )
        assert inferred.terminal_activities == last_acts
        assert inferred.source_of_each_field["terminal_activities"] == "inferred"

        assert inferred.processing_definition is not None
        assert inferred.source_of_each_field["processing_definition"] == "inferred"

        # Fields with no unambiguous definition remain missing
        assert inferred.approval_activities is None
        assert inferred.source_of_each_field["approval_activities"] == "missing"
        assert inferred.targets is None
        assert inferred.source_of_each_field["targets"] == "missing"
        assert inferred.cost_rates is None
        assert inferred.source_of_each_field["cost_rates"] == "missing"

        assert inferred.inference_metadata is not None
        assert inferred.inference_metadata.n_complete_cases == len(completed_ids)


def test_opt_in_fallback_standard_path_when_sop_sheet_absent(tmp_path: Path) -> None:
    """When SOP is absent, raw load marks standard_paths missing and opt-in infers top variant."""
    wb_file = tmp_path / "no_sop_synthetic.xlsx"
    wb = openpyxl.Workbook()
    ws_readme = wb.active
    ws_readme.title = "Readme"
    ws_readme.append(["TEST_DOMAIN | Synthetic_No_SOP", "SYNTHETIC"])
    ws_readme.append(["Time convention", "ISO local timestamps (UTC); durations in minutes."])

    ws_cases = wb.create_sheet("Cases")
    ws_cases.append(["case_id", "status"])
    ws_cases.append(["X1", "Completed"])
    ws_cases.append(["X2", "Completed"])
    ws_cases.append(["X3", "Completed"])
    ws_cases.append(["X4", "In progress"])

    ws_ev = wb.create_sheet("Event_Log")
    ws_ev.append(["event_id", "case_id", "activity", "lifecycle", "timestamp", "step_instance"])
    rows = [
        ("X1-1-S", "X1", "Alpha", "Start", "2026-01-01 09:00:00", 1),
        ("X1-2-S", "X1", "Beta", "Start", "2026-01-01 09:10:00", 2),
        ("X2-1-S", "X2", "Alpha", "Start", "2026-01-01 10:00:00", 1),
        ("X2-2-S", "X2", "Beta", "Start", "2026-01-01 10:10:00", 2),
        ("X3-1-S", "X3", "Alpha", "Start", "2026-01-01 11:00:00", 1),
        ("X3-2-S", "X3", "Gamma", "Start", "2026-01-01 11:10:00", 2),
        ("X4-1-S", "X4", "Alpha", "Start", "2026-01-01 12:00:00", 1),
    ]
    for r in rows:
        ws_ev.append(list(r))
    wb.save(wb_file)
    wb.close()

    raw = load_domain_profile(wb_file)
    assert raw.domain_id == "Synthetic_No_SOP"
    assert raw.standard_paths is None
    assert raw.source_of_each_field["standard_paths"] == "missing"

    inferred = infer_missing_profile_fields(raw, wb_file)
    assert inferred.source_of_each_field["standard_paths"] == "inferred"
    assert inferred.standard_paths is not None
    assert [s.activity for s in inferred.standard_paths[0].steps] == ["Alpha", "Beta"]
    assert inferred.terminal_activities == ["Beta", "Gamma"]
    assert inferred.source_of_each_field["terminal_activities"] == "inferred"
    assert inferred.inference_metadata is not None
    assert inferred.inference_metadata.n_complete_cases == 3

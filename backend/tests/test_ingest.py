"""Tests for backend/ingest.py across real PS-03 workbooks and edge cases."""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
import random

import openpyxl
import pandas as pd
import pytest

from ingest import CANONICAL_COLUMNS, SchemaDetectionError, ingest_file

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
WORKBOOKS = sorted(p for p in DATA_DIR.glob("*.xlsx") if p.is_file())


def test_ingest_all_four_real_workbooks_matches_readme_counts() -> None:
    """All four workbooks ingest cleanly with UTC timestamps and README-matching counts."""
    assert len(WORKBOOKS) == 4
    for wb_path in WORKBOOKS:
        res = ingest_file(wb_path)
        assert tuple(res.events.columns) == CANONICAL_COLUMNS
        assert str(res.events["timestamp"].dtype) == "datetime64[us, UTC]" or "UTC" in str(res.events["timestamp"].dtype)

        # Read Readme table counts directly from workbook as ground truth
        wb = openpyxl.load_workbook(wb_path, read_only=True, data_only=True)
        readme_counts: dict[str, int] = {}
        try:
            for row in wb["Readme"].iter_rows(values_only=True):
                if row and row[0] in {"Cases", "Event_Log"}:
                    readme_counts[str(row[0])] = int(row[1])
        finally:
            wb.close()

        q = res.quality
        assert q.counts["cases"] == readme_counts["Cases"]
        assert q.counts["events"] == readme_counts["Event_Log"]
        assert q.counts["exact_duplicates_dropped"] == 0
        assert q.counts["quarantined"] == 0
        assert q.counts["null_resource_events"] == 0
        assert q.timezone_used == "Asia/Kolkata"

        # Every detected field has high confidence
        for fld in ("case_id", "activity", "timestamp", "resource", "lifecycle", "event_id"):
            assert q.column_mapping[fld] is not None
            assert q.detection_confidence[fld] >= 0.90

        # Extra columns preserved in attributes
        sample_attrs = res.events["attributes"].iloc[0]
        assert isinstance(sample_attrs, dict)
        assert len(sample_attrs) == 3

        # Quality summary is cleanly JSON-serializable
        json.loads(q.to_json())


def test_renamed_columns_and_shuffled_rows_yield_identical_canonical_output(tmp_path: Path) -> None:
    """Copying a real workbook with renamed columns and shuffled rows yields identical output."""
    src_wb_path = WORKBOOKS[0]
    baseline = ingest_file(src_wb_path)

    wb = openpyxl.load_workbook(src_wb_path)
    rng = random.Random(42)

    for sheet_name in ("Cases", "Employees", "Event_Log"):
        ws = wb[sheet_name]
        rows = list(ws.iter_rows(values_only=True))
        headers = list(rows[0])
        body = list(rows[1:])
        if sheet_name == "Event_Log":
            rng.shuffle(body)
        renamed_headers = [f"{sheet_name[:2].lower()}_f{idx}" for idx, _ in enumerate(headers)]
        ws.delete_rows(1, ws.max_row)
        ws.append(renamed_headers)
        for r in body:
            ws.append(list(r))

    obfuscated_path = tmp_path / "renamed_shuffled.xlsx"
    wb.save(obfuscated_path)
    wb.close()

    reingested = ingest_file(obfuscated_path)
    assert reingested.quality.counts == baseline.quality.counts

    core_cols = ["event_id", "case_id", "activity", "timestamp", "resource", "lifecycle"]
    pd.testing.assert_frame_equal(
        reingested.events[core_cols].reset_index(drop=True),
        baseline.events[core_cols].reset_index(drop=True),
    )


def test_event_log_only_xlsx_and_csv_without_event_id(tmp_path: Path) -> None:
    """Supports single-sheet Event_Log-only .xlsx and .csv files with synthesized event_id."""
    src_wb_path = WORKBOOKS[1]
    baseline = ingest_file(src_wb_path)

    df_ev = pd.read_excel(src_wb_path, sheet_name="Event_Log", engine="openpyxl")
    # Single-sheet Event_Log-only xlsx (keeping actor_id and passing profile for IST)
    ev_only_xlsx = tmp_path / "event_log_only.xlsx"
    with pd.ExcelWriter(ev_only_xlsx, engine="openpyxl") as writer:
        df_ev.to_excel(writer, sheet_name="OnlyLog", index=False)

    res_xlsx = ingest_file(ev_only_xlsx, profile=baseline.profile)
    assert res_xlsx.quality.counts["events"] == len(df_ev)
    assert res_xlsx.quality.sheet_selected == "OnlyLog"
    assert res_xlsx.quality.cases_sheet_selected is None
    assert res_xlsx.cases is None

    core_cols = ["event_id", "case_id", "activity", "timestamp", "resource", "lifecycle"]
    pd.testing.assert_frame_equal(
        res_xlsx.events[core_cols].reset_index(drop=True),
        baseline.events[core_cols].reset_index(drop=True),
    )

    # CSV without event_id column -> deterministic hash synthesis
    df_csv = df_ev.drop(columns=["event_id"]).sample(frac=1.0, random_state=7)
    csv_path = tmp_path / "events.csv"
    df_csv.to_csv(csv_path, index=False)

    res_csv = ingest_file(csv_path, profile=baseline.profile)
    assert res_csv.quality.counts["events"] == len(df_ev)
    assert res_csv.quality.column_mapping["event_id"] is None
    assert res_csv.events["event_id"].str.startswith("evt_").all()
    assert res_csv.events["event_id"].nunique() == len(df_ev)


def test_mixed_dates_excel_serial_duplicates_ties_and_quarantine(tmp_path: Path) -> None:
    """Verifies Excel serials, mixed date formats, exact dup drop, ties, and quarantine."""
    wb_path = tmp_path / "edge_cases.xlsx"
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Log"
    ws.append(["case_k", "act_k", "ts_k", "phase_k", "who_k", "note_k"])

    # 1. Native datetime
    ws.append(["K01", "StepA", dt.datetime(2026, 5, 1, 10, 0), "Start", "U01", "native"])
    # 2. Excel serial number (2026-05-01 10:00:00 -> 46143.4166666667) tying inside K01
    ws.append(["K01", "StepA", 46143.4166666667, "Complete", "U01", "serial"])
    # 3. Exact duplicate of row 2 (must be dropped and counted)
    ws.append(["K01", "StepA", 46143.4166666667, "Complete", "U01", "serial"])
    # 4. ISO Z string
    ws.append(["K02", "StepB", "2026-05-01T12:00:00Z", "Start", "U02", "iso_z"])
    # 5. Slash date string
    ws.append(["K02", "StepB", "01/05/2026 12:30", "Complete", "U02", "slash"])
    # 6. Quarantined: missing case_id
    ws.append([None, "StepA", "2026-05-01 13:00:00", "Start", "U01", "bad_case"])
    # 7. Quarantined: invalid timestamp
    ws.append(["K03", "StepA", "not_a_timestamp", "Start", "U01", "bad_ts"])
    # 8. Quarantined: missing activity
    ws.append(["K04", None, "2026-05-01 14:00:00", "Start", "U01", "bad_act"])

    wb.save(wb_path)
    wb.close()

    res = ingest_file(wb_path, source_timezone="UTC")
    q = res.quality
    assert q.counts["raw_event_rows"] == 8
    assert q.counts["quarantined"] == 3
    assert q.counts["exact_duplicates_dropped"] == 1
    assert q.counts["events"] == 4
    assert q.counts["timestamp_tie_groups_in_case"] == 1
    assert q.counts["timestamp_tie_rows_in_case"] == 2
    assert q.dropped_duplicate_row_refs == ["Log!row_4"]

    quarantine_refs = [(item.row_ref, item.reasons) for item in q.quarantined_rows]
    assert quarantine_refs == [
        ("Log!row_7", ["missing_case_id"]),
        ("Log!row_8", ["missing_or_invalid_timestamp"]),
        ("Log!row_9", ["missing_activity"]),
    ]

    # Verify tie-break put Start before Complete on identical timestamps in K01
    k01 = res.events[res.events["case_id"] == "K01"]
    assert k01["lifecycle"].tolist() == ["Start", "Complete"]


def test_low_confidence_raises_structured_error_and_mapping_recovers(tmp_path: Path) -> None:
    """Ambiguous columns raise SchemaDetectionError with candidates; explicit mapping succeeds."""
    csv_path = tmp_path / "ambiguous.csv"
    df = pd.DataFrame(
        {
            "c1": ["X1", "X1", "X2", "X2"],
            "c2": ["A1", "A2", "A1", "A2"],
            "c3": ["B1", "B2", "B1", "B2"],
            "t1": ["2026-01-01 09:00:00", "2026-01-01 10:00:00", "2026-01-02 09:00:00", "2026-01-02 10:00:00"],
        }
    )
    df.to_csv(csv_path, index=False)

    with pytest.raises(SchemaDetectionError) as exc_info:
        ingest_file(csv_path)

    payload = exc_info.value.to_dict()
    assert payload["error"] == "schema_detection_low_confidence"
    assert len(payload["ambiguous_fields"]) >= 1
    assert isinstance(payload["candidates_by_field"], dict)

    confirmed = ingest_file(
        csv_path,
        column_mapping={"case_id": "c1", "activity": "c2", "resource": "c3", "timestamp": "t1"},
    )
    assert confirmed.quality.counts["events"] == 4
    assert confirmed.quality.column_mapping["activity"] == "c2"

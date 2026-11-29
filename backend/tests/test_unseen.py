"""Metamorphic ground-truth test suite and POST /api/unseen/run jury verification."""

from __future__ import annotations

import csv
import io
import json
from pathlib import Path
import time

from fastapi.testclient import TestClient
import openpyxl
from openpyxl.utils.datetime import CALENDAR_WINDOWS_1900, to_excel
import pandas as pd
import pytest

from app.main import create_app
from engine.conformance import ConformanceAssumptions, apply_baseline, fit_baseline
from engine.reconstruct import CaseTrace, reconstruct_log
from ingest import ingest_file
from profile import DomainProfile, infer_missing_profile_fields

DATA_DIR = Path(__file__).resolve().parents[2] / "data"


def _workbooks() -> list[Path]:
    return sorted(p for p in DATA_DIR.glob("*.xlsx") if p.is_file())


def _write_xlsx_tables(
    path: Path,
    ev_df: pd.DataFrame,
    cases_df: pd.DataFrame | None = None,
    *,
    event_sheet: str = "Event_Log",
) -> None:
    """Serialize clean Event_Log (and optional Cases) sheet to .xlsx without metadata sheets."""
    wb = openpyxl.Workbook()
    ws_ev = wb.active
    ws_ev.title = event_sheet
    ws_ev.append([str(c) for c in ev_df.columns])
    for row in ev_df.itertuples(index=False, name=None):
        clean_row = []
        for val in row:
            if isinstance(val, pd.Timestamp):
                utc_v = val.tz_convert("UTC") if val.tzinfo else val.tz_localize("UTC")
                clean_row.append(utc_v.strftime("%Y-%m-%dT%H:%M:%SZ"))
            elif pd.isna(val):
                clean_row.append(None)
            else:
                clean_row.append(val)
        ws_ev.append(clean_row)

    if cases_df is not None:
        ws_cs = wb.create_sheet(title="Cases")
        ws_cs.append([str(c) for c in cases_df.columns])
        for row in cases_df.itertuples(index=False, name=None):
            clean_c = []
            for val in row:
                if isinstance(val, pd.Timestamp):
                    utc_v = val.tz_convert("UTC") if val.tzinfo else val.tz_localize("UTC")
                    clean_c.append(utc_v.strftime("%Y-%m-%dT%H:%M:%SZ"))
                elif pd.isna(val):
                    clean_c.append(None)
                else:
                    clean_c.append(val)
            ws_cs.append(clean_c)

    wb.save(path)


def _select_approval_and_loop_candidates(
    profile: DomainProfile, traces: list[CaseTrace]
) -> tuple[str, str, str]:
    """Select (mandatory_interior_act, approval_act, rework_loop_act) dynamically from workbook."""
    std_steps = [s.activity for s in profile.standard_paths[0].steps]  # type: ignore[index]
    mand_set = {m.activity for m in (profile.mandatory_controls or [])}
    term_set = set(profile.terminal_activities or [])

    interior_mands = [a for a in std_steps[1:-1] if a in mand_set]
    mand_act = interior_mands[0]

    app_cands = [
        a for a in std_steps[1:-1] if ("approval" in a.casefold() or "review" in a.casefold())
    ]
    if not app_cands:
        repeat_hist = sorted({act for tr in traces for act in tr.repeat_counts.keys()})
        app_cands = [a for a in repeat_hist if a not in term_set and a != mand_act]
    approval_act = app_cands[0] if app_cands else std_steps[2]

    loop_cands = [
        a
        for a in std_steps[1:-1]
        if a != approval_act and a != mand_act and a not in term_set
    ]
    loop_act = loop_cands[0] if loop_cands else [a for a in std_steps[1:-1] if a != approval_act][0]
    return mand_act, approval_act, loop_act


def _raw_case_rows(wb_path: Path, case_id: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Read raw Event_Log and Cases slices for a single case_id directly from Excel."""
    raw_ev = pd.read_excel(wb_path, sheet_name="Event_Log")
    raw_cs = pd.read_excel(wb_path, sheet_name="Cases")
    ev_slice = raw_ev[raw_ev["case_id"].astype(str).str.strip() == case_id].copy().reset_index(drop=True)
    cs_slice = raw_cs[raw_cs["case_id"].astype(str).str.strip() == case_id].copy().reset_index(drop=True)
    return ev_slice, cs_slice


def _run_pipeline(
    file_path: Path,
    profile: DomainProfile,
    baseline,
    *,
    assumptions: ConformanceAssumptions | None = None,
    column_mapping: dict[str, str] | None = None,
    source_timezone: str | None = None,
):
    ing = ingest_file(
        file_path,
        profile=profile,
        column_mapping=column_mapping,
        source_timezone=source_timezone,
    )
    traces = reconstruct_log(ing.events, profile, cases=ing.cases)
    confs = apply_baseline(traces, baseline, profile, cases=ing.cases, assumptions=assumptions)
    return ing, traces, confs


def _expected_step_wait_and_longest(
    steps_df: pd.DataFrame,
    opened_at_utc: pd.Timestamp | None,
) -> tuple[float, tuple[str | None, str, float]]:
    """Compute ground-truth elapsed minutes and longest wait directly from step pairs."""
    grouped = steps_df.sort_values(["ts_utc", "lc_rank", "step_instance", "event_id"])
    steps: list[tuple[str, pd.Timestamp, pd.Timestamp]] = []
    for _, grp in grouped.groupby("step_instance", sort=False):
        s_rows = grp[grp["lifecycle"].str.lower() == "start"]
        c_rows = grp[grp["lifecycle"].str.lower() == "complete"]
        act = str(s_rows["activity"].iloc[0] if len(s_rows) else c_rows["activity"].iloc[0])
        s_ts = s_rows["ts_utc"].iloc[0]
        c_ts = c_rows["ts_utc"].iloc[0]
        steps.append((act, s_ts, c_ts))

    end_ts = grouped["ts_utc"].max()
    start_ts = opened_at_utc if opened_at_utc is not None else grouped["ts_utc"].min()
    elapsed = (end_ts - start_ts).total_seconds() / 60.0

    waits: list[tuple[str | None, str, float]] = []
    if opened_at_utc is not None:
        waits.append((None, steps[0][0], (steps[0][1] - opened_at_utc).total_seconds() / 60.0))
    for idx in range(1, len(steps)):
        waits.append((steps[idx - 1][0], steps[idx][0], (steps[idx][1] - steps[idx - 1][2]).total_seconds() / 60.0))
    best = min(enumerate(waits), key=lambda x: (-x[1][2], x[0], x[1][0] or "", x[1][1]))[1]
    return elapsed, best


def test_part_a_all_10_metamorphic_mutations_across_four_domains(tmp_path: Path) -> None:
    """Mutate real cases from every domain across all 10 scenarios and verify exact ground truth."""
    workbooks = _workbooks()
    assert len(workbooks) == 4

    for d_idx, wb in enumerate(workbooks):
        d_dir = tmp_path / f"dom_{d_idx}"
        d_dir.mkdir()

        ing = ingest_file(wb)
        assert ing.profile is not None
        prof = infer_missing_profile_fields(ing.profile, wb)
        traces = reconstruct_log(ing.events, prof, cases=ing.cases)
        baseline = fit_baseline(traces, prof)

        mand_act, approval_act, loop_act = _select_approval_and_loop_candidates(prof, traces)
        cfg_default = ConformanceAssumptions(
            approval_activities=[],
            allow_missing_approval_activities=True,
        )
        cfg_with_app = ConformanceAssumptions(
            approval_activities=[approval_act],
            allow_missing_approval_activities=True,
        )

        # Pick a clean complete STANDARD trace dynamically.
        base_confs = apply_baseline(traces, baseline, prof, cases=ing.cases, assumptions=cfg_default)
        std_cid = next(c.case_id for c in base_confs if c.conformance == "STANDARD")
        base_tr = next(t for t in traces if t.case_id == std_cid)
        base_ev, base_cs = _raw_case_rows(wb, std_cid)
        tz_name = prof.time_convention.timezone or "UTC"

        def _localize_to_utc(series: pd.Series) -> pd.Series:
            s_ts = pd.to_datetime(series)
            if s_ts.dt.tz is None:
                return s_ts.dt.tz_localize(tz_name).dt.tz_convert("UTC")
            return s_ts.dt.tz_convert("UTC")

        base_cs = base_cs.copy()
        base_cs["opened_at"] = _localize_to_utc(base_cs["opened_at"])
        opened_utc = base_cs["opened_at"].iloc[0]

        # Normalize raw Event_Log timestamps to UTC helper for deterministic shifting
        def _prep_utc(df_in: pd.DataFrame) -> pd.DataFrame:
            out = df_in.copy()
            s_ts = _localize_to_utc(out["timestamp"])
            out["ts_utc"] = s_ts
            out["timestamp"] = s_ts
            out["lc_rank"] = out["lifecycle"].astype(str).str.lower().map({"start": 0, "complete": 1}).fillna(2)
            return out.sort_values(["ts_utc", "lc_rank", "step_instance", "event_id"]).reset_index(drop=True)

        # --- Mutation 1: Delete mandatory control ---
        ev_m1 = _prep_utc(base_ev)
        ev_m1_mut = ev_m1[ev_m1["activity"] != mand_act].copy()
        exp_el_1, exp_lw_1 = _expected_step_wait_and_longest(ev_m1_mut, opened_utc)
        p_m1 = d_dir / "m1_del_mand.xlsx"
        _write_xlsx_tables(p_m1, ev_m1_mut.drop(columns=["ts_utc", "lc_rank"]), base_cs)
        _, tr1, cf1 = _run_pipeline(p_m1, prof, baseline, assumptions=cfg_default)
        assert tr1[0].ordered_path == [a for a in base_tr.ordered_path if a != mand_act]
        assert tr1[0].elapsed_minutes == pytest.approx(exp_el_1, abs=1e-6)
        assert tr1[0].longest_wait is not None
        assert (tr1[0].longest_wait.from_activity, tr1[0].longest_wait.to_activity) == (exp_lw_1[0], exp_lw_1[1])
        assert tr1[0].longest_wait.minutes == pytest.approx(exp_lw_1[2], abs=1e-6)
        assert cf1[0].conformance == "DEVIATING"
        assert cf1[0].impact == "harmful"
        assert any(f.finding_type == "SKIPPED_MANDATORY_CONTROL" for f in cf1[0].findings)

        # Helper for duplicating a step execution at index pos_idx
        def _insert_step_repeat(df_u: pd.DataFrame, target_act: str, wait_gap_min: float) -> tuple[pd.DataFrame, int, float]:
            step_nums = []
            for s_val, g in df_u.groupby("step_instance", sort=False):
                if str(g["activity"].iloc[0]) == target_act:
                    step_nums.append(int(s_val))
            first_step = step_nums[0]
            grp_step = df_u[df_u["step_instance"] == first_step]
            s_row = grp_step[grp_step["lifecycle"].str.lower() == "start"].iloc[0].to_dict()
            c_row = grp_step[grp_step["lifecycle"].str.lower() == "complete"].iloc[0].to_dict()
            proc_min = (c_row["ts_utc"] - s_row["ts_utc"]).total_seconds() / 60.0
            shift_delta = wait_gap_min + proc_min

            new_s_ts = c_row["ts_utc"] + pd.Timedelta(minutes=wait_gap_min)
            new_c_ts = new_s_ts + pd.Timedelta(minutes=proc_min)
            new_step_num = int(df_u["step_instance"].max()) + 1

            # Adjust step_instance order for later steps or use intermediate step timestamp directly
            s_dup = dict(s_row)
            s_dup["event_id"] = f"{s_row['event_id']}_DUP_S"
            s_dup["step_instance"] = new_step_num
            s_dup["timestamp"] = new_s_ts
            s_dup["ts_utc"] = new_s_ts

            c_dup = dict(c_row)
            c_dup["event_id"] = f"{c_row['event_id']}_DUP_C"
            c_dup["step_instance"] = new_step_num
            c_dup["timestamp"] = new_c_ts
            c_dup["ts_utc"] = new_c_ts

            # Shift all rows belonging to steps chronologically after c_row
            df_shifted = df_u.copy()
            later_mask = df_shifted["ts_utc"] > c_row["ts_utc"]
            df_shifted.loc[later_mask, "ts_utc"] = df_shifted.loc[later_mask, "ts_utc"] + pd.Timedelta(minutes=shift_delta)
            df_shifted["timestamp"] = df_shifted["ts_utc"]
            df_combined = pd.concat([df_shifted, pd.DataFrame([s_dup, c_dup])], ignore_index=True)
            pos_in_orig = list(base_tr.ordered_path).index(target_act)
            return df_combined.sort_values(["ts_utc", "lc_rank", "step_instance", "event_id"]).reset_index(drop=True), pos_in_orig, shift_delta

        # --- Mutation 2: Duplicate an approval ---
        ev_m2, pos2, delta2 = _insert_step_repeat(_prep_utc(base_ev), approval_act, wait_gap_min=5.0)
        exp_el_2, exp_lw_2 = _expected_step_wait_and_longest(ev_m2, opened_utc)
        p_m2 = d_dir / "m2_dup_approval.xlsx"
        _write_xlsx_tables(p_m2, ev_m2.drop(columns=["ts_utc", "lc_rank"]), base_cs)
        _, tr2, cf2 = _run_pipeline(p_m2, prof, baseline, assumptions=cfg_with_app)
        expected_path_2 = base_tr.ordered_path[: pos2 + 1] + [approval_act] + base_tr.ordered_path[pos2 + 1 :]
        assert tr2[0].ordered_path == expected_path_2
        assert tr2[0].elapsed_minutes == pytest.approx(base_tr.elapsed_minutes + delta2, abs=1e-6)
        assert tr2[0].elapsed_minutes == pytest.approx(exp_el_2, abs=1e-6)
        assert tr2[0].longest_wait is not None
        assert tr2[0].longest_wait.minutes == pytest.approx(exp_lw_2[2], abs=1e-6)
        assert cf2[0].conformance == "DEVIATING"
        assert any(f.finding_type == "REPEATED_APPROVAL" for f in cf2[0].findings)

        # --- Mutation 3: Insert a rework loop ---
        ev_m3, pos3, delta3 = _insert_step_repeat(_prep_utc(base_ev), loop_act, wait_gap_min=7.0)
        exp_el_3, exp_lw_3 = _expected_step_wait_and_longest(ev_m3, opened_utc)
        p_m3 = d_dir / "m3_rework_loop.xlsx"
        _write_xlsx_tables(p_m3, ev_m3.drop(columns=["ts_utc", "lc_rank"]), base_cs)
        _, tr3, cf3 = _run_pipeline(p_m3, prof, baseline, assumptions=cfg_with_app)
        expected_path_3 = base_tr.ordered_path[: pos3 + 1] + [loop_act] + base_tr.ordered_path[pos3 + 1 :]
        assert tr3[0].ordered_path == expected_path_3
        assert tr3[0].elapsed_minutes == pytest.approx(base_tr.elapsed_minutes + delta3, abs=1e-6)
        assert tr3[0].elapsed_minutes == pytest.approx(exp_el_3, abs=1e-6)
        assert tr3[0].longest_wait is not None
        assert tr3[0].longest_wait.minutes == pytest.approx(exp_lw_3[2], abs=1e-6)
        assert cf3[0].conformance == "DEVIATING"
        assert any(f.finding_type == "REWORK_LOOP" for f in cf3[0].findings)

        # --- Mutation 4: Add N-hour gap before a step (N = 24h = 1440m) ---
        ev_m4 = _prep_utc(base_ev)
        step_k_idx = 3
        target_step_act = base_tr.ordered_path[step_k_idx]
        prev_step_act = base_tr.ordered_path[step_k_idx - 1]
        k_start_ts = ev_m4[(ev_m4["activity"] == target_step_act) & (ev_m4["lifecycle"].str.lower() == "start")]["ts_utc"].iloc[0]
        gap_min = 24.0 * 60.0
        shift_mask = ev_m4["ts_utc"] >= k_start_ts
        ev_m4.loc[shift_mask, "ts_utc"] = ev_m4.loc[shift_mask, "ts_utc"] + pd.Timedelta(minutes=gap_min)
        ev_m4["timestamp"] = ev_m4["ts_utc"]
        orig_wait_k = next(w.minutes for w in base_tr.waits if w.from_activity == prev_step_act and w.to_activity == target_step_act)
        p_m4 = d_dir / "m4_nhour_gap.xlsx"
        _write_xlsx_tables(p_m4, ev_m4.drop(columns=["ts_utc", "lc_rank"]), base_cs)
        _, tr4, cf4 = _run_pipeline(p_m4, prof, baseline, assumptions=cfg_default)
        assert tr4[0].ordered_path == base_tr.ordered_path
        assert tr4[0].elapsed_minutes == pytest.approx(base_tr.elapsed_minutes + gap_min, abs=1e-6)
        assert tr4[0].longest_wait is not None
        assert tr4[0].longest_wait.from_activity == prev_step_act
        assert tr4[0].longest_wait.to_activity == target_step_act
        assert tr4[0].longest_wait.minutes == pytest.approx(orig_wait_k + gap_min, abs=1e-6)
        qd_findings = [f for f in cf4[0].findings if f.finding_type == "QUEUE_DELAY"]
        assert any(set(tr4[0].longest_wait.event_ids).issubset(set(f.event_ids)) for f in qd_findings)

        # --- Mutation 5: Truncate case before terminal step -> INCOMPLETE ---
        ev_m5 = _prep_utc(base_ev)
        keep_acts = set(base_tr.ordered_path[:4])
        # Keep only first 4 distinct step occurrences cleanly via step_instance order
        ordered_steps_seen = []
        for s_v in ev_m5["step_instance"].tolist():
            if s_v not in ordered_steps_seen:
                ordered_steps_seen.append(s_v)
        ev_m5_trunc = ev_m5[ev_m5["step_instance"].isin(ordered_steps_seen[:4])].copy()
        exp_el_5, exp_lw_5 = _expected_step_wait_and_longest(ev_m5_trunc, opened_utc)
        p_m5 = d_dir / "m5_truncate.xlsx"
        _write_xlsx_tables(p_m5, ev_m5_trunc.drop(columns=["ts_utc", "lc_rank"]), base_cs)
        _, tr5, cf5 = _run_pipeline(p_m5, prof, baseline, assumptions=cfg_default)
        assert tr5[0].status == "incomplete"
        assert tr5[0].ordered_path == base_tr.ordered_path[:4]
        assert tr5[0].elapsed_minutes == pytest.approx(exp_el_5, abs=1e-6)
        assert tr5[0].longest_wait is not None
        assert tr5[0].longest_wait.minutes == pytest.approx(exp_lw_5[2], abs=1e-6)
        assert cf5[0].conformance == "INCOMPLETE"
        assert not any(f.finding_type == "SKIPPED_MANDATORY_CONTROL" for f in cf5[0].findings)

        # --- Mutation 6: Switch to authorized alternative (valid & invalid authorization) ---
        alt_spec = prof.authorized_alternatives[0]  # type: ignore[index]
        alt_steps = [s.activity for s in alt_spec.steps]
        auth_field = alt_spec.authorization_rule.condition_field  # type: ignore[union-attr]
        auth_val = alt_spec.authorization_rule.condition_value  # type: ignore[union-attr]
        sample_res = str(base_ev["actor_id"].iloc[0])
        alt_rows = []
        cur_t = opened_utc + pd.Timedelta(minutes=10)
        for s_idx, act in enumerate(alt_steps, start=1):
            alt_rows.append(
                {
                    "event_id": f"{std_cid}_ALT_{s_idx}_S",
                    "case_id": std_cid,
                    "activity": act,
                    "lifecycle": "Start",
                    "timestamp": cur_t,
                    "actor_id": sample_res,
                    "step_instance": s_idx,
                }
            )
            cur_t = cur_t + pd.Timedelta(minutes=15)
            alt_rows.append(
                {
                    "event_id": f"{std_cid}_ALT_{s_idx}_C",
                    "case_id": std_cid,
                    "activity": act,
                    "lifecycle": "Complete",
                    "timestamp": cur_t,
                    "actor_id": sample_res,
                    "step_instance": s_idx,
                }
            )
            cur_t = cur_t + pd.Timedelta(minutes=20)
        alt_ev_df = pd.DataFrame(alt_rows)
        alt_cs_auth = base_cs.copy()
        alt_cs_auth[auth_field] = auth_val
        p_m6a = d_dir / "m6_alt_valid.xlsx"
        _write_xlsx_tables(p_m6a, alt_ev_df, alt_cs_auth)
        _, tr6a, cf6a = _run_pipeline(p_m6a, prof, baseline, assumptions=cfg_default)
        assert tr6a[0].ordered_path == alt_steps
        assert tr6a[0].elapsed_minutes == pytest.approx(
            (alt_ev_df["timestamp"].max() - opened_utc).total_seconds() / 60.0, abs=1e-6
        )
        assert tr6a[0].longest_wait is not None
        assert tr6a[0].longest_wait.to_activity == alt_steps[1]
        assert tr6a[0].longest_wait.minutes == pytest.approx(20.0, abs=1e-6)
        assert cf6a[0].conformance == "AUTHORIZED_ALTERNATIVE"

        alt_cs_unauth = base_cs.copy()
        alt_cs_unauth[auth_field] = "NotApproved_Override"
        p_m6b = d_dir / "m6_alt_unauth.xlsx"
        _write_xlsx_tables(p_m6b, alt_ev_df, alt_cs_unauth)
        _, _, cf6b = _run_pipeline(p_m6b, prof, baseline, assumptions=cfg_default)
        assert cf6b[0].conformance == "DEVIATING"
        assert any(f.finding_type == "UNAUTHORIZED_FAST_PATH" for f in cf6b[0].findings)

        # --- Mutation 7: Combine two mutations (delete mandatory control + 24h queue gap) ---
        ev_m7 = ev_m4[ev_m4["activity"] != mand_act].copy()
        exp_el_7, exp_lw_7 = _expected_step_wait_and_longest(ev_m7, opened_utc)
        p_m7 = d_dir / "m7_combined.xlsx"
        _write_xlsx_tables(p_m7, ev_m7.drop(columns=["ts_utc", "lc_rank"]), base_cs)
        _, tr7, cf7 = _run_pipeline(p_m7, prof, baseline, assumptions=cfg_default)
        assert tr7[0].ordered_path == [a for a in base_tr.ordered_path if a != mand_act]
        assert tr7[0].elapsed_minutes == pytest.approx(exp_el_7, abs=1e-6)
        assert tr7[0].longest_wait is not None
        assert tr7[0].longest_wait.minutes == pytest.approx(exp_lw_7[2], abs=1e-6)
        ftypes7 = {f.finding_type for f in cf7[0].findings}
        assert {"SKIPPED_MANDATORY_CONTROL", "QUEUE_DELAY"}.issubset(ftypes7)

        # --- Mutation 8: Shuffle rows ---
        ev_m8 = _prep_utc(base_ev).drop(columns=["ts_utc", "lc_rank"]).sample(frac=1.0, random_state=77).reset_index(drop=True)
        p_m8 = d_dir / "m8_shuffled.xlsx"
        _write_xlsx_tables(p_m8, ev_m8, base_cs)
        _, tr8, cf8 = _run_pipeline(p_m8, prof, baseline, assumptions=cfg_default)
        assert tr8[0].ordered_path == base_tr.ordered_path
        assert tr8[0].elapsed_minutes == pytest.approx(base_tr.elapsed_minutes, abs=1e-6)
        assert tr8[0].longest_wait == base_tr.longest_wait
        assert cf8[0].conformance == "STANDARD"

        # --- Mutation 9: Mixed timestamp formats (Excel serial float, UTC ISO, local slash, +05:30) ---
        ev_m9 = _prep_utc(base_ev)
        fmt_vals: list[object] = []
        for r_i, utc_ts in enumerate(ev_m9["ts_utc"].tolist()):
            if r_i % 4 == 0:
                naive_local = utc_ts.tz_convert(tz_name).tz_localize(None).to_pydatetime()
                fmt_vals.append(float(to_excel(naive_local, epoch=CALENDAR_WINDOWS_1900)))
            elif r_i % 4 == 1:
                fmt_vals.append(utc_ts.tz_convert("UTC").strftime("%Y-%m-%dT%H:%M:%SZ"))
            elif r_i % 4 == 2:
                local_ts = utc_ts.tz_convert(tz_name)
                fmt_vals.append(local_ts.strftime("%Y/%m/%d %H:%M:%S"))
            else:
                local_ts = utc_ts.tz_convert(tz_name)
                fmt_vals.append(local_ts.isoformat())

        wb9 = openpyxl.Workbook()
        ws_ev9 = wb9.active
        ws_ev9.title = "Event_Log"
        raw_cols9 = [c for c in base_ev.columns]
        ws_ev9.append(raw_cols9)
        for row_idx, row_rec in enumerate(ev_m9[raw_cols9].to_dict(orient="records")):
            row_rec["timestamp"] = fmt_vals[row_idx]
            ws_ev9.append([row_rec[c] for c in raw_cols9])
        ws_cs9 = wb9.create_sheet("Cases")
        ws_cs9.append([str(c) for c in base_cs.columns])
        for row in base_cs.itertuples(index=False, name=None):
            ws_cs9.append([val.strftime("%Y-%m-%dT%H:%M:%SZ") if isinstance(val, pd.Timestamp) else val for val in row])
        p_m9 = d_dir / "m9_mixed_ts.xlsx"
        wb9.save(p_m9)
        _, tr9, cf9 = _run_pipeline(p_m9, prof, baseline, assumptions=cfg_default)
        assert tr9[0].ordered_path == base_tr.ordered_path
        assert tr9[0].elapsed_minutes == pytest.approx(base_tr.elapsed_minutes, abs=1e-4)
        assert tr9[0].longest_wait is not None
        assert base_tr.longest_wait is not None
        assert tr9[0].longest_wait.minutes == pytest.approx(base_tr.longest_wait.minutes, abs=1e-4)
        assert cf9[0].conformance == "STANDARD"

        # --- Mutation 10: Rename all columns in Event_Log-only CSV (opaque headers) ---
        rename_map = {
            "event_id": "hdr_alpha",
            "case_id": "hdr_beta",
            "activity": "hdr_gamma",
            "lifecycle": "hdr_delta",
            "timestamp": "hdr_epsilon",
            "actor_id": "hdr_zeta",
            "department": "hdr_eta",
            "system": "hdr_theta",
            "step_instance": "hdr_iota",
        }
        ev_m10 = _prep_utc(base_ev)
        ev_m10["timestamp"] = ev_m10["ts_utc"].dt.strftime("%Y-%m-%dT%H:%M:%SZ")
        ev_m10 = ev_m10.drop(columns=["ts_utc", "lc_rank"]).rename(columns=rename_map)
        p_m10 = d_dir / "m10_renamed.csv"
        ev_m10.to_csv(p_m10, index=False)
        ing10, tr10, _ = _run_pipeline(
            p_m10,
            prof,
            baseline,
            assumptions=cfg_default,
            source_timezone="UTC",
        )
        assert ing10.quality.column_mapping["case_id"] == "hdr_beta"
        assert ing10.quality.column_mapping["activity"] == "hdr_gamma"
        assert tr10[0].ordered_path == base_tr.ordered_path
        first_step_ts = pd.Timestamp(tr10[0].start_ts)
        last_step_ts = pd.Timestamp(tr10[0].end_ts)
        expected_ev_only_elapsed = (last_step_ts - first_step_ts).total_seconds() / 60.0
        assert tr10[0].elapsed_minutes == pytest.approx(expected_ev_only_elapsed, abs=1e-6)


def test_part_b_holdout_25_cases_endpoint_parity_and_sub_3s_across_domains(tmp_path: Path) -> None:
    """Hold out 25 real cases per domain, POST to /api/unseen/run, verify <3s & bit-identical parity."""
    isolated_app = create_app()
    with TestClient(isolated_app) as client:
        domains = client.get("/api/domains").json()["domains"]
        assert len(domains) == 4

        for d_item in domains:
            did = d_item["domain_id"]
            wb_path = DATA_DIR / d_item["source_file"]
            raw_ev = pd.read_excel(wb_path, sheet_name="Event_Log")
            raw_cs = pd.read_excel(wb_path, sheet_name="Cases")

            holdout_cids = sorted(raw_cs["case_id"].astype(str).unique().tolist())[-25:]
            ev_holdout = raw_ev[raw_ev["case_id"].astype(str).isin(set(holdout_cids))].copy()
            cs_holdout = raw_cs[raw_cs["case_id"].astype(str).isin(set(holdout_cids))].copy()

            batch_xlsx = tmp_path / f"{did}_holdout_25.xlsx"
            _write_xlsx_tables(batch_xlsx, ev_holdout, cs_holdout)

            t0 = time.perf_counter()
            with batch_xlsx.open("rb") as fh:
                resp = client.post(
                    "/api/unseen/run",
                    data={"domain": did, "export_format": "json"},
                    files={
                        "file": (
                            batch_xlsx.name,
                            fh,
                            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        )
                    },
                )
            wall_s = time.perf_counter() - t0
            assert resp.status_code == 200, resp.text
            assert wall_s < 3.0, f"{did} took {wall_s:.2f}s (> 3.0s limit)"

            body = resp.json()
            assert body["meta"]["domain"] == did
            assert body["meta"]["n_cases"] == 25
            assert body["meta"]["baseline_version"] == d_item["baseline_version"]
            assert body["batch_summary"]["mode"] == "apply"
            assert body["quality_summary"]["counts"]["events"] == len(ev_holdout)

            # Confirm baseline snapshot on server stayed untouched.
            domains_after = client.get("/api/domains", params={"domain": did}).json()["domains"][0]
            assert domains_after["baseline_summary"] == d_item["baseline_summary"]

            # Assert 100% parity for all 25 held-out cases vs full-log engine results.
            assert len(body["rows"]) == 25
            for row in body["rows"]:
                cid = row["case_id"]
                full_detail = client.get(f"/api/cases/{cid}", params={"domain": did}).json()
                full_tr = full_detail["trace"]
                full_cf = full_detail["conformance"]

                assert row["ordered_path"] == full_tr["ordered_path"]
                assert row["elapsed_minutes"] == pytest.approx(full_tr["elapsed_minutes"], abs=1e-9)
                assert row["status"] == full_tr["status"]
                assert row["conformance"] == full_cf["conformance"]
                assert row["impact"] == full_cf["impact"]
                if full_tr["longest_wait"] is None:
                    assert row["longest_wait"] is None
                else:
                    assert row["longest_wait"]["from"] == full_tr["longest_wait"]["from_activity"]
                    assert row["longest_wait"]["to"] == full_tr["longest_wait"]["to_activity"]
                    assert row["longest_wait"]["minutes"] == pytest.approx(
                        full_tr["longest_wait"]["minutes"], abs=1e-9
                    )
                assert [
                    (f["finding_type"], f["expected"], f["observed"]) for f in row["findings"]
                ] == [
                    (f["finding_type"], f["expected"], f["observed"]) for f in full_cf["findings"]
                ]

            # Validate CSV & JSON exports cleanly
            parsed_csv = list(csv.DictReader(io.StringIO(body["exports"]["csv"])))
            assert len(parsed_csv) == 25
            parsed_json = json.loads(body["exports"]["json"])
            assert len(parsed_json["rows"]) == 25

            # Direct downloadable CSV attachment mode
            with batch_xlsx.open("rb") as fh:
                csv_resp = client.post(
                    "/api/unseen/run",
                    data={"domain": did, "export_format": "csv"},
                    files={"file": (batch_xlsx.name, fh, "application/octet-stream")},
                )
            assert csv_resp.status_code == 200
            assert "text/csv" in csv_resp.headers["content-type"]
            assert len(list(csv.DictReader(io.StringIO(csv_resp.text)))) == 25


def test_part_b_unseen_event_log_only_missing_extra_cols_unknown_activity_and_422(
    tmp_path: Path,
) -> None:
    """Verify Event_Log-only CSV, extra/missing cols, quarantine, dupes, UNKNOWN_ACTIVITY, and 422 flow."""
    isolated_app = create_app()
    with TestClient(isolated_app) as client:
        domains = client.get("/api/domains").json()["domains"]
        d0 = domains[0]
        did = d0["domain_id"]
        wb_path = DATA_DIR / d0["source_file"]
        raw_ev = pd.read_excel(wb_path, sheet_name="Event_Log")

        sample_cids = sorted(raw_ev["case_id"].astype(str).unique().tolist())[:25]
        sub_ev = raw_ev[raw_ev["case_id"].astype(str).isin(set(sample_cids))].copy()
        # Rename core headers cleanly, drop optional resource/lifecycle/event_id/step_instance,
        # keep only Event_Log in CSV, and add custom arbitrary extra columns.
        slim_ev = pd.DataFrame(
            {
                "batch_case_ref": sub_ev["case_id"].astype(str),
                "step_action": sub_ev["activity"].astype(str),
                "recorded_at_utc": pd.to_datetime(sub_ev["timestamp"])
                .dt.tz_localize("Asia/Kolkata")
                .dt.tz_convert("UTC")
                .dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "custom_cost_bucket": "Tier-A",
                "custom_inspector": "AuditBot",
            }
        )
        # Inject an unseen unknown activity into the first case
        first_cid = sample_cids[0]
        first_case_ts = pd.to_datetime(slim_ev[slim_ev["batch_case_ref"] == first_cid]["recorded_at_utc"].iloc[1])
        surprise_act = "Jury_Surprise_Manual_Check"
        unknown_row = {
            "batch_case_ref": first_cid,
            "step_action": surprise_act,
            "recorded_at_utc": (first_case_ts + pd.Timedelta(minutes=3)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "custom_cost_bucket": "Tier-A",
            "custom_inspector": "AuditBot",
        }
        # Inject 1 exact duplicate and 1 bad timestamp row (to be quarantined)
        dup_row = slim_ev.iloc[0].to_dict()
        bad_row = {
            "batch_case_ref": first_cid,
            "step_action": surprise_act,
            "recorded_at_utc": "NOT_A_TIMESTAMP",
            "custom_cost_bucket": "Tier-Z",
            "custom_inspector": "AuditBot",
        }
        messy_df = pd.concat(
            [slim_ev, pd.DataFrame([unknown_row, dup_row, bad_row])],
            ignore_index=True,
        )

        csv_path = tmp_path / "messy_event_log_only.csv"
        messy_df.to_csv(csv_path, index=False)

        t0 = time.perf_counter()
        with csv_path.open("rb") as fh:
            resp = client.post(
                "/api/unseen/run",
                data={"domain": did, "source_timezone": "UTC"},
                files={"file": (csv_path.name, fh, "text/csv")},
            )
        assert (time.perf_counter() - t0) < 3.0
        assert resp.status_code == 200, resp.text
        body = resp.json()

        assert body["batch_summary"]["n_cases"] == 25
        assert surprise_act in body["batch_summary"]["unknown_activities"]
        assert body["quality_summary"]["counts"]["exact_duplicates_dropped"] == 1
        assert len(body["quality_summary"]["quarantined_rows"]) == 1

        mutated_row = next(r for r in body["rows"] if r["case_id"] == first_cid)
        assert mutated_row["conformance"] == "DEVIATING"
        finding_types = {f["finding_type"] for f in mutated_row["findings"]}
        assert "UNKNOWN_ACTIVITY" in finding_types
        assert "EXTRA_ACTIVITY" in finding_types

        # Also check 422 SchemaDetectionError on competing ambiguous ID columns + recovery via column_mapping
        ambig_df = pd.DataFrame(
            {
                "x1": [
                    d0["known_activities"][0],
                    d0["known_activities"][1],
                    d0["known_activities"][0],
                    d0["known_activities"][1],
                ],
                "x2": [
                    "2026-01-01T00:00:00Z",
                    "2026-01-01T00:10:00Z",
                    "2026-01-01T01:00:00Z",
                    "2026-01-01T01:10:00Z",
                ],
                "x3": ["C001", "C001", "C002", "C002"],
                "x4": ["A001", "A001", "A002", "A002"],
            }
        )
        ambig_bytes = ambig_df.to_csv(index=False).encode("utf-8")
        r_422 = client.post(
            "/api/unseen/run",
            data={"domain": did},
            files={"file": ("ambig.csv", ambig_bytes, "text/csv")},
        )
        assert r_422.status_code == 422
        assert r_422.json()["error"] == "schema_detection_low_confidence"

        r_ok = client.post(
            "/api/unseen/run",
            data={
                "domain": did,
                "column_mapping": json.dumps(
                    {"case_id": "x3", "activity": "x1", "timestamp": "x2"}
                ),
            },
            files={"file": ("ambig.csv", ambig_bytes, "text/csv")},
        )
        assert r_ok.status_code == 200
        assert r_ok.json()["rows"][0]["ordered_path"] == [
            d0["known_activities"][0],
            d0["known_activities"][1],
        ]


def test_unseen_registered_across_all_endpoints_apply_mode_and_persistence(tmp_path: Path) -> None:
    """Register unseen run, verify all 12 endpoints, frozen baseline, small-n tags, persistence & DELETE."""
    unseen_dir = tmp_path / "persisted_unseen"
    app1 = create_app(enable_ml=False, unseen_dir=unseen_dir, max_unseen_runs=2)

    with TestClient(app1) as client:
        domains = client.get("/api/domains").json()["domains"]
        d0 = domains[0]
        did = d0["domain_id"]
        wb_path = DATA_DIR / d0["source_file"]
        raw_ev = pd.read_excel(wb_path, sheet_name="Event_Log")
        raw_cs = pd.read_excel(wb_path, sheet_name="Cases")

        holdout_cids = sorted(raw_cs["case_id"].astype(str).unique().tolist())[-25:]
        ev_25 = raw_ev[raw_ev["case_id"].astype(str).isin(set(holdout_cids))].copy()
        cs_25 = raw_cs[raw_cs["case_id"].astype(str).isin(set(holdout_cids))].copy()

        batch_25 = tmp_path / "heldout_25.xlsx"
        _write_xlsx_tables(batch_25, ev_25, cs_25)

        up_resp = client.post(
            "/api/unseen/run",
            data={"domain": did, "export_format": "json"},
            files={"file": (batch_25.name, batch_25.read_bytes(), "application/octet-stream")},
        )
        assert up_resp.status_code == 200, up_resp.text
        up_body = up_resp.json()
        run_id = up_body["run_id"]
        unseen_did = up_body["domain_id"]
        assert unseen_did == f"unseen-{run_id}"
        assert up_body["parent_domain"] == did
        assert up_body["n_cases"] == 25
        assert up_body["baseline_version"] == d0["baseline_version"]
        assert up_body["is_unseen"] is True
        assert up_body["created_at"]
        assert "unseen run, 25 cases" in up_body["label"]

        # Listed in GET /api/domains with readable label
        domains_with_unseen = client.get("/api/domains").json()["domains"]
        unseen_entry = next(d for d in domains_with_unseen if d["domain_id"] == unseen_did)
        assert unseen_entry["label"] == up_body["label"]
        assert unseen_entry["is_unseen"] is True
        assert unseen_entry["parent_domain"] == did
        assert unseen_entry["n_cases"] == 25
        assert unseen_entry["baseline_version"] == d0["baseline_version"]
        assert unseen_entry["baseline_summary"] == d0["baseline_summary"]

        parent_radar = client.get("/api/health-radar", params={"domain": did}).json()

        # Call every required analytics endpoint with ?domain=unseen-<run_id> and print summary
        summary_lines: list[str] = []

        r_kpis = client.get("/api/kpis", params={"domain": unseen_did})
        assert r_kpis.status_code == 200
        kpis = r_kpis.json()
        assert kpis["meta"]["n_cases"] == 25
        assert kpis["case_counts"]["n_total_cases"] == 25
        summary_lines.append(f"GET /api/kpis -> {r_kpis.status_code}, n_total_cases={kpis['case_counts']['n_total_cases']}")

        r_pg = client.get("/api/process-graph", params={"domain": unseen_did, "layer": "observed"})
        assert r_pg.status_code == 200
        pg = r_pg.json()
        assert pg["meta"]["n_cases"] == 25
        assert pg["summary"]["mode"] == "apply"
        assert pg["summary"]["n_cases"] == 25
        assert pg["nodes"] and pg["edges"]
        summary_lines.append(f"GET /api/process-graph -> {r_pg.status_code}, nodes={len(pg['nodes'])}, edges={len(pg['edges'])}, n_cases={pg['summary']['n_cases']}")

        r_bn = client.get("/api/bottlenecks", params={"domain": unseen_did})
        assert r_bn.status_code == 200
        bn = r_bn.json()
        assert bn["meta"]["n_cases"] == 25
        assert bn["bottlenecks"]
        summary_lines.append(f"GET /api/bottlenecks -> {r_bn.status_code}, count={len(bn['bottlenecks'])}, top_delay={bn['bottlenecks'][0]['total_delay_minutes']:.1f}")

        r_var = client.get("/api/variants", params={"domain": unseen_did})
        assert r_var.status_code == 200
        var = r_var.json()
        assert var["meta"]["n_cases"] == 25
        assert sum(v["frequency"] for v in var["variants"]) == 25
        summary_lines.append(f"GET /api/variants -> {r_var.status_code}, variants={len(var['variants'])}, total_cases={sum(v['frequency'] for v in var['variants'])}")

        r_dev = client.get("/api/deviations", params={"domain": unseen_did})
        assert r_dev.status_code == 200
        dev = r_dev.json()
        assert dev["meta"]["n_cases"] == 25
        assert sum(item["case_count"] for item in dev["by_impact"]) == 25
        summary_lines.append(f"GET /api/deviations -> {r_dev.status_code}, impacts_total={sum(item['case_count'] for item in dev['by_impact'])}")

        r_cases = client.get("/api/cases", params={"domain": unseen_did, "page": 1, "page_size": 50})
        assert r_cases.status_code == 200
        cases_body = r_cases.json()
        assert cases_body["meta"]["n_cases"] == 25
        assert cases_body["total_items"] == 25
        first_cid = cases_body["items"][0]["case_id"]
        summary_lines.append(f"GET /api/cases -> {r_cases.status_code}, total_items={cases_body['total_items']}")

        r_cd = client.get(f"/api/cases/{first_cid}", params={"domain": unseen_did})
        assert r_cd.status_code == 200
        cd = r_cd.json()
        assert cd["meta"]["n_cases"] == 25
        assert cd["case_id"] == first_cid
        assert cd["events"]
        summary_lines.append(f"GET /api/cases/{first_cid} -> {r_cd.status_code}, events={len(cd['events'])}")

        r_tr = client.get("/api/trends", params={"domain": unseen_did})
        assert r_tr.status_code == 200
        tr = r_tr.json()
        assert tr["meta"]["n_cases"] == 25
        assert sum(pt["opened_cases"] for pt in tr["weekly_trends"]) == 25
        summary_lines.append(f"GET /api/trends -> {r_tr.status_code}, weeks={len(tr['weekly_trends'])}, opened={sum(pt['opened_cases'] for pt in tr['weekly_trends'])}")

        r_hr = client.get("/api/health-radar", params={"domain": unseen_did})
        assert r_hr.status_code == 200
        hr = r_hr.json()
        assert hr["meta"]["n_cases"] == 25
        assert len(hr["dimensions"]) == 6
        assert hr["baseline_overall_score"] == pytest.approx(parent_radar["baseline_overall_score"], abs=1e-9)
        for dim, p_dim in zip(hr["dimensions"], parent_radar["dimensions"]):
            assert dim["baseline_value"] == pytest.approx(p_dim["baseline_value"], abs=1e-9)
            assert dim["baseline_n"] == p_dim["baseline_n"]
        summary_lines.append(f"GET /api/health-radar -> {r_hr.status_code}, dims={len(hr['dimensions'])}, baseline_overall={hr['baseline_overall_score']:.2f}")

        r_hm = client.get("/api/volume-heatmap", params={"domain": unseen_did, "mode": "weekday_hour", "metric": "case_starts"})
        assert r_hm.status_code == 200
        hm = r_hm.json()
        assert hm["meta"]["n_cases"] == 25
        assert hm["n_cases"] == 25
        assert sum(c["count"] for c in hm["cells"]) == 25
        summary_lines.append(f"GET /api/volume-heatmap -> {r_hm.status_code}, cells={len(hm['cells'])}, case_starts={sum(c['count'] for c in hm['cells'])}")

        top_edge = bn["bottlenecks"][0]
        r_sim = client.post(
            "/api/simulate",
            params={"domain": unseen_did},
            json={
                "action": "scale",
                "target_type": "transition",
                "from_activity": top_edge["from_activity"],
                "to_activity": top_edge["to_activity"],
                "wait_speedup_pct": 50.0,
            },
        )
        assert r_sim.status_code == 200, r_sim.text
        sim = r_sim.json()
        assert sim["meta"]["n_cases"] == 25
        assert sim["n_evaluated_complete_cases"] + sim["n_incomplete_excluded"] == 25
        summary_lines.append(f"POST /api/simulate -> {r_sim.status_code}, evaluated_plus_excl={sim['n_evaluated_complete_cases'] + sim['n_incomplete_excluded']}, affected={sim['n_affected_cases']}")

        r_rec = client.get("/api/recommendations", params={"domain": unseen_did})
        assert r_rec.status_code == 200
        rec = r_rec.json()
        assert rec["meta"]["n_cases"] == 25
        assert len(rec["recommendations"]) >= 1
        summary_lines.append(f"GET /api/recommendations -> {r_rec.status_code}, recs={len(rec['recommendations'])}")

        print("\nUNSEEN ENDPOINT VERIFICATION (" + unseen_did + "):\n  " + "\n  ".join(summary_lines))

        # Test tiny 1-case batch -> must not fail or return empty, must tag insufficient evidence
        one_cid = holdout_cids[0]
        ev_1 = raw_ev[raw_ev["case_id"].astype(str) == one_cid].copy()
        cs_1 = raw_cs[raw_cs["case_id"].astype(str) == one_cid].copy()
        batch_1 = tmp_path / "tiny_1.xlsx"
        _write_xlsx_tables(batch_1, ev_1, cs_1)
        r_u1 = client.post(
            "/api/unseen/run",
            data={"domain": did},
            files={"file": (batch_1.name, batch_1.read_bytes(), "application/octet-stream")},
        )
        assert r_u1.status_code == 200
        tiny_did = r_u1.json()["domain_id"]
        assert r_u1.json()["n_cases"] == 1
        assert client.get("/api/kpis", params={"domain": tiny_did}).json()["evidence_summary"]["insufficient_evidence"] is True
        assert client.get("/api/health-radar", params={"domain": tiny_did}).json()["insufficient_evidence"] is True
        assert client.get("/api/recommendations", params={"domain": tiny_did}).json()["recommendations"]
        assert "insufficient evidence" in client.get("/api/deviations", params={"domain": tiny_did}).json()["evidence_note"]

    # Simulate backend restart: fresh app instance loads persisted JSON unseen runs cleanly
    app2 = create_app(enable_ml=False, unseen_dir=unseen_dir, max_unseen_runs=2)
    with TestClient(app2) as client2:
        doms2 = client2.get("/api/domains").json()["domains"]
        ids2 = {d["domain_id"] for d in doms2}
        assert unseen_did in ids2
        assert tiny_did in ids2
        assert client2.get("/api/kpis", params={"domain": unseen_did}).json()["case_counts"]["n_total_cases"] == 25

        # Upload a 3rd run -> eviction limit max_unseen_runs=2 evicts oldest run from memory + disk
        two_cids = set(holdout_cids[1:3])
        batch_2 = tmp_path / "small_2.xlsx"
        _write_xlsx_tables(
            batch_2,
            raw_ev[raw_ev["case_id"].astype(str).isin(two_cids)].copy(),
            raw_cs[raw_cs["case_id"].astype(str).isin(two_cids)].copy(),
        )
        r_u2 = client2.post(
            "/api/unseen/run",
            data={"domain": did},
            files={"file": (batch_2.name, batch_2.read_bytes(), "application/octet-stream")},
        )
        assert r_u2.status_code == 200
        third_did = r_u2.json()["domain_id"]
        doms_after_evict = [d for d in client2.get("/api/domains").json()["domains"] if d["is_unseen"]]
        assert len(doms_after_evict) == 2
        assert {d["domain_id"] for d in doms_after_evict} == {tiny_did, third_did}
        assert len(list(unseen_dir.glob("unseen-*.json"))) == 2

        # DELETE /api/unseen/{run_id} removes from memory and disk
        del_r = client2.delete(f"/api/unseen/{r_u2.json()['run_id']}")
        assert del_r.status_code == 200
        assert del_r.json()["deleted"] is True
        assert del_r.json()["remaining_unseen_runs"] == 1
        assert client2.get("/api/kpis", params={"domain": third_did}).status_code == 404
        assert not (unseen_dir / f"{third_did}.json").exists()


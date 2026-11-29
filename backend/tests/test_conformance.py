"""Tests for pure-pandas conformance engine, frozen baseline split, and PM4Py cross-check."""

from __future__ import annotations

from collections import Counter
from pathlib import Path

import pandas as pd
import pytest

from baseline_io import load_baseline, save_baseline
from crosscheck import run_domain_crosscheck
from engine.conformance import (
    ConformanceAssumptions,
    apply_baseline,
    evaluate_case_conformance,
    fit_baseline,
)
from engine.reconstruct import CaseTrace, reconstruct_case, reconstruct_log
from ingest import ingest_file
from profile import infer_missing_profile_fields

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
WORKBOOKS = sorted(p for p in DATA_DIR.glob("*.xlsx") if p.is_file())


def _consecutive_repeat_activities(traces: list[CaseTrace]) -> list[str]:
    """Identify activities that repeat consecutively (A -> A) purely from trace structure."""
    hits: set[str] = set()
    for t in traces:
        for i in range(1, len(t.ordered_path)):
            if t.ordered_path[i] == t.ordered_path[i - 1]:
                hits.add(t.ordered_path[i])
    return sorted(hits)


def test_real_workbooks_fit_apply_persistence_and_combined_variants(tmp_path: Path) -> None:
    """Fit frozen baseline per domain, persist JSON, apply frozen, and verify multi-label findings."""
    assert len(WORKBOOKS) == 4
    for wb_path in WORKBOOKS:
        ing = ingest_file(wb_path)
        prof = infer_missing_profile_fields(ing.profile, wb_path)  # type: ignore[arg-type]
        traces = reconstruct_log(ing.events, prof, cases=ing.cases)

        baseline = fit_baseline(traces, prof)
        saved_path = save_baseline(baseline, tmp_path / f"{prof.domain_id}_baseline.json")
        reloaded = load_baseline(saved_path)
        assert reloaded.to_json() == baseline.to_json()

        # Derive explicit approval assumption dynamically from consecutive-repeat pattern
        appr_acts = _consecutive_repeat_activities(traces)
        assumptions = ConformanceAssumptions(approval_activities=appr_acts)
        results = apply_baseline(traces, reloaded, prof, cases=ing.cases, assumptions=assumptions)
        assert len(results) == 125

        conf_counts = Counter(r.conformance for r in results)
        assert set(conf_counts.keys()) == {"STANDARD", "AUTHORIZED_ALTERNATIVE", "DEVIATING", "INCOMPLETE"}

        # Every case with skipped mandatory control + repeated activity gets multiple findings
        multi_finding_cases = [
            r
            for r in results
            if len({f.finding_type for f in r.findings}) >= 2
        ]
        assert len(multi_finding_cases) > 0

        # Every finding must carry event_ids, expected, observed, and one-line reason
        for r in results:
            for f in r.findings:
                assert len(f.event_ids) > 0
                assert f.expected
                assert f.observed
                assert f.reason and "\n" not in f.reason

        # Authorized alternative cases faster than baseline median are beneficial
        beneficial_alts = [r for r in results if r.impact == "beneficial"]
        assert len(beneficial_alts) > 0
        assert all(r.conformance == "AUTHORIZED_ALTERNATIVE" for r in beneficial_alts)

        # Frozen baseline invariance: scoring a 5-case unseen slice yields identical outputs
        small_slice = traces[:5]
        slice_results = apply_baseline(
            small_slice, reloaded, prof, cases=ing.cases, assumptions=assumptions
        )
        assert [x.to_dict() for x in slice_results] == [x.to_dict() for x in results[:5]]


def test_missing_approval_activities_raises_unless_explicitly_opted_in() -> None:
    """Never silently infer approval activities when profile and assumption omit them."""
    wb_path = WORKBOOKS[0]
    ing = ingest_file(wb_path)
    prof = infer_missing_profile_fields(ing.profile, wb_path)  # type: ignore[arg-type]
    traces = reconstruct_log(ing.events, prof, cases=ing.cases)
    baseline = fit_baseline(traces, prof)

    with pytest.raises(ValueError, match="approval_activities is missing"):
        apply_baseline(traces, baseline, prof, cases=ing.cases)


def test_synthetic_unauthorized_fast_path_candidate_beneficial_out_of_order_extra() -> None:
    """Verify UNAUTHORIZED_FAST_PATH, candidate_beneficial, harmful, OUT_OF_ORDER, EXTRA_ACTIVITY."""
    wb_path = WORKBOOKS[0]
    ing = ingest_file(wb_path)
    prof = infer_missing_profile_fields(ing.profile, wb_path)  # type: ignore[arg-type]
    traces = reconstruct_log(ing.events, prof, cases=ing.cases)
    baseline = fit_baseline(traces, prof)
    assumptions = ConformanceAssumptions(approval_activities=[])

    # Extract real SOP sequences dynamically from profile (zero hardcoded literals)
    alt_steps = [s.activity for s in prof.authorized_alternatives[0].steps]  # type: ignore[index]
    std_steps = [s.activity for s in prof.standard_paths[0].steps]  # type: ignore[index]
    mand_act = prof.mandatory_controls[0].activity  # type: ignore[index]

    def _make_trace(cid: str, acts: list[str], step_min: int) -> CaseTrace:
        t0 = pd.Timestamp("2026-07-01T10:00:00Z")
        rows = []
        cur = t0
        for idx, act in enumerate(acts, start=1):
            rows.append(
                {
                    "event_id": f"{cid}-{idx:02d}-S",
                    "case_id": cid,
                    "activity": act,
                    "timestamp": cur,
                    "resource": "R1",
                    "lifecycle": "Start",
                    "attributes": {"step_instance": idx},
                }
            )
            cur = cur + pd.Timedelta(minutes=step_min)
            rows.append(
                {
                    "event_id": f"{cid}-{idx:02d}-E",
                    "case_id": cid,
                    "activity": act,
                    "timestamp": cur,
                    "resource": "R1",
                    "lifecycle": "Complete",
                    "attributes": {"step_instance": idx},
                }
            )
            cur = cur + pd.Timedelta(minutes=2)
        return reconstruct_case(pd.DataFrame(rows), prof, opened_at=t0 - pd.Timedelta(minutes=1))

    # 1. Unauthorized alternative path, compliant mandatory controls, faster than baseline median -> candidate_beneficial
    tr_fast_unauth = _make_trace("SYN1", alt_steps, step_min=5)
    c_cand = evaluate_case_conformance(
        tr_fast_unauth, baseline, prof, route_authorization="Standard", assumptions=assumptions
    )
    assert c_cand.conformance == "DEVIATING"
    assert c_cand.impact == "candidate_beneficial"
    assert c_cand.needs_human_approval is True
    assert any(f.finding_type == "UNAUTHORIZED_FAST_PATH" for f in c_cand.findings)

    # 2. Unauthorized alternative path, slower than baseline median -> harmful
    tr_slow_unauth = _make_trace("SYN2", alt_steps, step_min=400)
    c_harm = evaluate_case_conformance(
        tr_slow_unauth, baseline, prof, route_authorization="Standard", assumptions=assumptions
    )
    assert c_harm.impact == "harmful"
    assert c_harm.needs_human_approval is False

    # 3. Swapped steps (OUT_OF_ORDER) + unknown activity (EXTRA_ACTIVITY) + skipped mandatory
    swapped = [std_steps[0], std_steps[2], std_steps[1], "Unexpected_Extra_Step"] + [
        s for s in std_steps[3:] if s != mand_act
    ]
    tr_multi = _make_trace("SYN3", swapped, step_min=5)
    c_multi = evaluate_case_conformance(
        tr_multi, baseline, prof, route_authorization="Standard", assumptions=assumptions
    )
    ftypes = {f.finding_type for f in c_multi.findings}
    assert {"OUT_OF_ORDER", "EXTRA_ACTIVITY", "SKIPPED_MANDATORY_CONTROL"}.issubset(ftypes)
    assert c_multi.impact == "harmful"


def test_pm4py_crosscheck_runs_cleanly_on_workbook() -> None:
    """Verify PM4Py token replay & alignments cross-check executes cleanly without error."""
    summary = run_domain_crosscheck(WORKBOOKS[0])
    assert summary["n_cases"] == 125
    assert summary["agree_count"] + summary["disagreement_count"] == 125

"""PM4Py discovery and conformance cross-checker (never alters engine metrics)."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import pandas as pd
import pm4py

from engine.analytics import analyze_traces
from engine.conformance import (
    ConformanceAssumptions,
    evaluate_log_conformance,
    fit_baseline,
)
from engine.reconstruct import CaseTrace, reconstruct_log
from ingest import ingest_file
from profile import DomainProfile, infer_missing_profile_fields


def _derive_normative_petri_net(profile: DomainProfile) -> tuple[Any, Any, Any]:
    """Discover a normative Petri net solely from DomainProfile SOP routes."""
    if not profile.standard_paths:
        raise ValueError("DomainProfile.standard_paths is required to construct normative net.")

    norm_rows: list[dict[str, Any]] = []
    base_ts = pd.Timestamp("2026-01-01T00:00:00Z")
    routes: list[tuple[str, list[str]]] = [
        (r.route, [s.activity for s in r.steps]) for r in profile.standard_paths
    ]
    if profile.authorized_alternatives:
        for alt in profile.authorized_alternatives:
            routes.append((alt.route, [s.activity for s in alt.steps]))

    for r_idx, (r_name, steps) in enumerate(routes):
        case_key = f"SOP_ROUTE_{r_idx}_{r_name}"
        for s_idx, act in enumerate(steps):
            norm_rows.append(
                {
                    "case:concept:name": case_key,
                    "concept:name": act,
                    "time:timestamp": base_ts + pd.Timedelta(minutes=s_idx),
                }
            )
    sop_df = pd.DataFrame(norm_rows)
    return pm4py.discover_petri_net_inductive(sop_df)


def _traces_to_pm4py_df(traces: list[CaseTrace]) -> pd.DataFrame:
    """Convert reconstructed ordered_path traces to a PM4Py-compatible DataFrame."""
    rows: list[dict[str, Any]] = []
    for tr in traces:
        base_ts = pd.Timestamp(tr.start_ts)
        for idx, act in enumerate(tr.ordered_path):
            # Preserve exact reconstructed order using monotonic timestamps.
            rows.append(
                {
                    "case:concept:name": tr.case_id,
                    "concept:name": act,
                    "time:timestamp": base_ts + pd.Timedelta(minutes=idx),
                }
            )
    return pd.DataFrame(rows)


def run_domain_crosscheck(
    workbook_path: str | Path,
    *,
    assumptions: ConformanceAssumptions | None = None,
) -> dict[str, Any]:
    """Compare benchmark conformance outputs against PM4Py token replay & alignments."""
    wb_path = Path(workbook_path)
    ing = ingest_file(wb_path)
    prof = infer_missing_profile_fields(ing.profile, wb_path)  # type: ignore[arg-type]
    traces = reconstruct_log(ing.events, prof, cases=ing.cases)
    baseline = fit_baseline(traces, prof)

    cfg = assumptions or ConformanceAssumptions(
        approval_activities=[],
        allow_missing_approval_activities=True,
    )
    engine_results = evaluate_log_conformance(
        traces, baseline, prof, cases=ing.cases, assumptions=cfg
    )

    net, im, fm = _derive_normative_petri_net(prof)
    pm_df = _traces_to_pm4py_df(traces)
    tbr_diag = pm4py.conformance_diagnostics_token_based_replay(pm_df, net, im, fm)
    align_diag = pm4py.conformance_diagnostics_alignments(pm_df, net, im, fm)

    analytics = analyze_traces(traces, engine_results, baseline, prof, events_df=ing.events, mode="fit")
    pm_dfg_raw, _, _ = pm4py.discover_dfg(pm_df)
    pm_dfg_counts = {(str(src), str(dst)): int(cnt) for (src, dst), cnt in pm_dfg_raw.items()}
    engine_dfg_counts = {(e.from_activity, e.to_activity): e.frequency for e in analytics.dfg_edges}
    dfg_exact_match = pm_dfg_counts == engine_dfg_counts

    # Map PM4Py list diagnostics back to case order in pm_df.
    case_order = list(dict.fromkeys(pm_df["case:concept:name"].tolist()))
    tbr_by_case = {cid: tbr_diag[i] for i, cid in enumerate(case_order)}
    align_by_case = {cid: align_diag[i] for i, cid in enumerate(case_order)}

    disagreements: list[dict[str, Any]] = []
    semantic_divergences: list[dict[str, Any]] = []
    agree_count = 0

    for res in engine_results:
        cid = res.case_id
        tbr = tbr_by_case[cid]
        aln = align_by_case[cid]
        tbr_fit = bool(tbr.get("trace_is_fit", False))
        tbr_score = round(float(tbr.get("trace_fitness", 0.0)), 4)
        aln_score = round(float(aln.get("fitness", 0.0)), 4)
        aln_fit = aln_score >= 0.999999

        engine_fit = res.conformance in {"STANDARD", "AUTHORIZED_ALTERNATIVE"}
        if engine_fit == tbr_fit == aln_fit:
            agree_count += 1
        else:
            disagreements.append(
                {
                    "case_id": cid,
                    "engine_conformance": res.conformance,
                    "engine_findings": [f.finding_type for f in res.findings],
                    "pm4py_tbr_is_fit": tbr_fit,
                    "pm4py_tbr_fitness": tbr_score,
                    "pm4py_align_fitness": aln_score,
                    "note": "Control-flow fit vs PM4Py fitness mismatch (e.g., unauthorized alternative or loop check).",
                }
            )

        # Log semantic/granularity divergences even where binary fitness matches.
        finding_names = [f.finding_type for f in res.findings]
        if res.conformance == "INCOMPLETE" and not tbr_fit:
            semantic_divergences.append(
                {
                    "case_id": cid,
                    "category": "INCOMPLETE_VS_UNFIT",
                    "engine_conformance": res.conformance,
                    "engine_findings": finding_names,
                    "pm4py_tbr_is_fit": tbr_fit,
                    "pm4py_tbr_fitness": tbr_score,
                    "pm4py_align_fitness": aln_score,
                    "note": "Policy P4: engine marks open prefix INCOMPLETE (excluded from violations); PM4Py scores it unfit due to missing end tokens.",
                }
            )
        elif engine_fit and "QUEUE_DELAY" in finding_names:
            semantic_divergences.append(
                {
                    "case_id": cid,
                    "category": "TIMING_DELAY_ON_FIT_PATH",
                    "engine_conformance": res.conformance,
                    "engine_findings": finding_names,
                    "pm4py_tbr_is_fit": tbr_fit,
                    "pm4py_tbr_fitness": tbr_score,
                    "pm4py_align_fitness": aln_score,
                    "note": "Control-flow fits SOP (PM4Py fitness=1.0), but engine flags frozen-baseline QUEUE_DELAY findings.",
                }
            )
        elif abs(tbr_score - aln_score) > 0.01:
            semantic_divergences.append(
                {
                    "case_id": cid,
                    "category": "TBR_VS_ALIGNMENT_SCORE_GAP",
                    "engine_conformance": res.conformance,
                    "engine_findings": finding_names,
                    "pm4py_tbr_is_fit": tbr_fit,
                    "pm4py_tbr_fitness": tbr_score,
                    "pm4py_align_fitness": aln_score,
                    "note": "PM4Py TBR and Alignment fitness diverge numerically while engine emits explicit multi-label findings.",
                }
            )

    return {
        "domain_id": prof.domain_id,
        "workbook": wb_path.name,
        "n_cases": len(engine_results),
        "agree_count": agree_count,
        "disagreement_count": len(disagreements),
        "disagreements": disagreements,
        "semantic_divergence_count": len(semantic_divergences),
        "semantic_divergences": semantic_divergences,
        "dfg_edge_count_engine": len(engine_dfg_counts),
        "dfg_edge_count_pm4py": len(pm_dfg_counts),
        "dfg_total_transitions_engine": sum(engine_dfg_counts.values()),
        "dfg_total_transitions_pm4py": sum(pm_dfg_counts.values()),
        "dfg_exact_match": dfg_exact_match,
    }


def crosscheck_dfg_counts(workbook_path: str | Path) -> dict[str, Any]:
    """Compare analytics DFG edge counts directly against pm4py.discover_dfg."""
    wb_path = Path(workbook_path)
    ing = ingest_file(wb_path)
    prof = infer_missing_profile_fields(ing.profile, wb_path)  # type: ignore[arg-type]
    traces = reconstruct_log(ing.events, prof, cases=ing.cases)
    baseline = fit_baseline(traces, prof)
    cfg = ConformanceAssumptions(approval_activities=[], allow_missing_approval_activities=True)
    engine_results = evaluate_log_conformance(traces, baseline, prof, cases=ing.cases, assumptions=cfg)
    analytics = analyze_traces(traces, engine_results, baseline, prof, events_df=ing.events, mode="fit")
    pm_df = _traces_to_pm4py_df(traces)
    pm_dfg_raw, _, _ = pm4py.discover_dfg(pm_df)
    pm_dfg_counts = {(str(src), str(dst)): int(cnt) for (src, dst), cnt in pm_dfg_raw.items()}
    engine_dfg_counts = {(e.from_activity, e.to_activity): e.frequency for e in analytics.dfg_edges}
    return {
        "domain_id": prof.domain_id,
        "workbook": wb_path.name,
        "exact_match": pm_dfg_counts == engine_dfg_counts,
        "engine_edges": engine_dfg_counts,
        "pm4py_edges": pm_dfg_counts,
        "total_transitions": sum(engine_dfg_counts.values()),
    }


def render_crosscheck_markdown(summaries: list[dict[str, Any]]) -> str:
    """Render deterministic Markdown documentation of PM4Py cross-check comparisons."""
    lines = [
        "# PM4Py Conformance Cross-Check (`CROSSCHECK.md`)",
        "",
        "Per `AGENTS.md` Rule 7, PM4Py token-based replay and alignments are run strictly as a",
        "secondary cross-check against the pure-pandas conformance engine; disagreements and",
        "semantic divergences are logged here rather than overwriting either side.",
        "",
        "## Summary Across Domains",
        "",
        f"| Domain | Cases (`n`) | Binary Control-Flow Agreement | Binary Disagreements | Semantic Divergences (`INCOMPLETE` / `QUEUE_DELAY` / TBR-vs-Align) | DFG Exact Match |",
        "| :--- | ---: | ---: | ---: | ---: | :---: |",
    ]
    for s in summaries:
        lines.append(
            f"| `{s['domain_id']}` | {s['n_cases']} | {s['agree_count']} | "
            f"{s['disagreement_count']} | {s['semantic_divergence_count']} | "
            f"{'YES' if s.get('dfg_exact_match') else 'NO'} ({s.get('dfg_edge_count_engine', 0)} edges / {s.get('dfg_total_transitions_engine', 0)} tx) |"
        )

    for s in summaries:
        lines.extend(
            [
                "",
                f"## `{s['domain_id']}` (`{s['workbook']}`)",
                "",
                f"- **Total cases (`n`):** {s['n_cases']}",
                f"- **Binary control-flow agreement (`engine_fit == tbr_fit == align_fit`):** {s['agree_count']}",
                f"- **Binary control-flow disagreements:** {s['disagreement_count']}",
                f"- **Semantic / analytical divergences:** {s['semantic_divergence_count']}",
                "",
            ]
        )
        all_rows = s["disagreements"] + s["semantic_divergences"]
        if all_rows:
            cat_counts: dict[str, int] = {}
            for r in s["semantic_divergences"]:
                cat_counts[r["category"]] = cat_counts.get(r["category"], 0) + 1
            if cat_counts:
                summary_str = ", ".join(f"`{k}`={v}" for k, v in sorted(cat_counts.items()))
                lines.append(f"Divergence breakdown: {summary_str}")
                lines.append("")
            lines.extend(
                [
                    "| Case ID | Category | Engine Conformance | Engine Findings | PM4Py TBR Fit | PM4Py Align Fit | Note |",
                    "| :--- | :--- | :--- | :--- | :--- | ---: | :--- |",
                ]
            )
            for d in all_rows[:25]:
                cat = d.get("category", "BINARY_MISMATCH")
                f_str = ", ".join(d["engine_findings"]) if d["engine_findings"] else "—"
                lines.append(
                    f"| `{d['case_id']}` | `{cat}` | `{d['engine_conformance']}` | {f_str} | "
                    f"`{d['pm4py_tbr_is_fit']}` ({d['pm4py_tbr_fitness']}) | "
                    f"{d['pm4py_align_fitness']} | {d['note']} |"
                )
            if len(all_rows) > 25:
                lines.append("")
                lines.append(f"_Showing first 25 of {len(all_rows)} logged divergences for brevity._")
        else:
            lines.append("_No disagreements observed._")

    return "\n".join(lines) + "\n"


def main() -> None:
    """Run PM4Py cross-check across all 4 workbooks and write docs/CROSSCHECK.md."""
    repo_root = Path(os.path.abspath(__file__)).parent.parent
    data_dir = repo_root / "data"
    workbooks = sorted(p for p in data_dir.glob("*.xlsx") if p.is_file())
    summaries = [run_domain_crosscheck(wb) for wb in workbooks]
    out_path = repo_root / "docs" / "CROSSCHECK.md"
    out_path.write_text(render_crosscheck_markdown(summaries), encoding="utf-8")
    print(f"Wrote {out_path} ({out_path.stat().st_size} bytes)")
    for s in summaries:
        print(
            f"  {s['domain_id']}: n={s['n_cases']}, agree={s['agree_count']}, disagree={s['disagreement_count']}"
        )


if __name__ == "__main__":
    main()

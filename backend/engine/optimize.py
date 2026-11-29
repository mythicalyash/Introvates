"""Pure-pandas case-replay simulator and evidence-backed recommendation engine (zero I/O).

Replays real historical cases under what-if wait/processing scaling or step
removal (preserving distributional effects across mean, median, and p90 with
seeded percentile bootstrap confidence intervals), flags mandatory control
compliance warnings cleanly, computes financial projections solely via explicit
workbooks or editable assumptions, and ranks domain-agnostic recommendations.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import asdict, dataclass, field
from typing import Any, Literal

import numpy as np
import pandas as pd

from engine.analytics import ProcessAnalytics, _align_trace_steps
from engine.conformance import BaselineStats, CaseConformance
from engine.reconstruct import CaseTrace
from profile import DomainProfile

DEFAULT_COST_RATE_PER_HOUR = 75.0
DEFAULT_AUTOMATION_SPEEDUP_PCT = 50.0
DEFAULT_BOOTSTRAP_ITERATIONS = 500
DEFAULT_BOOTSTRAP_SEED = 42

SimulationAction = Literal[
    "scale",
    "remove_step",
    "remove_rework_only",
    "cap_to_baseline_p50",
]
TargetType = Literal["transition", "activity"]


def _norm(value: Any) -> str:
    """Normalize text deterministically for case-insensitive activity matching."""
    if value is None:
        return ""
    return " ".join(str(value).strip().split()).casefold()


def _unique_preserve(items: list[str]) -> list[str]:
    """Deduplicate string IDs deterministically while preserving order."""
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            out.append(item)
    return out


@dataclass(frozen=True)
class OptimizationAssumptions:
    """Editable cost, annualization, bootstrap, and candidate reduction assumptions."""

    cost_rate_per_hour: float | None = None
    cases_per_year: int | None = None
    automation_speedup_pct: float = DEFAULT_AUTOMATION_SPEEDUP_PCT
    bootstrap_iterations: int = DEFAULT_BOOTSTRAP_ITERATIONS
    random_seed: int = DEFAULT_BOOTSTRAP_SEED
    min_samples: int = 3
    epistemic_type: Literal["assumption"] = "assumption"


@dataclass(frozen=True)
class EffectiveCostAssumptions:
    """Effective hourly cost rate and annualized case volume with explicit source provenance."""

    cost_rate_per_hour: float
    cost_rate_source: str
    cases_per_year: int
    cases_per_year_source: str
    observed_span_days: float
    note: str
    epistemic_type: str = "assumption"


@dataclass(frozen=True)
class SimulationSpec:
    """Declarative specification for single-intervention trace replay simulation."""

    action: SimulationAction = "scale"
    target_type: TargetType = "transition"
    from_activity: str | None = None
    to_activity: str | None = None
    activity: str | None = None
    wait_speedup_pct: float = 0.0
    processing_speedup_pct: float = 0.0
    cost_rate_per_hour: float | None = None
    cases_per_year: int | None = None
    bootstrap_iterations: int | None = None
    random_seed: int | None = None


def _extract_workbook_cost_rate(profile: DomainProfile) -> tuple[float | None, str | None]:
    """Inspect DomainProfile.cost_rates cleanly without assuming schema keys."""
    if profile.cost_rates is None:
        return None, None
    source_tag = profile.source_of_each_field.get("cost_rates", "workbook:cost_rates")
    candidates: list[dict[str, Any]] = (
        [profile.cost_rates] if isinstance(profile.cost_rates, dict) else list(profile.cost_rates)
    )
    preferred_keys = (
        "cost_rate_per_hour",
        "hourly_cost_rate",
        "hourly_rate",
        "cost_per_hour",
        "rate_per_hour",
        "rate",
    )
    for row in candidates:
        norm_row = {_norm(k): v for k, v in row.items()}
        for pk in preferred_keys:
            val = norm_row.get(_norm(pk))
            if isinstance(val, (int, float)) and not isinstance(val, bool) and val >= 0:
                return float(val), source_tag
    return None, None


def _estimate_annual_cases(traces: list[CaseTrace]) -> tuple[int, float]:
    """Derive annualized case count from observed UTC start timestamp span."""
    if not traces:
        return 0, 0.0
    ts_list = [pd.Timestamp(t.start_ts) for t in traces]
    ts_utc = [t.tz_convert("UTC") if t.tzinfo else t.tz_localize("UTC") for t in ts_list]
    span_days = max((max(ts_utc) - min(ts_utc)).total_seconds() / 86400.0, 1.0)
    if len(traces) < 2 or span_days < 7.0:
        return len(traces), span_days
    annualized = int(round(len(traces) * (365.25 / span_days)))
    return max(len(traces), annualized), span_days


def determine_cost_assumptions(
    profile: DomainProfile,
    traces: list[CaseTrace],
    assumptions: OptimizationAssumptions | None = None,
    *,
    override_cost_rate: float | None = None,
    override_cases_per_year: int | None = None,
) -> EffectiveCostAssumptions:
    """Determine hourly cost rate and annual volume strictly from workbook or explicit assumption."""
    cfg = assumptions or OptimizationAssumptions()

    wb_rate, wb_source = _extract_workbook_cost_rate(profile)
    if override_cost_rate is not None:
        rate = float(override_cost_rate)
        rate_src = "assumption"
    elif cfg.cost_rate_per_hour is not None:
        rate = float(cfg.cost_rate_per_hour)
        rate_src = "assumption"
    elif wb_rate is not None and wb_source is not None:
        rate = wb_rate
        rate_src = wb_source
    else:
        rate = DEFAULT_COST_RATE_PER_HOUR
        rate_src = "assumption"

    est_annual, span_days = _estimate_annual_cases(traces)
    if override_cases_per_year is not None:
        cpy = int(override_cases_per_year)
        cpy_src = "assumption"
    elif cfg.cases_per_year is not None:
        cpy = int(cfg.cases_per_year)
        cpy_src = "assumption"
    else:
        cpy = max(est_annual, 1) if traces else 0
        cpy_src = "assumption"

    ep_type = "observed fact" if (rate_src.startswith("workbook:") and cpy_src.startswith("workbook:")) else "assumption"
    note = (
        f"Cost projection applies cost_rate_per_hour={rate:.2f} (source='{rate_src}') across "
        f"cases_per_year={cpy} (source='{cpy_src}'; observed_span_days={span_days:.1f})."
    )
    return EffectiveCostAssumptions(
        cost_rate_per_hour=rate,
        cost_rate_source=rate_src,
        cases_per_year=cpy,
        cases_per_year_source=cpy_src,
        observed_span_days=span_days,
        note=note,
        epistemic_type=ep_type,
    )


def _known_vocab(
    traces: list[CaseTrace], profile: DomainProfile
) -> tuple[set[str], set[tuple[str, str]]]:
    """Collect observed/SOP activity norms and transition edge norms."""
    acts: set[str] = set()
    edges: set[tuple[str, str]] = set()
    if profile.standard_paths:
        for rt in profile.standard_paths:
            steps = [s.activity for s in rt.steps]
            for i, a in enumerate(steps):
                acts.add(_norm(a))
                if i > 0:
                    edges.add((_norm(steps[i - 1]), _norm(a)))
    if profile.authorized_alternatives:
        for alt in profile.authorized_alternatives:
            steps = [s.activity for s in alt.steps]
            for i, a in enumerate(steps):
                acts.add(_norm(a))
                if i > 0:
                    edges.add((_norm(steps[i - 1]), _norm(a)))
    for tr in traces:
        for a in tr.ordered_path:
            acts.add(_norm(a))
        for w in tr.waits:
            edges.add((_norm(w.from_activity) if w.from_activity else "__opened__", _norm(w.to_activity)))
    return acts, edges


def _distribution_stats_and_ci(
    before_vals: list[float],
    after_vals: list[float],
    *,
    seed: int,
    n_bootstrap: int,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    """Compute exact before/after quantiles and deterministic seeded percentile bootstrap CIs."""
    n = len(before_vals)
    before_arr = np.asarray(before_vals, dtype=np.float64)
    after_arr = np.asarray(after_vals, dtype=np.float64)
    delta_arr = before_arr - after_arr

    b_mean = float(np.mean(before_arr))
    b_med = float(np.quantile(before_arr, 0.50, method="linear"))
    b_p90 = float(np.quantile(before_arr, 0.90, method="linear"))

    a_mean = float(np.mean(after_arr))
    a_med = float(np.quantile(after_arr, 0.50, method="linear"))
    a_p90 = float(np.quantile(after_arr, 0.90, method="linear"))

    d_mean = float(np.mean(delta_arr))
    d_med = b_med - a_med
    d_p90 = b_p90 - a_p90

    rng = np.random.default_rng(seed)
    idx_mat = rng.integers(0, n, size=(n_bootstrap, n))
    boot_b = before_arr[idx_mat]
    boot_a = after_arr[idx_mat]
    boot_d = boot_b - boot_a

    boot_a_mean = boot_a.mean(axis=1)
    boot_a_med = np.quantile(boot_a, 0.50, axis=1, method="linear")
    boot_a_p90 = np.quantile(boot_a, 0.90, axis=1, method="linear")

    boot_d_mean = boot_d.mean(axis=1)
    boot_d_med = np.quantile(boot_b, 0.50, axis=1, method="linear") - boot_a_med
    boot_d_p90 = np.quantile(boot_b, 0.90, axis=1, method="linear") - boot_a_p90

    def _ci(arr: np.ndarray) -> list[float]:
        lo, hi = np.quantile(arr, [0.025, 0.975], method="linear")
        return [float(lo), float(hi)]

    before_summary = {
        "n": n,
        "mean_minutes": b_mean,
        "median_minutes": b_med,
        "p90_minutes": b_p90,
        "epistemic_type": "computed statistic",
    }
    after_summary = {
        "n": n,
        "mean_minutes": a_mean,
        "median_minutes": a_med,
        "p90_minutes": a_p90,
        "mean_ci_95": _ci(boot_a_mean),
        "median_ci_95": _ci(boot_a_med),
        "p90_ci_95": _ci(boot_a_p90),
        "epistemic_type": "computed statistic",
    }
    delta_summary = {
        "n": n,
        "mean_saved_minutes": d_mean,
        "median_saved_minutes": d_med,
        "p90_saved_minutes": d_p90,
        "mean_saved_ci_95": _ci(boot_d_mean),
        "median_saved_ci_95": _ci(boot_d_med),
        "p90_saved_ci_95": _ci(boot_d_p90),
        "bootstrap_iterations": n_bootstrap,
        "bootstrap_seed": seed,
        "epistemic_type": "computed statistic",
    }
    return before_summary, after_summary, delta_summary


def simulate_intervention(
    traces: list[CaseTrace],
    profile: DomainProfile,
    baseline: BaselineStats,
    spec: SimulationSpec,
    *,
    assumptions: OptimizationAssumptions | None = None,
) -> dict[str, Any]:
    """Replay complete real cases under an intervention and quantify before/after distributions."""
    cfg = assumptions or OptimizationAssumptions()
    if not (0.0 <= spec.wait_speedup_pct <= 100.0):
        raise ValueError(f"wait_speedup_pct must be between 0 and 100; got {spec.wait_speedup_pct}")
    if not (0.0 <= spec.processing_speedup_pct <= 100.0):
        raise ValueError(
            f"processing_speedup_pct must be between 0 and 100; got {spec.processing_speedup_pct}"
        )

    complete_traces = sorted(
        [t for t in traces if t.status == "complete"],
        key=lambda t: t.case_id,
    )
    incomplete_count = len(traces) - len(complete_traces)
    known_acts, known_edges = _known_vocab(traces, profile)

    if spec.target_type == "transition":
        if not spec.to_activity:
            raise ValueError("to_activity is required when target_type='transition'.")
        if spec.action not in {"scale", "cap_to_baseline_p50"}:
            raise ValueError(
                f"Action {spec.action!r} is only valid for activity targets; use 'scale' or 'cap_to_baseline_p50'."
            )
        if spec.processing_speedup_pct != 0.0:
            raise ValueError("processing_speedup_pct applies only when target_type='activity'.")
        from_norm = (
            "__opened__"
            if (spec.from_activity is None or _norm(spec.from_activity) in {"", "__opened__", "opened_at"})
            else _norm(spec.from_activity)
        )
        to_norm = _norm(spec.to_activity)
        if (from_norm, to_norm) not in known_edges:
            raise ValueError(
                f"Transition '{spec.from_activity or '__OPENED__'} -> {spec.to_activity}' does not exist in domain."
            )
    else:
        if not spec.activity:
            raise ValueError("activity is required when target_type='activity'.")
        act_norm = _norm(spec.activity)
        if act_norm not in known_acts:
            raise ValueError(f"Activity '{spec.activity}' does not exist in domain.")

    cost_info = determine_cost_assumptions(
        profile,
        traces,
        cfg,
        override_cost_rate=spec.cost_rate_per_hour,
        override_cases_per_year=spec.cases_per_year,
    )
    n_boot = spec.bootstrap_iterations if spec.bootstrap_iterations is not None else cfg.bootstrap_iterations
    seed = spec.random_seed if spec.random_seed is not None else cfg.random_seed
    if n_boot < 50:
        raise ValueError(f"bootstrap_iterations must be >= 50; got {n_boot}")

    cap_target_min: float | None = None
    if spec.target_type == "transition" and spec.action == "cap_to_baseline_p50":
        src_label = "__OPENED__" if from_norm == "__opened__" else spec.from_activity
        t_key = f"{src_label} -> {spec.to_activity}"
        base_stat = baseline.transition_waits.get(t_key) or baseline.global_transition_wait
        cap_target_min = float(base_stat.p50)

    if not complete_traces:
        zero_money = {
            "hours_saved_per_case": 0.0,
            "cost_saved_per_case": 0.0,
            "annual_hours_saved": 0.0,
            "annual_cost_savings": 0.0,
            "annual_cost_savings_ci_95": [0.0, 0.0],
            "epistemic_type": cost_info.epistemic_type,
            "note": f"insufficient evidence: 0 completed cases available under {cost_info.note}",
        }
        empty_before = {
            "n": 0,
            "mean_minutes": 0.0,
            "median_minutes": 0.0,
            "p90_minutes": 0.0,
            "epistemic_type": "computed statistic",
        }
        empty_after = {
            **empty_before,
            "mean_ci_95": [0.0, 0.0],
            "median_ci_95": [0.0, 0.0],
            "p90_ci_95": [0.0, 0.0],
        }
        empty_delta = {
            "n": 0,
            "mean_saved_minutes": 0.0,
            "median_saved_minutes": 0.0,
            "p90_saved_minutes": 0.0,
            "mean_saved_ci_95": [0.0, 0.0],
            "median_saved_ci_95": [0.0, 0.0],
            "p90_saved_ci_95": [0.0, 0.0],
            "bootstrap_iterations": n_boot,
            "bootstrap_seed": seed,
            "epistemic_type": "computed statistic",
        }
        return {
            "spec": asdict(spec),
            "n_evaluated_complete_cases": 0,
            "n_incomplete_excluded": incomplete_count,
            "n_affected_cases": 0,
            "cap_target_minutes": cap_target_min,
            "before": empty_before,
            "after": empty_after,
            "delta": empty_delta,
            "money_saved": zero_money,
            "cost_assumptions": asdict(cost_info),
            "compliance_warnings": [],
            "affected_cases_sample": [],
            "supporting_event_ids": [],
            "insufficient_evidence": True,
            "evidence_note": (
                f"insufficient evidence: 0 completed cases in cohort "
                f"(excluded {incomplete_count} open cases)."
            ),
            "epistemic_type": "computed statistic",
            "caveat": (
                f"insufficient evidence: 0 completed cases out of n={len(traces)} total cases; "
                "replay deltas require completed traces."
            ),
        }

    wait_factor = 1.0 - (spec.wait_speedup_pct / 100.0)
    proc_factor = 1.0 - (spec.processing_speedup_pct / 100.0)

    before_vals: list[float] = []
    after_vals: list[float] = []
    affected_cases: list[dict[str, Any]] = []
    supporting_eids: list[str] = []

    for tr in complete_traces:
        before_el = float(tr.elapsed_minutes)
        case_delta = 0.0
        case_eids: list[str] = []
        case_touched = False

        if spec.target_type == "transition":
            is_init = from_norm == "__opened__"
            for w in tr.waits:
                w_match = (
                    (w.from_activity is None if is_init else _norm(w.from_activity) == from_norm)
                    and _norm(w.to_activity) == to_norm
                )
                if not w_match:
                    continue
                if spec.action == "cap_to_baseline_p50":
                    assert cap_target_min is not None
                    if w.minutes > cap_target_min:
                        reduction = w.minutes - cap_target_min
                        case_delta += reduction
                        case_touched = True
                        case_eids.extend(w.event_ids)
                else:
                    reduction = w.minutes * (1.0 - wait_factor)
                    case_delta += reduction
                    if wait_factor < 1.0 or w.minutes != 0.0:
                        case_touched = True
                    case_eids.extend(w.event_ids)
        else:
            assert spec.activity is not None
            act_norm = _norm(spec.activity)
            if spec.action == "scale":
                for w in tr.waits:
                    if _norm(w.to_activity) == act_norm:
                        case_delta += w.minutes * (1.0 - wait_factor)
                        if wait_factor < 1.0:
                            case_touched = True
                            case_eids.extend(w.event_ids)
                for p in tr.processing:
                    if _norm(p.activity) == act_norm:
                        case_delta += p.minutes * (1.0 - proc_factor)
                        if proc_factor < 1.0:
                            case_touched = True
                            case_eids.extend(p.event_ids)
            else:
                # remove_step (all occurrences) or remove_rework_only (occurrence >= 2)
                step_eids, proc_matched, incoming_waits, init_wait = _align_trace_steps(tr)
                occ = 0
                for idx, step_act in enumerate(tr.ordered_path):
                    if _norm(step_act) != act_norm:
                        continue
                    occ += 1
                    if spec.action == "remove_rework_only" and occ < 2:
                        continue
                    case_touched = True
                    proc = proc_matched[idx]
                    wait_in = init_wait if idx == 0 else incoming_waits[idx]
                    if proc is not None:
                        case_delta += proc.minutes
                    if wait_in is not None:
                        case_delta += wait_in.minutes
                        case_eids.extend(wait_in.event_ids)
                    case_eids.extend(step_eids[idx])

        after_el = before_el - case_delta
        before_vals.append(before_el)
        after_vals.append(after_el)

        if case_touched and abs(case_delta) > 1e-12:
            dedup_ceids = _unique_preserve(case_eids)
            supporting_eids.extend(dedup_ceids)
            affected_cases.append(
                {
                    "case_id": tr.case_id,
                    "before_minutes": before_el,
                    "after_minutes": after_el,
                    "saved_minutes": case_delta,
                    "event_ids": dedup_ceids,
                }
            )

    before_summary, after_summary, delta_summary = _distribution_stats_and_ci(
        before_vals,
        after_vals,
        seed=seed,
        n_bootstrap=n_boot,
    )

    # Compliance warnings whenever remove_step targets a mandatory control.
    compliance_warnings: list[dict[str, Any]] = []
    if spec.target_type == "activity" and spec.action == "remove_step" and profile.mandatory_controls:
        target_norm = _norm(spec.activity)
        for mc in profile.mandatory_controls:
            if _norm(mc.activity) == target_norm:
                compliance_warnings.append(
                    {
                        "code": "MANDATORY_CONTROL_REMOVED",
                        "severity": "high",
                        "activity": mc.activity,
                        "control": mc.control,
                        "cell_refs": [occ.cell_ref for occ in mc.occurrences],
                        "n_affected_cases": len(affected_cases),
                        "message": (
                            f"Compliance warning: removing mandatory control '{mc.activity}' "
                            f"(control={mc.control}) violates workbook SOP controls; timing reduction "
                            f"is associated with omitting an obligatory governance gate."
                        ),
                    }
                )

    mean_saved = delta_summary["mean_saved_minutes"]
    mean_ci = delta_summary["mean_saved_ci_95"]
    hrs_per_case = mean_saved / 60.0
    cost_per_case = hrs_per_case * cost_info.cost_rate_per_hour
    annual_hours = hrs_per_case * cost_info.cases_per_year
    annual_cost = annual_hours * cost_info.cost_rate_per_hour
    annual_cost_ci = [
        (lo / 60.0) * cost_info.cases_per_year * cost_info.cost_rate_per_hour for lo in mean_ci
    ]

    money_saved = {
        "hours_saved_per_case": hrs_per_case,
        "cost_saved_per_case": cost_per_case,
        "annual_hours_saved": annual_hours,
        "annual_cost_savings": annual_cost,
        "annual_cost_savings_ci_95": annual_cost_ci,
        "epistemic_type": cost_info.epistemic_type,
        "note": (
            f"Projected savings are associated with replay delta under {cost_info.note}"
        ),
    }

    affected_cases.sort(key=lambda r: (-r["saved_minutes"], r["case_id"]))
    sim_insuff = len(complete_traces) < cfg.min_samples or len(affected_cases) < cfg.min_samples
    sim_ev_note = (
        f"insufficient evidence: evaluated={len(complete_traces)} complete, affected={len(affected_cases)} below min={cfg.min_samples}"
        if sim_insuff
        else f"Evaluated across n={len(complete_traces)} complete cases (n={len(affected_cases)} affected)"
    )
    return {
        "spec": asdict(spec),
        "n_evaluated_complete_cases": len(complete_traces),
        "n_incomplete_excluded": incomplete_count,
        "n_affected_cases": len(affected_cases),
        "cap_target_minutes": cap_target_min,
        "before": before_summary,
        "after": after_summary,
        "delta": delta_summary,
        "money_saved": money_saved,
        "cost_assumptions": asdict(cost_info),
        "compliance_warnings": compliance_warnings,
        "affected_cases_sample": affected_cases[:10],
        "supporting_event_ids": _unique_preserve(supporting_eids),
        "insufficient_evidence": sim_insuff,
        "evidence_note": sim_ev_note,
        "epistemic_type": "computed statistic",
        "caveat": (
            f"Deterministic replay over n={len(complete_traces)} completed cases "
            f"(excluded {incomplete_count} open cases per Policies!P4). "
            + (f"{sim_ev_note}. " if sim_insuff else "")
            + "Observed wait/processing adjustments are associated with projected shifts assuming "
            "upstream/downstream steps remain unchanged."
        ),
    }


def generate_recommendations(
    traces: list[CaseTrace],
    conformances: list[CaseConformance],
    analytics: ProcessAnalytics,
    baseline: BaselineStats,
    profile: DomainProfile,
    *,
    assumptions: OptimizationAssumptions | None = None,
) -> dict[str, Any]:
    """Synthesize and rank evidence-based candidate actions across four operational levers."""
    cfg = assumptions or OptimizationAssumptions()
    cost_info = determine_cost_assumptions(profile, traces, cfg)
    complete_traces = [t for t in traces if t.status == "complete"]
    n_comp = len(complete_traces)
    mand_norm_set = {_norm(m.activity) for m in (profile.mandatory_controls or [])}
    term_norm_set = {_norm(a) for a in (profile.terminal_activities or [])}

    def _confidence_from_n(n_aff: int) -> str:
        if n_aff >= 20:
            return "high"
        if n_aff >= 8:
            return "medium"
        return "low"

    candidates: list[dict[str, Any]] = []

    # 1. Cut wait at top bottlenecks (cap waits above baseline p50 down to baseline p50)
    for b in analytics.bottlenecks[:2]:
        spec = SimulationSpec(
            action="cap_to_baseline_p50",
            target_type="transition",
            from_activity=b.from_activity,
            to_activity=b.to_activity,
        )
        sim = simulate_intervention(traces, profile, baseline, spec, assumptions=cfg)
        n_aff = sim["n_affected_cases"]
        if n_aff > 0 and sim["delta"]["mean_saved_minutes"] > 0:
            candidates.append(
                {
                    "action_id": f"bottleneck_{_norm(b.from_activity)}_{_norm(b.to_activity)}",
                    "category": "cut_bottleneck_wait",
                    "title": f"Reduce queue tail on '{b.from_activity} -> {b.to_activity}' to baseline median",
                    "target": {
                        "type": "transition",
                        "from_activity": b.from_activity,
                        "to_activity": b.to_activity,
                    },
                    "simulation_spec": asdict(spec),
                    "projected_benefit": {
                        "mean_saved_minutes_per_case": sim["delta"]["mean_saved_minutes"],
                        "mean_saved_ci_95": sim["delta"]["mean_saved_ci_95"],
                        "median_saved_minutes": sim["delta"]["median_saved_minutes"],
                        "p90_saved_minutes": sim["delta"]["p90_saved_minutes"],
                        "annual_hours_saved": sim["money_saved"]["annual_hours_saved"],
                        "annual_cost_savings": sim["money_saved"]["annual_cost_savings"],
                        "annual_cost_savings_ci_95": sim["money_saved"]["annual_cost_savings_ci_95"],
                        "compliance_recovery_cases": 0,
                    },
                    "evidence": {
                        "sample_size_n": n_aff,
                        "evaluated_complete_n": n_comp,
                        "transition_frequency": b.frequency,
                        "total_delay_minutes": b.total_delay_minutes,
                        "example_case_ids": [r["case_id"] for r in sim["affected_cases_sample"][:5]],
                        "event_ids": sim["supporting_event_ids"][:50],
                    },
                    "confidence": _confidence_from_n(n_aff),
                    "epistemic_type": "computed statistic",
                    "summary": (
                        f"Queue waits above baseline median ({sim['cap_target_minutes']:.1f} min) on "
                        f"'{b.from_activity} -> {b.to_activity}' (n={n_aff} complete cases) are associated "
                        f"with {sim['delta']['mean_saved_minutes']:.1f} min/case mean turnaround excess."
                    ),
                    "caveat": (
                        "Wait tail reduction assumes queuing delays reflect dispatch capacity/batching "
                        "and not downstream external SLA holds; observed across n="
                        f"{n_aff} complete cases."
                    ),
                }
            )

    # 2. Remove avoidable rework sources (top repeated activities)
    rework_sorted = sorted(
        analytics.rework.per_activity_repeat_counts.items(),
        key=lambda kv: (-kv[1], kv[0]),
    )
    for act, rep_cnt in rework_sorted[:2]:
        spec = SimulationSpec(
            action="remove_rework_only",
            target_type="activity",
            activity=act,
        )
        sim = simulate_intervention(traces, profile, baseline, spec, assumptions=cfg)
        n_aff = sim["n_affected_cases"]
        if n_aff > 0 and sim["delta"]["mean_saved_minutes"] > 0:
            candidates.append(
                {
                    "action_id": f"rework_{_norm(act)}",
                    "category": "remove_avoidable_rework",
                    "title": f"Eliminate repeated executions of '{act}'",
                    "target": {"type": "activity", "activity": act},
                    "simulation_spec": asdict(spec),
                    "projected_benefit": {
                        "mean_saved_minutes_per_case": sim["delta"]["mean_saved_minutes"],
                        "mean_saved_ci_95": sim["delta"]["mean_saved_ci_95"],
                        "median_saved_minutes": sim["delta"]["median_saved_minutes"],
                        "p90_saved_minutes": sim["delta"]["p90_saved_minutes"],
                        "annual_hours_saved": sim["money_saved"]["annual_hours_saved"],
                        "annual_cost_savings": sim["money_saved"]["annual_cost_savings"],
                        "annual_cost_savings_ci_95": sim["money_saved"]["annual_cost_savings_ci_95"],
                        "compliance_recovery_cases": 0,
                    },
                    "evidence": {
                        "sample_size_n": n_aff,
                        "evaluated_complete_n": n_comp,
                        "repeat_executions": rep_cnt,
                        "example_case_ids": [r["case_id"] for r in sim["affected_cases_sample"][:5]],
                        "event_ids": sim["supporting_event_ids"][:50],
                    },
                    "confidence": _confidence_from_n(n_aff),
                    "epistemic_type": "computed statistic",
                    "summary": (
                        f"Repeated executions of '{act}' ({rep_cnt} extra occurrences across n={n_aff} "
                        f"complete cases) are associated with {sim['delta']['mean_saved_minutes']:.1f} min/case "
                        "rework overhead."
                    ),
                    "caveat": (
                        "Some repeated executions may stem from legitimate defect discovery; removing "
                        "avoidable loops requires root-cause quality gating at upstream steps."
                    ),
                }
            )

    # 3. Automate a high-effort non-mandatory processing step
    proc_cands = sorted(
        [
            n
            for n in analytics.dfg_nodes
            if n.total_processing_minutes > 0 and _norm(n.activity) not in term_norm_set
        ],
        key=lambda n: (
            1 if _norm(n.activity) in mand_norm_set else 0,
            -n.total_processing_minutes,
            n.activity,
        ),
    )
    if proc_cands:
        top_node = proc_cands[0]
        spec = SimulationSpec(
            action="scale",
            target_type="activity",
            activity=top_node.activity,
            wait_speedup_pct=0.0,
            processing_speedup_pct=cfg.automation_speedup_pct,
        )
        sim = simulate_intervention(traces, profile, baseline, spec, assumptions=cfg)
        n_aff = sim["n_affected_cases"]
        if n_aff > 0 and sim["delta"]["mean_saved_minutes"] > 0:
            is_mand = _norm(top_node.activity) in mand_norm_set
            candidates.append(
                {
                    "action_id": f"automate_{_norm(top_node.activity)}",
                    "category": "automate_step",
                    "title": f"Automate / streamline '{top_node.activity}' processing ({cfg.automation_speedup_pct:.0f}% assumed reduction)",
                    "target": {"type": "activity", "activity": top_node.activity},
                    "simulation_spec": asdict(spec),
                    "projected_benefit": {
                        "mean_saved_minutes_per_case": sim["delta"]["mean_saved_minutes"],
                        "mean_saved_ci_95": sim["delta"]["mean_saved_ci_95"],
                        "median_saved_minutes": sim["delta"]["median_saved_minutes"],
                        "p90_saved_minutes": sim["delta"]["p90_saved_minutes"],
                        "annual_hours_saved": sim["money_saved"]["annual_hours_saved"],
                        "annual_cost_savings": sim["money_saved"]["annual_cost_savings"],
                        "annual_cost_savings_ci_95": sim["money_saved"]["annual_cost_savings_ci_95"],
                        "compliance_recovery_cases": 0,
                    },
                    "evidence": {
                        "sample_size_n": n_aff,
                        "evaluated_complete_n": n_comp,
                        "total_processing_minutes": top_node.total_processing_minutes,
                        "example_case_ids": [r["case_id"] for r in sim["affected_cases_sample"][:5]],
                        "event_ids": sim["supporting_event_ids"][:50],
                    },
                    "confidence": _confidence_from_n(n_aff),
                    "epistemic_type": "assumption",
                    "summary": (
                        f"Scaling processing time on '{top_node.activity}' by "
                        f"{cfg.automation_speedup_pct:.0f}% (assumption; n={n_aff} complete cases) "
                        f"is associated with {sim['delta']['mean_saved_minutes']:.1f} min/case turnaround reduction."
                    ),
                    "caveat": (
                        f"Uses editable assumption automation_speedup_pct={cfg.automation_speedup_pct:.0f}%; "
                        + (
                            "step is a mandatory control so automation must preserve audit evidence."
                            if is_mand
                            else "implementation effort and edge-case exception handling are not modeled."
                        )
                    ),
                }
            )

    # 4. Enforce skipped mandatory controls
    conf_by_cid = {c.case_id: c for c in conformances}
    skipped_by_ctrl: dict[str, list[CaseTrace]] = {}
    skipped_eids: dict[str, list[str]] = {}
    for tr in complete_traces:
        c = conf_by_cid.get(tr.case_id)
        if c is None:
            continue
        for f in c.findings:
            if f.finding_type == "SKIPPED_MANDATORY_CONTROL":
                ctrl_name = f.expected.split(" (control=", 1)[0]
                skipped_by_ctrl.setdefault(ctrl_name, []).append(tr)
                skipped_eids.setdefault(ctrl_name, []).extend(f.event_ids)

    for ctrl_name in sorted(skipped_by_ctrl.keys()):
        skip_traces = skipped_by_ctrl[ctrl_name]
        n_skip = len(skip_traces)
        skip_cids = {t.case_id for t in skip_traces}
        with_ctrl_traces = [
            t for t in complete_traces if t.case_id not in skip_cids and ctrl_name in t.ordered_path
        ]
        n_with = len(with_ctrl_traces)
        skip_mean = float(pd.Series([t.elapsed_minutes for t in skip_traces], dtype="float64").mean())
        with_mean = (
            float(pd.Series([t.elapsed_minutes for t in with_ctrl_traces], dtype="float64").mean())
            if with_ctrl_traces
            else skip_mean
        )
        ctrl_proc_vals = [
            p.minutes for t in with_ctrl_traces for p in t.processing if _norm(p.activity) == _norm(ctrl_name)
        ]
        avg_ctrl_proc = (
            float(pd.Series(ctrl_proc_vals, dtype="float64").mean()) if ctrl_proc_vals else 0.0
        )

        candidates.append(
            {
                "action_id": f"enforce_control_{_norm(ctrl_name)}",
                "category": "enforce_skipped_control",
                "title": f"Enforce skipped mandatory control '{ctrl_name}'",
                "target": {"type": "activity", "activity": ctrl_name},
                "simulation_spec": None,
                "projected_benefit": {
                    "mean_saved_minutes_per_case": 0.0,
                    "mean_saved_ci_95": [0.0, 0.0],
                    "median_saved_minutes": 0.0,
                    "p90_saved_minutes": 0.0,
                    "annual_hours_saved": 0.0,
                    "annual_cost_savings": 0.0,
                    "annual_cost_savings_ci_95": [0.0, 0.0],
                    "compliance_recovery_cases": n_skip,
                    "compliance_rate_gain_pct": (100.0 * n_skip / n_comp) if n_comp > 0 else 0.0,
                },
                "evidence": {
                    "sample_size_n": n_skip,
                    "evaluated_complete_n": n_comp,
                    "comparison_compliant_n": n_with,
                    "skipped_mean_elapsed_minutes": skip_mean,
                    "compliant_mean_elapsed_minutes": with_mean,
                    "control_mean_processing_minutes": avg_ctrl_proc,
                    "example_case_ids": sorted(skip_cids)[:5],
                    "event_ids": _unique_preserve(skipped_eids[ctrl_name])[:50],
                },
                "confidence": _confidence_from_n(n_skip),
                "epistemic_type": "observed fact",
                "summary": (
                    f"Mandatory control '{ctrl_name}' was omitted in n={n_skip} complete cases "
                    f"(mean elapsed {skip_mean:.1f} min vs {with_mean:.1f} min across n={n_with} cases "
                    "executing it); omitting it is associated with non-compliant execution, and "
                    f"restoring it adds roughly {avg_ctrl_proc:.1f} min active control time while eliminating "
                    "policy breaches."
                ),
                "caveat": (
                    "Enforcing mandatory governance controls restores compliance across harmful cases "
                    "rather than reducing cycle time; downstream defect prevention value is unquantified "
                    "without defect-cost logs."
                ),
            }
        )

    if not candidates:
        fallback_act = (
            profile.standard_paths[0].steps[0].activity
            if profile.standard_paths and profile.standard_paths[0].steps
            else None
        )
        fallback_eids = _unique_preserve([eid for tr in traces for eid in tr.event_ids])[:50]
        candidates.append(
            {
                "action_id": "insufficient_evidence_summary",
                "category": "insufficient_evidence",
                "title": "Insufficient evidence for structural remediation",
                "target": {"type": "domain", "activity": fallback_act},
                "simulation_spec": None,
                "projected_benefit": {
                    "mean_saved_minutes_per_case": 0.0,
                    "mean_saved_ci_95": [0.0, 0.0],
                    "median_saved_minutes": 0.0,
                    "p90_saved_minutes": 0.0,
                    "annual_hours_saved": 0.0,
                    "annual_cost_savings": 0.0,
                    "annual_cost_savings_ci_95": [0.0, 0.0],
                    "compliance_recovery_cases": 0,
                },
                "evidence": {
                    "sample_size_n": n_comp,
                    "evaluated_complete_n": n_comp,
                    "example_case_ids": [tr.case_id for tr in traces[:5]],
                    "event_ids": fallback_eids,
                },
                "confidence": "low",
                "insufficient_evidence": True,
                "evidence_note": (
                    f"insufficient evidence: n={n_comp} completed cases (total n={len(traces)}) "
                    f"yielded no remediable gaps exceeding min={cfg.min_samples}"
                ),
                "epistemic_type": "observed fact",
                "summary": (
                    f"insufficient evidence to rank optimization interventions "
                    f"(evaluated n={n_comp} complete / n={len(traces)} total cases against frozen baseline)."
                ),
                "caveat": (
                    "Collect additional completed cases before prioritizing process interventions."
                ),
            }
        )

    for item in candidates:
        n_eff = int(item.get("evidence", {}).get("sample_size_n", 0))
        if "insufficient_evidence" not in item:
            item["insufficient_evidence"] = n_eff < cfg.min_samples or n_comp < cfg.min_samples
        if "evidence_note" not in item:
            item["evidence_note"] = (
                f"insufficient evidence: sample n={n_eff} (complete n={n_comp}) below min={cfg.min_samples}"
                if item["insufficient_evidence"]
                else f"Evidence supported across n={n_eff} affected cases"
            )

    # Sort deterministically: time/cost savings actions ranked by annual_cost_savings desc,
    # followed by mandatory compliance restorations sorted by recovery count desc.
    candidates.sort(
        key=lambda c: (
            0 if c["projected_benefit"]["annual_cost_savings"] > 0 else 1,
            -c["projected_benefit"]["annual_cost_savings"],
            -c["projected_benefit"]["compliance_recovery_cases"],
            -c["evidence"]["sample_size_n"],
            c["action_id"],
        )
    )
    ranked: list[dict[str, Any]] = []
    for idx, item in enumerate(candidates, start=1):
        ranked.append({"rank": idx, **item})

    rec_insuff = n_comp < cfg.min_samples or all(bool(r.get("insufficient_evidence")) for r in ranked)
    return {
        "ranking_rule": (
            "Quantified time/cost savings actions ordered descending by annual_cost_savings, "
            "followed by mandatory control compliance restorations ordered descending by recovery_cases."
        ),
        "cost_assumptions": asdict(cost_info),
        "recommendations": ranked,
        "insufficient_evidence": rec_insuff,
        "evidence_note": (
            f"insufficient evidence: complete cohort n={n_comp} below min={cfg.min_samples}"
            if n_comp < cfg.min_samples
            else (
                "insufficient evidence across candidate actions in cohort"
                if rec_insuff
                else f"Synthesized across n={n_comp} complete cases"
            )
        ),
        "epistemic_type": "computed statistic",
    }

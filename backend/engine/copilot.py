"""Pure-pandas process copilot engine that routes intents to existing engine views and never invents math (zero I/O)."""

from __future__ import annotations

from collections import Counter
from dataclasses import asdict
import re
from typing import Any, Callable

import pandas as pd

from engine.analytics import ProcessAnalytics
from engine.conformance import BaselineStats, CaseConformance
from engine.optimize import (
    OptimizationAssumptions,
    SimulationSpec,
    generate_recommendations,
    simulate_intervention,
)
from engine.reconstruct import CaseTrace
from engine.views import (
    ViewAssumptions,
    compute_case_detail_view,
    compute_deviations_view,
    compute_kpis_view,
    query_cases_view,
)
from profile import DomainProfile

ALLOWED_COPILOT_TOOLS: tuple[str, ...] = (
    "kpis",
    "bottlenecks",
    "deviations",
    "variants",
    "recommendations",
    "simulate",
    "case_detail",
    "sop_candidates",
)

_NUMBER_TOKEN_RE = re.compile(r"(?<![A-Za-z_])(-?\d[\d,]*(?:\.\d+)?)%?")
_CASE_ID_SHAPE_RE = re.compile(r"\b([A-Za-z]{1,6}[-_]?\d{2,6}|\d{3,8})\b")


def _norm(value: Any) -> str:
    """Normalize arbitrary labels for case-insensitive lookup."""
    if value is None:
        return ""
    return " ".join(str(value).strip().split()).casefold()


def _fmt_min(value: float | None) -> str:
    """Format a duration in minutes concisely without hiding numeric trace."""
    if value is None:
        return "N/A"
    return f"{value:.1f} min"


def _fmt_pct(ratio: float | None) -> str:
    """Format a 0..1 ratio cleanly as percentage."""
    if ratio is None:
        return "N/A"
    return f"{ratio * 100.0:.1f}%"


def _unique_preserve(items: list[str]) -> list[str]:
    """Deduplicate non-empty strings deterministically while preserving order."""
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        s = str(item).strip()
        if s and s not in seen:
            seen.add(s)
            out.append(s)
    return out


def _match_known_activity(question: str, known_activities: list[str]) -> str | None:
    """Find the longest domain activity mentioned in the question."""
    q_norm = _norm(question)
    if not q_norm:
        return None
    for act in sorted(known_activities, key=lambda a: (-len(a), a)):
        if _norm(act) in q_norm:
            return act
    return None


def _match_case_id(question: str, traces: list[CaseTrace]) -> str | None:
    """Match an explicit case ID reference cleanly against real domain traces."""
    trace_by_norm = {_norm(t.case_id): t.case_id for t in traces}
    explicit = re.search(r"\bcase(?:\s+id)?\s*[:#]?\s*([A-Za-z0-9_-]+)", question, re.IGNORECASE)
    if explicit:
        cand = explicit.group(1).strip()
        return trace_by_norm.get(_norm(cand), cand)
    for tok in re.findall(r"[A-Za-z0-9_-]+", question):
        if _norm(tok) in trace_by_norm:
            return trace_by_norm[_norm(tok)]
    return None


def _extract_speedup_pct(question: str, default_pct: float) -> tuple[float, bool]:
    """Return (pct, is_user_specified) parsed cleanly from e.g. 'by 40%'."""
    m = re.search(r"(\d+(?:\.\d+)?)\s*%", question)
    if m:
        val = float(m.group(1))
        if 0.0 <= val <= 100.0:
            return val, True
    return float(default_pct), False


def route_copilot_intent(
    question: str,
    *,
    traces: list[CaseTrace],
    known_activities: list[str],
    default_automation_pct: float,
) -> dict[str, Any]:
    """Deterministically route user question to existing engine tool set and parameters."""
    q = question.strip()
    q_low = _norm(q)

    matched_case = _match_case_id(q, traces)
    if matched_case and ("case" in q_low or matched_case in q or any(_norm(t.case_id) == _norm(matched_case) for t in traces)):
        return {
            "intent": "case_lookup",
            "tools": ["case_detail"],
            "case_id": matched_case,
            "target_activity": None,
            "sim_mode": None,
            "speedup_pct": None,
            "speedup_from_question": False,
        }

    is_what_if = any(
        kw in q_low
        for kw in ("what if", "what-if", "automate", "simulate", "speed up", "reduce ", "remove ", "eliminate ")
    )
    if is_what_if:
        target_act = _match_known_activity(q, known_activities)
        speedup_pct, from_q = _extract_speedup_pct(q, default_automation_pct)
        if "remove" in q_low or "skip " in q_low or "drop " in q_low:
            sim_mode = "remove_step"
        elif "wait" in q_low or "queue" in q_low:
            sim_mode = "scale_wait"
        else:
            sim_mode = "scale_processing"
        return {
            "intent": "what_if_simulation",
            "tools": ["simulate", "kpis"],
            "case_id": None,
            "target_activity": target_act,
            "sim_mode": sim_mode,
            "speedup_pct": speedup_pct,
            "speedup_from_question": from_q,
        }

    if ("skip" in q_low or "bypass" in q_low or "omit" in q_low or "who " in q_low) and (
        "control" in q_low or "skip" in q_low or "bypass" in q_low or "compliance" in q_low
    ):
        return {
            "intent": "control_skips",
            "tools": ["deviations", "kpis"],
            "case_id": None,
            "target_activity": _match_known_activity(q, known_activities),
            "sim_mode": None,
            "speedup_pct": None,
            "speedup_from_question": False,
        }

    if ("cycle time" in q_low or "turnaround" in q_low or "slow" in q_low or "taking long" in q_low or "high" in q_low) and (
        "why" in q_low or "driver" in q_low or "reason" in q_low or "high" in q_low or "slow" in q_low
    ):
        return {
            "intent": "cycle_time_drivers",
            "tools": ["kpis", "bottlenecks", "deviations"],
            "case_id": None,
            "target_activity": _match_known_activity(q, known_activities),
            "sim_mode": None,
            "speedup_pct": None,
            "speedup_from_question": False,
        }

    if any(kw in q_low for kw in ("bottleneck", "wait", "queue", "delay", "handoff", "workload", "resource", "actor", "who")):
        return {
            "intent": "bottlenecks_and_resources",
            "tools": ["bottlenecks", "kpis"],
            "case_id": None,
            "target_activity": _match_known_activity(q, known_activities),
            "sim_mode": None,
            "speedup_pct": None,
            "speedup_from_question": False,
        }

    if any(kw in q_low for kw in ("recommend", "priorit", "improve", "fix", "save", "optimi")):
        return {
            "intent": "recommendations",
            "tools": ["recommendations", "kpis"],
            "case_id": None,
            "target_activity": None,
            "sim_mode": None,
            "speedup_pct": None,
            "speedup_from_question": False,
        }

    if any(kw in q_low for kw in ("sop", "desire", "best practice", "shortcut", "promote", "adopt", "guardrail")):
        return {
            "intent": "sop_evolution",
            "tools": ["sop_candidates", "kpis"],
            "case_id": None,
            "target_activity": None,
            "sim_mode": None,
            "speedup_pct": None,
            "speedup_from_question": False,
        }

    if any(kw in q_low for kw in ("variant", "path", "rework", "deviat", "finding", "conformance")):
        return {
            "intent": "variants_and_deviations",
            "tools": ["variants", "deviations", "kpis"],
            "case_id": None,
            "target_activity": None,
            "sim_mode": None,
            "speedup_pct": None,
            "speedup_from_question": False,
        }

    return {
        "intent": "overview",
        "tools": ["kpis", "bottlenecks", "deviations"],
        "case_id": None,
        "target_activity": _match_known_activity(q, known_activities),
        "sim_mode": None,
        "speedup_pct": None,
        "speedup_from_question": False,
    }


def _compute_control_skip_attribution(
    traces: list[CaseTrace],
    conformances: list[CaseConformance],
    events_df: pd.DataFrame,
    case_attrs_map: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Summarize existing SKIPPED_MANDATORY_CONTROL findings with co-occurring actors and attributes."""
    skipped_rows = query_cases_view(
        traces,
        conformances,
        case_attrs_map,
        finding="SKIPPED_MANDATORY_CONTROL",
        sort_by="case_id",
        sort_dir="asc",
        page=1,
        page_size=200,
    )["items"]
    if not skipped_rows:
        return {
            "n_skipped_cases": 0,
            "by_control": [],
            "top_cooccurring_resources": [],
            "top_case_attributes": {},
            "example_case_ids": [],
            "event_ids": [],
        }

    skipped_cids = {r["case_id"] for r in skipped_rows}
    conf_by_cid = {c.case_id: c for c in conformances if c.case_id in skipped_cids}

    ctrl_counts: Counter[str] = Counter()
    ctrl_case_ids: dict[str, list[str]] = {}
    ctrl_event_ids: dict[str, list[str]] = {}
    for cid in sorted(skipped_cids):
        c = conf_by_cid.get(cid)
        if c is None:
            continue
        for f in c.findings:
            if f.finding_type == "SKIPPED_MANDATORY_CONTROL":
                ctrl_name = f.expected.split(" (control=", 1)[0]
                ctrl_counts[ctrl_name] += 1
                ctrl_case_ids.setdefault(ctrl_name, []).append(cid)
                ctrl_event_ids.setdefault(ctrl_name, []).extend(f.event_ids)

    by_control = [
        {
            "control_activity": ctrl,
            "case_count": int(cnt),
            "example_case_ids": _unique_preserve(ctrl_case_ids.get(ctrl, []))[:8],
            "event_ids": _unique_preserve(ctrl_event_ids.get(ctrl, []))[:20],
        }
        for ctrl, cnt in sorted(ctrl_counts.items(), key=lambda kv: (-kv[1], kv[0]))
    ]

    # Count unique skipped cases touched by each observed resource in events_df
    resource_case_sets: dict[str, set[str]] = {}
    if "resource" in events_df.columns and "case_id" in events_df.columns:
        sub = events_df[events_df["case_id"].astype(str).str.strip().isin(skipped_cids)]
        for row in sub[["case_id", "resource"]].dropna().itertuples(index=False):
            cid_str = str(row[0]).strip()
            res_str = str(row[1]).strip()
            if cid_str and res_str:
                resource_case_sets.setdefault(res_str, set()).add(cid_str)

    top_resources = [
        {
            "resource": res,
            "skipped_case_count": len(cids),
            "example_case_ids": sorted(cids)[:5],
        }
        for res, cids in sorted(
            resource_case_sets.items(),
            key=lambda kv: (-len(kv[1]), kv[0]),
        )[:6]
    ]

    # Dynamically aggregate non-empty case attribute distributions (without hardcoding keys)
    attr_counters: dict[str, Counter[str]] = {}
    for cid in sorted(skipped_cids):
        attrs = case_attrs_map.get(cid, {})
        for k, v in attrs.items():
            if k in {"opened_at", "start_ts", "end_ts", "status"} or v is None:
                continue
            attr_counters.setdefault(str(k), Counter())[str(v)] += 1

    top_attrs = {
        k: [{"value": val, "count": int(cnt)} for val, cnt in cntr.most_common(3)]
        for k, cntr in sorted(attr_counters.items())
        if len(cntr) >= 1
    }

    all_eids = _unique_preserve(
        [eid for r in skipped_rows for eid in r.get("event_ids", [])]
    )[:30]
    return {
        "n_skipped_cases": len(skipped_rows),
        "by_control": by_control,
        "top_cooccurring_resources": top_resources,
        "top_case_attributes": top_attrs,
        "example_case_ids": [r["case_id"] for r in skipped_rows[:8]],
        "event_ids": all_eids,
    }


def _collect_numbers_and_case_ids(
    obj: Any,
    *,
    numbers: set[float],
    case_ids: set[str],
    key_hint: str = "",
) -> None:
    """Recursively gather all numeric facts (plus formatted % / roundings) and case IDs."""
    if obj is None or isinstance(obj, bool):
        return
    if isinstance(obj, (int, float)):
        val = float(obj)
        numbers.add(val)
        for dp in (0, 1, 2):
            numbers.add(round(val, dp))
        if abs(val) <= 1.0 and any(
            tok in key_hint.lower() for tok in ("rate", "share", "pct", "ratio", "conformant", "deviating")
        ):
            pct = val * 100.0
            numbers.add(pct)
            for dp in (0, 1, 2):
                numbers.add(round(pct, dp))
        return
    if isinstance(obj, str):
        if "case_id" in key_hint.lower() or key_hint.lower().endswith("_ids"):
            case_ids.add(obj)
        for m in _NUMBER_TOKEN_RE.finditer(obj):
            raw_num = m.group(1).replace(",", "")
            try:
                fval = float(raw_num)
                numbers.add(fval)
                for dp in (0, 1, 2):
                    numbers.add(round(fval, dp))
            except ValueError:
                pass
        for cm in _CASE_ID_SHAPE_RE.finditer(obj):
            if "case" in key_hint.lower():
                case_ids.add(cm.group(1))
        return
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == "case_id" and isinstance(v, str):
                case_ids.add(v)
            _collect_numbers_and_case_ids(v, numbers=numbers, case_ids=case_ids, key_hint=str(k))
        return
    if isinstance(obj, (list, tuple)):
        for item in obj:
            _collect_numbers_and_case_ids(item, numbers=numbers, case_ids=case_ids, key_hint=key_hint)


def verify_llm_grounding(
    candidate_text: str,
    tool_outputs: dict[str, Any],
    known_case_ids: set[str],
) -> tuple[bool, list[str]]:
    """Verify every numeric literal and cited case ID in LLM text exists in engine outputs."""
    if not candidate_text or not candidate_text.strip():
        return False, ["empty LLM response"]

    allowed_nums: set[float] = set()
    allowed_case_ids: set[str] = set()
    _collect_numbers_and_case_ids(tool_outputs, numbers=allowed_nums, case_ids=allowed_case_ids)

    reasons: list[str] = []
    for m in _NUMBER_TOKEN_RE.finditer(candidate_text):
        token = m.group(1).replace(",", "")
        try:
            num = float(token)
        except ValueError:
            continue
        # Match exact, signed inverse (e.g. saved "-10.0m" vs "+10.0"), or 0.11 rounding tolerance
        if any(abs(num - a) <= 0.11 or abs((-num) - a) <= 0.11 for a in allowed_nums):
            continue
        reasons.append(f"ungrounded number {m.group(0)!r}")

    for m in _CASE_ID_SHAPE_RE.finditer(candidate_text):
        cid = m.group(1)
        if cid in known_case_ids and cid not in allowed_case_ids:
            reasons.append(f"unverified case_id {cid!r}")

    return len(reasons) == 0, reasons


def _execute_copilot_tools(
    route: dict[str, Any],
    *,
    traces: list[CaseTrace],
    conformances: list[CaseConformance],
    analytics: ProcessAnalytics,
    frozen_baseline: BaselineStats,
    profile: DomainProfile,
    events_df: pd.DataFrame,
    case_attrs_map: dict[str, dict[str, Any]],
    view_assumptions: ViewAssumptions,
    opt_assumptions: OptimizationAssumptions,
    known_activities: list[str],
    sop_candidates_payload: dict[str, Any] | None,
) -> dict[str, Any]:
    """Run selected read-only engine helpers and collect compact grounded tool payloads."""
    tools_requested: list[str] = _unique_preserve(list(route.get("tools", ["kpis"])))
    outputs: dict[str, Any] = {}

    if "kpis" in tools_requested:
        outputs["kpis"] = compute_kpis_view(
            traces,
            conformances,
            analytics,
            frozen_baseline,
            view_assumptions,
            profile=profile,
        )

    if "bottlenecks" in tools_requested:
        outputs["bottlenecks"] = {
            "bottlenecks": [asdict(b) for b in analytics.bottlenecks[:5]],
            "start_node_waits": [asdict(s) for s in analytics.start_node_waits[:3]],
            "actor_workloads": [asdict(w) for w in analytics.actor_workloads[:5]],
            "handoffs": [asdict(h) for h in analytics.handoffs[:5]],
            "epistemic_type": analytics.epistemic_type,
        }

    if "deviations" in tools_requested:
        dev = compute_deviations_view(conformances, traces, frozen_baseline)
        skip_attr = _compute_control_skip_attribution(
            traces, conformances, events_df, case_attrs_map
        )
        outputs["deviations"] = {
            **dev,
            "control_skip_attribution": skip_attr,
        }

    if "variants" in tools_requested:
        outputs["variants"] = {
            "min_variant_cases_threshold": analytics.min_variant_cases_threshold,
            "variants": [asdict(v) for v in analytics.variants[:6]],
            "epistemic_type": analytics.epistemic_type,
        }

    if "recommendations" in tools_requested:
        outputs["recommendations"] = generate_recommendations(
            traces,
            conformances,
            analytics,
            frozen_baseline,
            profile,
            assumptions=opt_assumptions,
        )

    if "sop_candidates" in tools_requested and sop_candidates_payload is not None:
        outputs["sop_candidates"] = sop_candidates_payload

    if "case_detail" in tools_requested:
        cid = str(route.get("case_id") or "").strip()
        detail = (
            compute_case_detail_view(
                cid,
                traces,
                conformances,
                events_df,
                profile,
                frozen_baseline,
                case_attrs_map,
            )
            if cid
            else None
        )
        outputs["case_detail"] = {
            "requested_case_id": cid,
            "found": detail is not None,
            "detail": detail,
        }

    if "simulate" in tools_requested:
        target_act = route.get("target_activity")
        sim_mode = route.get("sim_mode") or "scale_processing"
        speedup = route.get("speedup_pct")
        if speedup is None:
            speedup = opt_assumptions.automation_speedup_pct
        speedup_f = float(speedup)

        # If question did not name an activity, select highest processing/bottleneck activity dynamically
        if not target_act:
            if sim_mode == "scale_wait" and analytics.bottlenecks:
                top_bn = analytics.bottlenecks[0]
                spec = SimulationSpec(
                    action="scale",
                    target_type="transition",
                    from_activity=top_bn.from_activity,
                    to_activity=top_bn.to_activity,
                    wait_speedup_pct=speedup_f,
                    processing_speedup_pct=0.0,
                )
            else:
                proc_nodes = sorted(
                    analytics.dfg_nodes,
                    key=lambda n: (-n.total_processing_minutes, n.activity),
                )
                fallback_act = proc_nodes[0].activity if proc_nodes else (known_activities[0] if known_activities else "")
                target_act = fallback_act
                spec = SimulationSpec(
                    action="remove_step" if sim_mode == "remove_step" else "scale",
                    target_type="activity",
                    activity=target_act,
                    wait_speedup_pct=speedup_f if sim_mode == "scale_wait" else 0.0,
                    processing_speedup_pct=speedup_f if sim_mode == "scale_processing" else 0.0,
                )
        else:
            spec = SimulationSpec(
                action="remove_step" if sim_mode == "remove_step" else "scale",
                target_type="activity",
                activity=target_act,
                wait_speedup_pct=speedup_f if sim_mode == "scale_wait" else 0.0,
                processing_speedup_pct=speedup_f if sim_mode == "scale_processing" else 0.0,
            )

        outputs["simulate"] = {
            "simulation": simulate_intervention(
                traces,
                profile,
                frozen_baseline,
                spec,
                assumptions=opt_assumptions,
            ),
            "speedup_from_question": bool(route.get("speedup_from_question")),
            "explicit_rate_configured": opt_assumptions.cost_rate_per_hour is not None
            or (profile.cost_rates is not None),
        }

    return outputs


def _narrate_from_tool_outputs(
    domain_id: str,
    route: dict[str, Any],
    outputs: dict[str, Any],
    known_activities: list[str],
) -> dict[str, Any]:
    """Assemble deterministic grounded narrative, claims, epistemic tags, and citations."""
    intent = str(route["intent"])
    claims: list[dict[str, Any]] = []
    cited_cases: list[str] = []
    cited_acts: list[str] = []
    cited_eids: list[str] = []
    parts: list[str] = []

    if intent == "case_lookup":
        cd = outputs["case_detail"]
        if not cd["found"] or cd["detail"] is None:
            parts.append(
                f"Case '{cd['requested_case_id']}' was not found in domain '{domain_id}'."
            )
            claims.append(
                {
                    "statement": f"Case '{cd['requested_case_id']}' is absent from loaded domain '{domain_id}'.",
                    "epistemic_type": "observed fact",
                    "tool": "case_detail",
                    "case_ids": [],
                    "event_ids": [],
                }
            )
        else:
            det = cd["detail"]
            tr = det["trace"]
            conf = det["conformance"]
            narr = det["narrative"]
            parts.append(f"{narr['headline']} {' '.join(narr['paragraphs'][:2])}")
            claims.append(
                {
                    "statement": narr["headline"],
                    "epistemic_type": "observed fact",
                    "tool": "case_detail",
                    "case_ids": [det["case_id"]],
                    "event_ids": tr["event_ids"][:15],
                }
            )
            if conf["findings"]:
                f_summary = "; ".join(f"{f['finding_type']}: {f['reason']}" for f in conf["findings"][:3])
                claims.append(
                    {
                        "statement": f_summary,
                        "epistemic_type": "computed statistic",
                        "tool": "case_detail",
                        "case_ids": [det["case_id"]],
                        "event_ids": [eid for f in conf["findings"] for eid in f["event_ids"]][:15],
                    }
                )
            cited_cases.append(det["case_id"])
            cited_acts.extend(tr["ordered_path"])
            cited_eids.extend(tr["event_ids"][:20])

    elif intent == "what_if_simulation":
        sim_wrap = outputs["simulate"]
        sim = sim_wrap["simulation"]
        spec = sim["spec"]
        target_label = (
            f"{spec['from_activity']} -> {spec['to_activity']}"
            if spec["target_type"] == "transition"
            else str(spec["activity"])
        )
        pct_used = (
            spec["wait_speedup_pct"]
            if spec["wait_speedup_pct"] > 0
            else spec["processing_speedup_pct"]
        )
        mode_desc = (
            "removing step completely"
            if spec["action"] == "remove_step"
            else (
                f"{pct_used:.0f}% wait speedup"
                if spec["wait_speedup_pct"] > 0
                else f"{pct_used:.0f}% processing speedup"
            )
        )
        if spec["action"] == "remove_step":
            assump_note = "Step-removal assumption omits active and incoming wait time for the step."
        elif sim_wrap["speedup_from_question"]:
            assump_note = f"Applies requested {pct_used:.0f}% speedup parameter (assumption)."
        else:
            assump_note = f"Uses domain editable automation assumption ({pct_used:.0f}% reduction)."

        parts.append(
            f"Simulated {mode_desc} on '{target_label}' across n={sim['n_evaluated_complete_cases']} complete cases "
            f"(affecting n={sim['n_affected_cases']} cases): mean turnaround shifts from "
            f"{_fmt_min(sim['before']['mean_minutes'])} to {_fmt_min(sim['after']['mean_minutes'])}, "
            f"median from {_fmt_min(sim['before']['median_minutes'])} to {_fmt_min(sim['after']['median_minutes'])}, "
            f"and p90 from {_fmt_min(sim['before']['p90_minutes'])} to {_fmt_min(sim['after']['p90_minutes'])} "
            f"(mean saved {_fmt_min(sim['delta']['mean_saved_minutes'])}; {sim['money_saved']['annual_hours_saved']:.1f} hrs/yr). "
            f"{assump_note}"
        )
        if sim["compliance_warnings"]:
            warn_msg = " ".join(w["message"] for w in sim["compliance_warnings"])
            parts.append(warn_msg)
            claims.append(
                {
                    "statement": warn_msg,
                    "epistemic_type": "observed fact",
                    "tool": "simulate",
                    "case_ids": [c["case_id"] for c in sim["affected_cases_sample"][:5]],
                    "event_ids": sim["supporting_event_ids"][:12],
                }
            )

        claims.append(
            {
                "statement": (
                    f"Replay delta: mean -{_fmt_min(sim['delta']['mean_saved_minutes'])} "
                    f"(95% CI [{sim['delta']['mean_saved_ci_95'][0]:.1f}, {sim['delta']['mean_saved_ci_95'][1]:.1f}] min) "
                    f"over n={sim['n_affected_cases']} affected cases."
                ),
                "epistemic_type": "computed statistic",
                "tool": "simulate",
                "case_ids": [c["case_id"] for c in sim["affected_cases_sample"][:5]],
                "event_ids": sim["supporting_event_ids"][:15],
            }
        )
        claims.append(
            {
                "statement": (
                    f"{assump_note} Cost valuation ({sim['cost_assumptions']['cost_rate_per_hour']:.2f}/hr across "
                    f"{sim['cost_assumptions']['cases_per_year']} cases/yr -> {sim['money_saved']['annual_hours_saved']:.1f} hrs/yr) "
                    "is tagged assumption."
                ),
                "epistemic_type": "assumption",
                "tool": "simulate",
                "case_ids": [],
                "event_ids": [],
            }
        )
        cited_cases.extend(c["case_id"] for c in sim["affected_cases_sample"][:6])
        if spec.get("activity"):
            cited_acts.append(str(spec["activity"]))
        if spec.get("from_activity"):
            cited_acts.append(str(spec["from_activity"]))
        if spec.get("to_activity"):
            cited_acts.append(str(spec["to_activity"]))
        cited_eids.extend(sim["supporting_event_ids"][:20])

    elif intent == "control_skips":
        attr = outputs["deviations"]["control_skip_attribution"]
        if attr["n_skipped_cases"] == 0:
            parts.append(f"Zero cases skipped a mandatory control in domain '{domain_id}'.")
            claims.append(
                {
                    "statement": "No SKIPPED_MANDATORY_CONTROL findings were observed.",
                    "epistemic_type": "observed fact",
                    "tool": "deviations",
                    "case_ids": [],
                    "event_ids": [],
                }
            )
        else:
            ctrl_summary = ", ".join(
                f"'{c['control_activity']}' (skipped in n={c['case_count']} cases)"
                for c in attr["by_control"]
            )
            res_summary = ", ".join(
                f"{r['resource']} (present in n={r['skipped_case_count']} skipped cases)"
                for r in attr["top_cooccurring_resources"][:4]
            )
            parts.append(
                f"Mandatory control omission was observed in n={attr['n_skipped_cases']} cases: {ctrl_summary}. "
                f"Because omitted controls generate no execution event, co-occurring resources active in those skipped cases "
                f"include {res_summary} (associational co-occurrence only, not causal fault). "
                f"Example cases: {', '.join(attr['example_case_ids'][:5])}."
            )
            claims.append(
                {
                    "statement": f"Skipped mandatory controls: {ctrl_summary}.",
                    "epistemic_type": "observed fact",
                    "tool": "deviations",
                    "case_ids": attr["example_case_ids"][:6],
                    "event_ids": attr["event_ids"][:15],
                }
            )
            if attr["top_cooccurring_resources"]:
                claims.append(
                    {
                        "statement": f"Co-occurring resources in skipped cases: {res_summary}.",
                        "epistemic_type": "computed statistic",
                        "tool": "deviations",
                        "case_ids": [
                            cid for r in attr["top_cooccurring_resources"][:3] for cid in r["example_case_ids"][:2]
                        ],
                        "event_ids": [],
                    }
                )
            cited_cases.extend(attr["example_case_ids"][:8])
            cited_acts.extend(c["control_activity"] for c in attr["by_control"])
            cited_eids.extend(attr["event_ids"][:20])

    elif intent == "cycle_time_drivers":
        kpis = outputs["kpis"]
        bn = outputs["bottlenecks"]["bottlenecks"]
        dev = outputs["deviations"]
        ct = kpis["cycle_time"]
        ts = kpis["time_split"]
        rw = kpis["rework_summary"]
        top_b = bn[0] if bn else None
        delay_ft = next((f for f in dev["by_finding_type"] if f["distinct_cases"] > 0), None)

        msg_pieces = [
            f"Across n={ct['n']} complete cases, median turnaround is {_fmt_min(ct['median_elapsed_minutes'])} "
            f"(SOP baseline standard p50: {_fmt_min(ct['standard_p50_minutes'])}; overall p90: {_fmt_min(ct['p90_elapsed_minutes'])})."
        ]
        if ts["mean_wait_share"] is not None:
            msg_pieces.append(
                f"Queue waiting accounts for {_fmt_pct(ts['mean_wait_share'])} of active+wait time "
                f"(total wait {_fmt_min(ts['total_wait_minutes'])} vs processing {_fmt_min(ts['total_processing_minutes'])})."
            )
        if top_b:
            msg_pieces.append(
                f"The largest delay transition is '{top_b['from_activity']} -> {top_b['to_activity']}', associated with "
                f"{_fmt_min(top_b['total_delay_minutes'])} total delay across n={top_b['frequency']} transitions "
                f"(mean {_fmt_min(top_b['mean_wait_minutes'])}, p90 {_fmt_min(top_b['p90_wait_minutes'])})."
            )
            cited_cases.extend(top_b["example_case_ids"][:4])
            cited_acts.extend([top_b["from_activity"], top_b["to_activity"]])
            cited_eids.extend(top_b["event_ids"][:10])
        if rw["n_rework_cases"] > 0:
            msg_pieces.append(
                f"Rework loops occur in n={rw['n_rework_cases']} complete cases ({_fmt_pct(rw['rework_rate'])}), "
                f"associated with {_fmt_min(rw['mean_extra_minutes_per_rework_case'])} mean extra time per rework case."
            )
        parts.append(" ".join(msg_pieces))

        claims.append(
            {
                "statement": msg_pieces[0],
                "epistemic_type": "computed statistic",
                "tool": "kpis",
                "case_ids": [],
                "event_ids": [],
            }
        )
        if top_b:
            claims.append(
                {
                    "statement": (
                        f"Top bottleneck '{top_b['from_activity']} -> {top_b['to_activity']}': "
                        f"{_fmt_min(top_b['total_delay_minutes'])} total delay (n={top_b['frequency']})."
                    ),
                    "epistemic_type": "observed fact",
                    "tool": "bottlenecks",
                    "case_ids": top_b["example_case_ids"][:5],
                    "event_ids": top_b["event_ids"][:10],
                }
            )
        if delay_ft and delay_ft["example_case_ids"]:
            cited_cases.extend(delay_ft["example_case_ids"][:3])
            claims.append(
                {
                    "statement": delay_ft["note"],
                    "epistemic_type": "computed statistic",
                    "tool": "deviations",
                    "case_ids": delay_ft["example_case_ids"][:4],
                    "event_ids": delay_ft["event_ids"][:8],
                }
            )

    elif intent == "bottlenecks_and_resources":
        bn_data = outputs["bottlenecks"]
        bns = bn_data["bottlenecks"]
        wls = bn_data["actor_workloads"]
        if not bns:
            parts.append("No transition bottlenecks exceeded sample criteria in this domain.")
        else:
            top = bns[0]
            actor_line = (
                f" Highest total processing resource: {wls[0]['actor_id']} ({_fmt_min(wls[0]['total_processing_minutes'])} across n={wls[0]['case_count']} cases)."
                if wls
                else ""
            )
            parts.append(
                f"Top bottleneck edge is '{top['from_activity']} -> {top['to_activity']}' with "
                f"{_fmt_min(top['total_delay_minutes'])} cumulative wait across n={top['frequency']} transitions "
                f"(mean {_fmt_min(top['mean_wait_minutes'])}, p90 {_fmt_min(top['p90_wait_minutes'])}).{actor_line}"
            )
            claims.append(
                {
                    "statement": f"'{top['from_activity']} -> {top['to_activity']}' total delay {_fmt_min(top['total_delay_minutes'])} (n={top['frequency']}).",
                    "epistemic_type": "observed fact",
                    "tool": "bottlenecks",
                    "case_ids": top["example_case_ids"][:5],
                    "event_ids": top["event_ids"][:12],
                }
            )
            cited_cases.extend(top["example_case_ids"][:5])
            cited_acts.extend([top["from_activity"], top["to_activity"]])
            cited_eids.extend(top["event_ids"][:15])

    elif intent == "recommendations":
        rec_data = outputs["recommendations"]
        recs = rec_data["recommendations"]
        if not recs:
            parts.append("No prioritized operational recommendations met replay impact criteria.")
        else:
            top = recs[0]
            parts.append(
                f"Top ranked recommendation (#{top['rank']}, {top['category']}): {top['title']}. {top['summary']} "
                f"Projected savings: {top['projected_benefit']['annual_hours_saved']:.1f} hrs/yr "
                f"(monetary projection requires/uses assumption rate {rec_data['cost_assumptions']['cost_rate_per_hour']:.2f}/hr). Caveat: {top['caveat']}"
            )
            claims.append(
                {
                    "statement": top["summary"],
                    "epistemic_type": top["epistemic_type"],
                    "tool": "recommendations",
                    "case_ids": top["evidence"]["example_case_ids"][:5],
                    "event_ids": top["evidence"]["event_ids"][:12],
                }
            )
            claims.append(
                {
                    "statement": rec_data["cost_assumptions"]["note"],
                    "epistemic_type": "assumption",
                    "tool": "recommendations",
                    "case_ids": [],
                    "event_ids": [],
                }
            )
            cited_cases.extend(top["evidence"]["example_case_ids"][:5])
            if top["target"].get("activity"):
                cited_acts.append(str(top["target"]["activity"]))
            if top["target"].get("from_activity"):
                cited_acts.append(str(top["target"]["from_activity"]))
            if top["target"].get("to_activity"):
                cited_acts.append(str(top["target"]["to_activity"]))
            cited_eids.extend(top["evidence"]["event_ids"][:15])

    elif intent == "sop_evolution":
        sop = outputs.get("sop_candidates")
        if not sop:
            parts.append("SOP candidate data is unavailable for this query.")
        elif sop["candidates"]:
            c0 = sop["candidates"][0]
            parts.append(
                f"{len(sop['candidates'])} unwritten best-practice candidate(s) qualify under {sop['active_sop_version']} "
                f"({sop['support_rule']}). Top candidate {c0['candidate_id']}: {c0['summary']}"
            )
            claims.append(
                {
                    "statement": c0["summary"],
                    "epistemic_type": "computed statistic",
                    "tool": "sop_candidates",
                    "case_ids": c0["evidence"]["example_case_ids"][:5],
                    "event_ids": c0["evidence"]["event_ids"][:12],
                }
            )
            cited_cases.extend(c0["evidence"]["example_case_ids"][:5])
            cited_acts.extend(c0["path"][:4])
            cited_eids.extend(c0["evidence"]["event_ids"][:15])
        else:
            below = sop.get("below_threshold_candidates", [])
            parts.append(
                f"Zero desire-path candidates exceed support threshold (n>={sop['min_support_threshold']}) under active SOP "
                f"{sop['active_sop_version']} (below-threshold compliant shortcuts: {len(below)}; excluded mandatory skips: "
                f"{sop['excluded_variant_counts'].get('skipped_mandatory_control', 0)})."
            )
            claims.append(
                {
                    "statement": f"Active SOP {sop['active_sop_version']} min support={sop['min_support_threshold']}, eligible=0, below_threshold={len(below)}.",
                    "epistemic_type": "computed statistic",
                    "tool": "sop_candidates",
                    "case_ids": [cid for b in below[:1] for cid in b["evidence"]["example_case_ids"][:3]],
                    "event_ids": [],
                }
            )
            if below:
                cited_cases.extend(below[0]["evidence"]["example_case_ids"][:4])

    elif intent == "variants_and_deviations":
        vdata = outputs["variants"]
        dev = outputs["deviations"]
        top_vs = vdata["variants"][:3]
        active_fts = [f for f in dev["by_finding_type"] if f["distinct_cases"] > 0]
        v_str = "; ".join(
            f"{v['variant_id']} [{v['conformance']}] n={v['frequency']} ({_fmt_pct(v['share_of_cases'])}, median {_fmt_min(v['median_elapsed_minutes'])})"
            for v in top_vs
        )
        f_str = "; ".join(f"{f['finding_type']} (n={f['distinct_cases']} cases)" for f in active_fts[:4]) or "none"
        parts.append(
            f"Top variants (threshold={vdata['min_variant_cases_threshold']} cases): {v_str}. Active findings: {f_str}."
        )
        claims.append(
            {
                "statement": f"Leading variants: {v_str}.",
                "epistemic_type": "computed statistic",
                "tool": "variants",
                "case_ids": [cid for v in top_vs for cid in v["example_case_ids"][:2]],
                "event_ids": [],
            }
        )
        cited_cases.extend(cid for v in top_vs for cid in v["example_case_ids"][:2])
        if active_fts:
            cited_cases.extend(active_fts[0]["example_case_ids"][:3])
            cited_eids.extend(active_fts[0]["event_ids"][:12])

    else:
        kpis = outputs["kpis"]
        bn = outputs["bottlenecks"]["bottlenecks"]
        ct = kpis["cycle_time"]
        cs = kpis["conformance_summary"]
        top_b = bn[0] if bn else None
        top_line = (
            f" Top transition delay: '{top_b['from_activity']} -> {top_b['to_activity']}' ({_fmt_min(top_b['total_delay_minutes'])} across n={top_b['frequency']} transitions)."
            if top_b
            else ""
        )
        parts.append(
            f"Domain '{domain_id}' has n={kpis['case_counts']['n_total_cases']} cases ({kpis['case_counts']['n_complete_cases']} complete). "
            f"Median elapsed turnaround is {_fmt_min(ct['median_elapsed_minutes'])} (SOP p50: {_fmt_min(ct['standard_p50_minutes'])}; p90: {_fmt_min(ct['p90_elapsed_minutes'])}), "
            f"with {_fmt_pct(cs['conformant_rate_complete'])} complete conformance and {_fmt_pct(kpis['rework_summary']['rework_rate'])} rework.{top_line}"
        )
        claims.append(
            {
                "statement": f"Conformance={_fmt_pct(cs['conformant_rate_complete'])} (n={ct['n']}), median={_fmt_min(ct['median_elapsed_minutes'])}.",
                "epistemic_type": "computed statistic",
                "tool": "kpis",
                "case_ids": top_b["example_case_ids"][:4] if top_b else [],
                "event_ids": top_b["event_ids"][:10] if top_b else [],
            }
        )
        if top_b:
            cited_cases.extend(top_b["example_case_ids"][:4])
            cited_acts.extend([top_b["from_activity"], top_b["to_activity"]])
            cited_eids.extend(top_b["event_ids"][:12])

    # Preserve valid known activities only
    known_norm = {_norm(a): a for a in known_activities}
    filtered_acts = _unique_preserve([known_norm[_norm(a)] for a in cited_acts if _norm(a) in known_norm])
    all_ep = _unique_preserve([c["epistemic_type"] for c in claims]) or ["computed statistic"]

    return {
        "answer": " ".join(parts).strip(),
        "claims": claims,
        "epistemic_tags": all_ep,
        "cited_case_ids": _unique_preserve(cited_cases)[:10],
        "cited_activities": filtered_acts[:8],
        "cited_event_ids": _unique_preserve(cited_eids)[:25],
    }


def answer_copilot_question(
    question: str,
    *,
    domain_id: str,
    traces: list[CaseTrace],
    conformances: list[CaseConformance],
    analytics: ProcessAnalytics,
    frozen_baseline: BaselineStats,
    profile: DomainProfile,
    events_df: pd.DataFrame,
    case_attrs_map: dict[str, dict[str, Any]],
    view_assumptions: ViewAssumptions,
    opt_assumptions: OptimizationAssumptions,
    known_activities: list[str],
    sop_candidates_payload: dict[str, Any] | None = None,
    llm_route_fn: Callable[[str, str, list[str]], dict[str, Any] | None] | None = None,
    llm_rephrase_fn: Callable[[str, dict[str, Any], str], str | None] | None = None,
) -> dict[str, Any]:
    """Route a copilot question to existing engine functions and verify every figure."""
    route = route_copilot_intent(
        question,
        traces=traces,
        known_activities=known_activities,
        default_automation_pct=opt_assumptions.automation_speedup_pct,
    )
    router_mode = "deterministic"

    if llm_route_fn is not None:
        llm_route = llm_route_fn(question, domain_id, known_activities)
        if isinstance(llm_route, dict) and llm_route.get("tools"):
            valid_tools = [t for t in llm_route["tools"] if t in ALLOWED_COPILOT_TOOLS]
            if valid_tools:
                route["tools"] = valid_tools
                if llm_route.get("intent"):
                    route["intent"] = str(llm_route["intent"])
                if llm_route.get("target_activity") in known_activities:
                    route["target_activity"] = llm_route["target_activity"]
                if llm_route.get("case_id"):
                    route["case_id"] = str(llm_route["case_id"])
                router_mode = "llm_routed"

    tool_outputs = _execute_copilot_tools(
        route,
        traces=traces,
        conformances=conformances,
        analytics=analytics,
        frozen_baseline=frozen_baseline,
        profile=profile,
        events_df=events_df,
        case_attrs_map=case_attrs_map,
        view_assumptions=view_assumptions,
        opt_assumptions=opt_assumptions,
        known_activities=known_activities,
        sop_candidates_payload=sop_candidates_payload,
    )

    templated = _narrate_from_tool_outputs(
        domain_id, route, tool_outputs, known_activities
    )

    known_cids = {t.case_id for t in traces}
    final_answer = templated["answer"]
    grounding_verified = True
    fallback_reason: str | None = None

    if llm_rephrase_fn is not None:
        llm_text = llm_rephrase_fn(question, tool_outputs, templated["answer"])
        if llm_text is not None:
            ok, reasons = verify_llm_grounding(llm_text, tool_outputs, known_cids)
            if ok:
                final_answer = llm_text.strip()
                router_mode = "llm_grounded"
            else:
                router_mode = "llm_fallback"
                fallback_reason = "; ".join(reasons[:3])

    return {
        "intent": str(route["intent"]),
        "router_mode": router_mode,
        "tools_used": list(tool_outputs.keys()),
        "answer": final_answer,
        "claims": templated["claims"],
        "epistemic_tags": templated["epistemic_tags"],
        "cited_case_ids": templated["cited_case_ids"],
        "cited_activities": templated["cited_activities"],
        "cited_event_ids": templated["cited_event_ids"],
        "grounding_verified": grounding_verified,
        "fallback_reason": fallback_reason,
        "tool_facts_preview": tool_outputs,
    }

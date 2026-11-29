"""Tests verifying POST /api/copilot grounding across all 4 domains, no-key fallback, and LLM hallucination rejection."""

from __future__ import annotations

import re

from fastapi.testclient import TestClient

from app.main import app
from engine.copilot import answer_copilot_question, verify_llm_grounding

_NUM_RE = re.compile(r"(?<![A-Za-z_])(-?\d[\d,]*(?:\.\d+)?)%?")


def _flatten_numbers(obj: object, out: set[float], hint: str = "") -> None:
    if obj is None or isinstance(obj, bool):
        return
    if isinstance(obj, (int, float)):
        v = float(obj)
        out.add(v)
        for dp in (0, 1, 2):
            out.add(round(v, dp))
        if abs(v) <= 1.0:
            p = v * 100.0
            out.add(p)
            for dp in (0, 1, 2):
                out.add(round(p, dp))
        return
    if isinstance(obj, str):
        for m in _NUM_RE.finditer(obj):
            try:
                f = float(m.group(1).replace(",", ""))
                out.add(f)
                for dp in (0, 1, 2):
                    out.add(round(f, dp))
            except ValueError:
                pass
        return
    if isinstance(obj, dict):
        for k, v in obj.items():
            _flatten_numbers(v, out, str(k))
    elif isinstance(obj, (list, tuple)):
        for item in obj:
            _flatten_numbers(item, out, hint)


def test_copilot_5_questions_per_domain_no_api_key(monkeypatch) -> None:
    """Ask 5 domain-agnostic questions per domain with API keys cleared and verify every number traces cleanly."""
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    with TestClient(app) as client:
        domains = client.get("/api/domains").json()["domains"]
        assert len(domains) == 4

        for d_item in domains:
            did = d_item["domain_id"]
            kpis = client.get("/api/kpis", params={"domain": did}).json()
            bns = client.get("/api/bottlenecks", params={"domain": did}).json()["bottlenecks"]
            cases_page = client.get("/api/cases", params={"domain": did, "page": 1, "page_size": 5}).json()["items"]
            first_cid = cases_page[0]["case_id"]
            target_act = d_item["known_activities"][0]

            questions = [
                "why is cycle time high?",
                "who skips controls?",
                f"what if we automate {target_act}?",
                "what is the top bottleneck and longest delay?",
                f"inspect case {first_cid}",
            ]

            for q in questions:
                r = client.post("/api/copilot", json={"question": q, "domain": did})
                assert r.status_code == 200, r.text
                body = r.json()
                assert body["router_mode"] == "deterministic"
                assert body["grounding_verified"] is True
                assert body["tools_used"]
                assert body["claims"]

                # Every number cited in answer MUST exist in endpoint/engine tool_facts_preview
                allowed_nums: set[float] = set()
                _flatten_numbers(body["tool_facts_preview"], allowed_nums)
                for m in _NUM_RE.finditer(body["answer"]):
                    val = float(m.group(1).replace(",", ""))
                    assert any(
                        abs(val - a) <= 0.11 or abs((-val) - a) <= 0.11
                        for a in allowed_nums
                    ), f"Domain {did} q={q!r}: number {val} not traced in tool outputs: {body['answer']}"

                # Validate explicit domain metrics trace cleanly for specific intents
                if q == "why is cycle time high?":
                    med = kpis["cycle_time"]["median_elapsed_minutes"]
                    assert f"{med:.1f}" in body["answer"]
                    assert bns[0]["from_activity"] in body["cited_activities"]
                elif q == "who skips controls?":
                    assert body["cited_case_ids"], "Control skips answer should cite example case IDs"
                    assert body["cited_activities"], "Control skips answer should cite skipped control activity"
                elif q.startswith("what if we automate"):
                    assert "assumption" in body["epistemic_tags"]
                    assert target_act in body["cited_activities"]
                elif q.startswith("inspect case"):
                    assert first_cid in body["cited_case_ids"]
                    assert first_cid in body["answer"]


def test_copilot_rejects_hallucinated_llm_numbers_and_case_ids() -> None:
    """Mocked LLM inventing ungrounded numbers or case IDs is rejected by verify_llm_grounding and falls back cleanly."""
    with TestClient(app) as client:
        reg = client.app.state.registry
        domains = client.get("/api/domains").json()["domains"]
        did = domains[0]["domain_id"]
        snap = reg.get_snapshot(did)

        def hallucinating_rephrase(_q: str, _outputs: dict, _tmpl: str) -> str:
            return f"Cycle time dropped by 99999.4 min in fabricated case Z99999 ({snap.traces[0].case_id})."

        res = answer_copilot_question(
            "why is cycle time high?",
            domain_id=snap.domain_id,
            traces=snap.traces,
            conformances=snap.conformances,
            analytics=snap.analytics,
            frozen_baseline=snap.frozen_baseline,
            profile=snap.profile,
            events_df=snap.ingestion.events,
            case_attrs_map=snap.case_attrs_map,
            view_assumptions=snap.assumptions,
            opt_assumptions=reg.get_optimization_assumptions(did)
            if hasattr(reg, "get_optimization_assumptions")
            else __import__("app.registry", fromlist=["extract_optimization_assumptions"]).extract_optimization_assumptions(snap),
            known_activities=snap.known_activities,
            sop_candidates_payload=reg.get_sop_candidates(did),
            llm_rephrase_fn=hallucinating_rephrase,
        )
        assert res["router_mode"] == "llm_fallback"
        assert "99999.4" not in res["answer"]
        assert "ungrounded number" in (res["fallback_reason"] or "")

        ok, reasons = verify_llm_grounding(
            "Median cycle time is 987654.3 min.",
            res["tool_facts_preview"],
            {t.case_id for t in snap.traces},
        )
        assert not ok and reasons

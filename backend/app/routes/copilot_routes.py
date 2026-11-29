"""Thin HTTP route for evidence-grounded Process Copilot Q&A."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from app.dependencies import get_registry
from app.llm_client import (
    has_llm_api_key,
    optional_llm_choose_tools,
    optional_llm_rephrase,
)
from app.registry import DomainRegistry
from app.schemas import CopilotRequest, CopilotResponse, ResponseMeta

router = APIRouter(prefix="/api", tags=["copilot"])


@router.post("/copilot", response_model=CopilotResponse)
def copilot_endpoint(
    payload: CopilotRequest,
    domain: str | None = Query(
        default=None,
        description="Optional query domain override (falls back to payload.domain or first domain).",
    ),
    registry: DomainRegistry = Depends(get_registry),
) -> CopilotResponse:
    """Answer an analytical question strictly by invoking existing engine views/simulations."""
    target_domain = domain or payload.domain
    use_llm = has_llm_api_key()
    body = registry.ask_copilot(
        target_domain,
        question=payload.question,
        llm_route_fn=optional_llm_choose_tools if use_llm else None,
        llm_rephrase_fn=optional_llm_rephrase if use_llm else None,
    )
    return CopilotResponse(meta=ResponseMeta(**body.pop("meta")), **body)

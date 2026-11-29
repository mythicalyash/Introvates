"""Routes for human-in-the-loop SOP evolution, desire-path promotion, guardrails, and diffs."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Query

from app.dependencies import get_domain_snapshot, get_registry
from app.registry import DomainRegistry, DomainSnapshot
from app.schemas import (
    ResponseMeta,
    SopActionResponse,
    SopAdoptPayload,
    SopCandidatesResponse,
    SopDiffResponse,
    SopRejectPayload,
    SopRevertPayload,
    SopVersionsResponse,
)

router = APIRouter(prefix="/api/sop", tags=["sop-evolution"])


@router.get("/candidates", response_model=SopCandidatesResponse)
def get_sop_candidates(
    scope: Literal["combined", "loaded", "unseen"] = Query(
        default="combined",
        description="Trace pool to scan for unauthorized-but-compliant fast paths.",
    ),
    snap: DomainSnapshot = Depends(get_domain_snapshot),
    registry: DomainRegistry = Depends(get_registry),
) -> SopCandidatesResponse:
    """Detect and rank desire-path candidates by cases * minutes_saved."""
    body = registry.get_sop_candidates(snap.domain_id, scope=scope)
    return SopCandidatesResponse(meta=ResponseMeta(**body.pop("meta")), **body)


@router.post("/adopt", response_model=SopActionResponse)
def adopt_sop_candidate(
    payload: SopAdoptPayload,
    snap: DomainSnapshot = Depends(get_domain_snapshot),
    registry: DomainRegistry = Depends(get_registry),
) -> SopActionResponse:
    """Promote an eligible desire path into a new SOP v(n+1) overlay and re-run conformance."""
    body = registry.adopt_sop_candidate(
        snap.domain_id,
        candidate_id=payload.candidate_id,
        reason=payload.reason,
        author=payload.author,
    )
    return SopActionResponse(meta=ResponseMeta(**body.pop("meta")), **body)


@router.post("/reject", response_model=SopActionResponse)
def reject_sop_candidate(
    payload: SopRejectPayload,
    snap: DomainSnapshot = Depends(get_domain_snapshot),
    registry: DomainRegistry = Depends(get_registry),
) -> SopActionResponse:
    """Record a rejection guardrail so the candidate path remains flagged DEVIATING."""
    body = registry.reject_sop_candidate(
        snap.domain_id,
        candidate_id=payload.candidate_id,
        reason=payload.reason,
        author=payload.author,
    )
    return SopActionResponse(meta=ResponseMeta(**body.pop("meta")), **body)


@router.post("/revert", response_model=SopActionResponse)
def revert_sop_version(
    payload: SopRevertPayload | None = None,
    snap: DomainSnapshot = Depends(get_domain_snapshot),
    registry: DomainRegistry = Depends(get_registry),
) -> SopActionResponse:
    """Revert the SOP overlay to previous or target_version cleanly."""
    p = payload or SopRevertPayload()
    body = registry.revert_sop_version(
        snap.domain_id,
        target_version=p.target_version,
        reason=p.reason,
        author=p.author,
    )
    return SopActionResponse(meta=ResponseMeta(**body.pop("meta")), **body)


@router.get("/versions", response_model=SopVersionsResponse)
def list_sop_versions(
    snap: DomainSnapshot = Depends(get_domain_snapshot),
    registry: DomainRegistry = Depends(get_registry),
) -> SopVersionsResponse:
    """Return SOP overlay version history, Markdown changelogs, and guardrails."""
    body = registry.get_sop_versions(snap.domain_id)
    return SopVersionsResponse(meta=ResponseMeta(**body.pop("meta")), **body)


@router.get("/diff", response_model=SopDiffResponse)
def diff_sop_versions(
    from_version: str = Query(default="v1"),
    to_version: str | None = Query(default=None),
    snap: DomainSnapshot = Depends(get_domain_snapshot),
    registry: DomainRegistry = Depends(get_registry),
) -> SopDiffResponse:
    """Return structural diff and conformance deltas between two SOP versions."""
    body = registry.get_sop_diff(
        snap.domain_id,
        from_version=from_version,
        to_version=to_version,
    )
    return SopDiffResponse(meta=ResponseMeta(**body.pop("meta")), **body)

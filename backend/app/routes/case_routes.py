"""Routes for filtered/paginated case listings and single-case forensics."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Query

from app.dependencies import get_domain_snapshot
from app.registry import CaseNotFoundError, DomainSnapshot
from app.schemas import CaseDetailResponse, CasesPageResponse, ResponseMeta
from engine.views import compute_case_detail_view, query_cases_view

router = APIRouter(prefix="/api", tags=["cases"])


@router.get("/cases", response_model=CasesPageResponse)
def list_cases(
    snap: DomainSnapshot = Depends(get_domain_snapshot),
    finding: str | None = Query(default=None, description="Filter by FindingType (comma-separated allowed)."),
    conformance: str | None = Query(default=None, description="Filter by conformance class."),
    status: str | None = Query(default=None, description="Filter by trace status (complete | incomplete)."),
    impact: str | None = Query(default=None, description="Filter by impact label."),
    search: str | None = Query(default=None, description="Case-insensitive search across case/steps/findings/attributes."),
    sort_by: Literal[
        "case_id",
        "elapsed_minutes",
        "longest_wait_minutes",
        "finding_count",
        "step_count",
        "start_ts",
        "conformance",
    ] = Query(default="case_id"),
    sort_dir: Literal["asc", "desc"] = Query(default="asc"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
) -> CasesPageResponse:
    """List filtered, deterministically sorted, paginated case summaries."""
    body = query_cases_view(
        snap.traces,
        snap.conformances,
        snap.case_attrs_map,
        finding=finding,
        conformance=conformance,
        status=status,
        impact=impact,
        search=search,
        sort_by=sort_by,
        sort_dir=sort_dir,
        page=page,
        page_size=page_size,
    )
    return CasesPageResponse(meta=ResponseMeta(**snap.make_meta()), **body)


@router.get("/cases/{case_id}", response_model=CaseDetailResponse)
def get_case_detail(
    case_id: str,
    snap: DomainSnapshot = Depends(get_domain_snapshot),
) -> CaseDetailResponse:
    """Return trace, waits, evidence-backed findings, deterministic narrative, and SOP diff."""
    detail = compute_case_detail_view(
        case_id,
        snap.traces,
        snap.conformances,
        snap.ingestion.events,
        snap.profile,
        snap.frozen_baseline,
        snap.case_attrs_map,
    )
    if detail is None:
        raise CaseNotFoundError(snap.domain_id, case_id)
    return CaseDetailResponse(meta=ResponseMeta(**snap.make_meta()), **detail)

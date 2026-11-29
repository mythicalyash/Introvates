"""Routes for process graph layers, bottlenecks, variants, and deviation patterns."""

from __future__ import annotations

from dataclasses import asdict
from typing import Literal

from fastapi import APIRouter, Depends, Query

from app.dependencies import get_domain_snapshot
from app.registry import DomainSnapshot
from app.schemas import (
    BottlenecksResponse,
    DeviationsResponse,
    ProcessGraphResponse,
    ResponseMeta,
    VariantsResponse,
)
from engine.views import compute_deviations_view, compute_process_graph_view

router = APIRouter(prefix="/api", tags=["flow-and-deviations"])


@router.get("/process-graph", response_model=ProcessGraphResponse)
def get_process_graph(
    snap: DomainSnapshot = Depends(get_domain_snapshot),
    layer: Literal["observed", "standard", "diff"] = Query(
        default="observed",
        description="Graph layer: observed DFG, canonical standard SOP, or structural diff.",
    ),
) -> ProcessGraphResponse:
    """Return nodes and directed edges for the selected process map layer."""
    body = compute_process_graph_view(
        snap.profile,
        snap.analytics,
        snap.frozen_baseline,
        layer,
        conformances=snap.conformances,
        min_samples=snap.assumptions.min_transition_samples,
    )
    return ProcessGraphResponse(meta=ResponseMeta(**snap.make_meta()), **body)


@router.get("/bottlenecks", response_model=BottlenecksResponse)
def get_bottlenecks(
    snap: DomainSnapshot = Depends(get_domain_snapshot),
    limit: int | None = Query(default=None, ge=1, description="Optional top-K transition cap."),
) -> BottlenecksResponse:
    """Return transition bottlenecks ranked by total_delay_minutes with actor/handoff context."""
    items = snap.analytics.bottlenecks[:limit] if limit is not None else snap.analytics.bottlenecks
    return BottlenecksResponse(
        meta=ResponseMeta(**snap.make_meta()),
        bottlenecks=[asdict(b) for b in items],
        start_node_waits=[asdict(s) for s in snap.analytics.start_node_waits],
        actor_workloads=[asdict(w) for w in snap.analytics.actor_workloads],
        actor_step_workloads=[asdict(w) for w in snap.analytics.actor_step_workloads],
        handoffs=[asdict(h) for h in snap.analytics.handoffs],
        epistemic_type=snap.analytics.epistemic_type,
    )


@router.get("/variants", response_model=VariantsResponse)
def get_variants(
    snap: DomainSnapshot = Depends(get_domain_snapshot),
    include_insufficient: bool = Query(
        default=True,
        description="Include low-frequency variants tagged insufficient_evidence.",
    ),
) -> VariantsResponse:
    """Return deterministically sorted observed path variants and derived evidence threshold."""
    variants = (
        snap.analytics.variants
        if include_insufficient
        else [v for v in snap.analytics.variants if not v.insufficient_evidence]
    )
    return VariantsResponse(
        meta=ResponseMeta(**snap.make_meta()),
        min_variant_cases_threshold=snap.analytics.min_variant_cases_threshold,
        variants=[asdict(v) for v in variants],
        epistemic_type=snap.analytics.epistemic_type,
    )


@router.get("/deviations", response_model=DeviationsResponse)
def get_deviations(
    snap: DomainSnapshot = Depends(get_domain_snapshot),
) -> DeviationsResponse:
    """Return finding-type breakdown, impact classification, and candidate-beneficial patterns."""
    body = compute_deviations_view(
        snap.conformances,
        snap.traces,
        snap.frozen_baseline,
        min_samples=snap.assumptions.min_transition_samples,
    )
    return DeviationsResponse(meta=ResponseMeta(**snap.make_meta()), **body)

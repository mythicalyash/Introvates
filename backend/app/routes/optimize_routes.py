"""Routes for quantified what-if simulation and evidence-based recommendations."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.dependencies import get_domain_snapshot
from app.registry import DomainSnapshot, InvalidAssumptionsError, extract_optimization_assumptions
from app.schemas import (
    RecommendationsResponse,
    ResponseMeta,
    SimulationPayload,
    SimulationResponse,
)
from engine.optimize import SimulationSpec, generate_recommendations, simulate_intervention

router = APIRouter(prefix="/api", tags=["optimization"])


@router.post("/simulate", response_model=SimulationResponse)
def simulate_endpoint(
    payload: SimulationPayload,
    snap: DomainSnapshot = Depends(get_domain_snapshot),
) -> SimulationResponse:
    """Replay historical complete cases under an explicit wait/processing/removal scenario."""
    spec = SimulationSpec(
        action=payload.action,
        target_type=payload.target_type,
        from_activity=payload.from_activity,
        to_activity=payload.to_activity,
        activity=payload.activity,
        wait_speedup_pct=payload.wait_speedup_pct,
        processing_speedup_pct=payload.processing_speedup_pct,
        cost_rate_per_hour=payload.cost_rate_per_hour,
        cases_per_year=payload.cases_per_year,
        bootstrap_iterations=payload.bootstrap_iterations,
        random_seed=payload.random_seed,
    )
    opt_cfg = extract_optimization_assumptions(snap)
    try:
        body = simulate_intervention(
            snap.traces,
            snap.profile,
            snap.frozen_baseline,
            spec,
            assumptions=opt_cfg,
        )
    except ValueError as exc:
        raise InvalidAssumptionsError(str(exc), valid_activities=snap.known_activities) from exc

    meta = snap.make_meta()
    meta["assumptions_used"] = {
        **meta["assumptions_used"],
        "cost_assumptions": body["cost_assumptions"],
    }
    return SimulationResponse(meta=ResponseMeta(**meta), **body)


@router.get("/recommendations", response_model=RecommendationsResponse)
def recommendations_endpoint(
    snap: DomainSnapshot = Depends(get_domain_snapshot),
) -> RecommendationsResponse:
    """Return candidate operational improvements ranked by quantified replay benefit."""
    opt_cfg = extract_optimization_assumptions(snap)
    body = generate_recommendations(
        snap.traces,
        snap.conformances,
        snap.analytics,
        snap.frozen_baseline,
        snap.profile,
        assumptions=opt_cfg,
    )
    meta = snap.make_meta()
    meta["assumptions_used"] = {
        **meta["assumptions_used"],
        "cost_assumptions": body["cost_assumptions"],
    }
    return RecommendationsResponse(meta=ResponseMeta(**meta), **body)

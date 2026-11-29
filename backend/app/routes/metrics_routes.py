"""Routes for executive KPIs, 6-dimension health radar, volume heatmap, and weekly trends."""

from __future__ import annotations

from dataclasses import asdict
from typing import Literal

from fastapi import APIRouter, Depends, Query

from app.dependencies import get_domain_snapshot
from app.registry import DomainSnapshot
from app.schemas import (
    HealthRadarResponse,
    KpisResponse,
    ResponseMeta,
    TrendsResponse,
    VolumeHeatmapResponse,
)
from engine.views import (
    compute_health_radar_view,
    compute_kpis_view,
    compute_volume_heatmap_view,
)

router = APIRouter(prefix="/api", tags=["metrics"])


@router.get("/kpis", response_model=KpisResponse)
def get_kpis(
    snap: DomainSnapshot = Depends(get_domain_snapshot),
) -> KpisResponse:
    """Return executive dashboard KPIs grounded in observed traces and active assumptions."""
    body = compute_kpis_view(
        snap.traces,
        snap.conformances,
        snap.analytics,
        snap.frozen_baseline,
        snap.assumptions,
        profile=snap.profile,
    )
    return KpisResponse(meta=ResponseMeta(**snap.make_meta()), **body)


@router.get("/health-radar", response_model=HealthRadarResponse)
def get_health_radar(
    snap: DomainSnapshot = Depends(get_domain_snapshot),
) -> HealthRadarResponse:
    """Return 6 normalized health radar dimensions with explicit formulas and inputs."""
    body = compute_health_radar_view(
        snap.traces,
        snap.conformances,
        snap.analytics,
        snap.frozen_baseline,
        events_df=snap.ingestion.events,
        baseline_cohort_scores=snap.parent_radar_baseline,
        min_samples=snap.assumptions.min_transition_samples,
    )
    return HealthRadarResponse(meta=ResponseMeta(**snap.make_meta()), **body)


@router.get("/volume-heatmap", response_model=VolumeHeatmapResponse)
def get_volume_heatmap(
    snap: DomainSnapshot = Depends(get_domain_snapshot),
    mode: Literal["weekday_hour", "activity_week"] = Query(
        default="weekday_hour",
        description="Grid axes: weekday_hour (UTC Mon..Sun x 00..23) or activity_week.",
    ),
    metric: Literal["events", "case_starts", "avg_wait"] = Query(
        default="events",
        description="Count/value unit inside each heatmap bucket.",
    ),
) -> VolumeHeatmapResponse:
    """Return UTC volume heatmap grid computed strictly from canonical event/case timestamps."""
    body = compute_volume_heatmap_view(
        snap.ingestion.events,
        snap.traces,
        mode=mode,
        metric=metric,
        min_samples=snap.assumptions.min_transition_samples,
    )
    return VolumeHeatmapResponse(meta=ResponseMeta(**snap.make_meta()), **body)


@router.get("/trends", response_model=TrendsResponse)
def get_trends(
    snap: DomainSnapshot = Depends(get_domain_snapshot),
) -> TrendsResponse:
    """Return weekly ISO-UTC volume, throughput, turnaround, and wait trends."""
    return TrendsResponse(
        meta=ResponseMeta(**snap.make_meta()),
        weekly_trends=[asdict(pt) for pt in snap.analytics.weekly_trends],
        epistemic_type=snap.analytics.epistemic_type,
    )

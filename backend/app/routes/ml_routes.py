"""Thin FastAPI routes for optional feature-flagged ML second opinion scores & validation."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query

from app.dependencies import get_domain_snapshot, get_registry
from app.registry import DomainRegistry, DomainSnapshot
from app.schemas import (
    MlScoresResponse,
    MlStatusResponse,
    MlValidationResponse,
    ResponseMeta,
)

router = APIRouter(prefix="/api/ml", tags=["ml-second-opinion"])


def _require_ml_enabled(registry: DomainRegistry) -> None:
    if not registry.ml_enabled:
        raise HTTPException(
            status_code=404,
            detail={
                "error": "ml_second_opinion_disabled",
                "message": "ML second opinion is disabled by feature flag.",
            },
        )


@router.get("/status", response_model=MlStatusResponse)
def get_ml_status(
    registry: DomainRegistry = Depends(get_registry),
) -> MlStatusResponse:
    """Return feature-flag state and loaded artifact inventory for ML second opinion."""
    return MlStatusResponse(**registry.get_ml_status())


@router.get("/scores", response_model=MlScoresResponse)
def get_ml_scores(
    scope: Literal["loaded", "unseen"] = Query(default="loaded"),
    snap: DomainSnapshot = Depends(get_domain_snapshot),
    registry: DomainRegistry = Depends(get_registry),
) -> MlScoresResponse:
    """Return secondary frozen autoencoder reconstruction errors and rule agreement labels."""
    _require_ml_enabled(registry)
    body = registry.get_ml_scores(snap.domain_id, scope=scope)
    return MlScoresResponse(meta=ResponseMeta(**body.pop("meta")), **body)


@router.get("/validation", response_model=MlValidationResponse)
def get_ml_validation(
    snap: DomainSnapshot = Depends(get_domain_snapshot),
    registry: DomainRegistry = Depends(get_registry),
) -> MlValidationResponse:
    """Return out-of-fold validation overlap and failure-mode diagnostics per domain."""
    _require_ml_enabled(registry)
    body = registry.get_ml_validation(snap.domain_id)
    return MlValidationResponse(meta=ResponseMeta(**body.pop("meta")), **body)

"""Routes for domain catalog metadata and editable assumptions."""

from __future__ import annotations

from dataclasses import asdict

from fastapi import APIRouter, Depends, Query

from app.dependencies import get_domain_snapshot, get_registry
from app.registry import DomainRegistry, DomainSnapshot, format_domain_catalog_item
from app.schemas import (
    AssumptionsPatchPayload,
    AssumptionsPayload,
    AssumptionsResponse,
    DomainCatalogItem,
    DomainsResponse,
    ResponseMeta,
)

router = APIRouter(prefix="/api", tags=["domains-and-assumptions"])


@router.get("/domains", response_model=DomainsResponse)
def list_domains(
    domain: str | None = Query(default=None, description="Optional domain_id filter."),
    registry: DomainRegistry = Depends(get_registry),
) -> DomainsResponse:
    """List loaded domains with profile provenance, quality summary, and baseline metadata."""
    snaps = registry.list_snapshots(domain)
    return DomainsResponse(
        meta=ResponseMeta(**registry.assemble_global_meta(domain)),
        domains=[DomainCatalogItem(**format_domain_catalog_item(s)) for s in snaps],
    )


@router.get("/assumptions", response_model=AssumptionsResponse)
def read_assumptions(
    snap: DomainSnapshot = Depends(get_domain_snapshot),
) -> AssumptionsResponse:
    """Return active user assumptions, domain activity vocabulary, and policy rules."""
    return AssumptionsResponse(
        meta=ResponseMeta(**snap.make_meta()),
        assumptions=AssumptionsPayload(**snap.assumptions.to_dict()),
        known_activities=list(snap.known_activities),
        policy_rules=[asdict(p) for p in (snap.profile.policies or [])],
        profile_sources=dict(snap.profile.source_of_each_field),
    )


@router.put("/assumptions", response_model=AssumptionsResponse)
def put_assumptions(
    payload: AssumptionsPatchPayload,
    domain: str | None = Query(default=None, description="Loaded domain_id (see GET /api/domains)."),
    registry: DomainRegistry = Depends(get_registry),
) -> AssumptionsResponse:
    """Update explicit assumptions and recompute domain analysis using frozen baseline stats."""
    provided = set(payload.model_fields_set)
    patch = {k: getattr(payload, k) for k in provided}
    updated = registry.update_assumptions(domain, patch, provided)
    return AssumptionsResponse(
        meta=ResponseMeta(**updated.make_meta()),
        assumptions=AssumptionsPayload(**updated.assumptions.to_dict()),
        known_activities=list(updated.known_activities),
        policy_rules=[asdict(p) for p in (updated.profile.policies or [])],
        profile_sources=dict(updated.profile.source_of_each_field),
    )

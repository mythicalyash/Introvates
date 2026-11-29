"""FastAPI dependency helpers retrieving registry and selected domain snapshots."""

from __future__ import annotations

from fastapi import Depends, HTTPException, Query

from app.registry import DomainRegistry, DomainSnapshot


def get_registry() -> DomainRegistry:
    """Return initialized DomainRegistry bound cleanly during application lifespan."""
    raise HTTPException(
        status_code=503,
        detail={
            "error": "registry_unavailable",
            "message": "Domain registry is not initialized yet.",
        },
    )


def get_domain_snapshot(
    domain: str | None = Query(
        default=None,
        description="Loaded domain_id (see GET /api/domains).",
    ),
    registry: DomainRegistry = Depends(get_registry),
) -> DomainSnapshot:
    """Lookup cached DomainSnapshot for the ?domain= query parameter."""
    return registry.get_snapshot(domain)

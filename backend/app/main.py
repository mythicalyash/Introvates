"""FastAPI application entrypoint, startup lifespan, CORS, and structured error handlers."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
import logging
import os
from pathlib import Path
import time
from typing import Any
import uuid

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.dependencies import get_registry
from app.logging_config import configure_logging
from app.registry import (
    CaseNotFoundError,
    DataQualityError,
    DomainNotFoundError,
    DomainRegistry,
    InvalidAssumptionsError,
)
from app.routes import (
    case_routes,
    copilot_routes,
    flow_routes,
    meta_routes,
    metrics_routes,
    ml_routes,
    optimize_routes,
    sop_routes,
    unseen_routes,
)
from app.schemas import HealthStatusResponse
from ingest import SchemaDetectionError


def _request_timeout_seconds() -> float | None:
    """Resolve per-request timeout guard from INNOVEDAM_REQUEST_TIMEOUT_SEC (default 60s)."""
    raw = os.environ.get("INNOVEDAM_REQUEST_TIMEOUT_SEC", "60.0").strip()
    if not raw:
        return 60.0
    try:
        val = float(raw)
        return val if val > 0.0 else None
    except ValueError:
        return 60.0


def create_app(
    data_dir: Path | None = None,
    *,
    enable_ml: bool | None = None,
    ml_artifact_dir: Path | None = None,
    unseen_dir: Path | None = None,
    max_unseen_runs: int | None = None,
) -> FastAPI:
    """Create and configure the thin FastAPI application over the engine registry."""
    configure_logging()
    logger = logging.getLogger("innovedam.api")

    @asynccontextmanager
    async def lifespan(app_instance: FastAPI):
        t0 = time.perf_counter()
        registry = DomainRegistry(
            data_dir=data_dir,
            enable_ml=enable_ml,
            ml_artifact_dir=ml_artifact_dir,
            unseen_dir=unseen_dir,
            max_unseen_runs=max_unseen_runs,
        )
        registry.load_all()
        app_instance.state.registry = registry
        app_instance.dependency_overrides[get_registry] = lambda: registry
        logger.info(
            "Startup completed: domains=%d ml_enabled=%s elapsed_ms=%.1f",
            len(registry.domain_ids()),
            registry.ml_enabled,
            (time.perf_counter() - t0) * 1000.0,
        )
        yield

    application = FastAPI(
        title="Innovedam Process Intelligence API",
        version="0.2.0",
        description="Domain-agnostic process benchmarking, conformance, and analytics REST API.",
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @application.middleware("http")
    async def request_guard_and_logging_middleware(request: Request, call_next: Any) -> Any:
        req_id = (request.headers.get("X-Request-ID") or "").strip() or uuid.uuid4().hex[:12]
        request.state.request_id = req_id
        t0 = time.perf_counter()
        timeout_s = _request_timeout_seconds()
        try:
            if timeout_s is not None:
                response = await asyncio.wait_for(call_next(request), timeout=timeout_s)
            else:
                response = await call_next(request)
        except TimeoutError:
            dur_ms = (time.perf_counter() - t0) * 1000.0
            logger.error(
                "request_timeout method=%s path=%s timeout_s=%.2f duration_ms=%.1f request_id=%s",
                request.method,
                request.url.path,
                timeout_s or 0.0,
                dur_ms,
                req_id,
            )
            return JSONResponse(
                status_code=504,
                content={
                    "error": "request_timeout",
                    "message": f"Request exceeded the {timeout_s:.1f}s timeout guard.",
                    "details": {
                        "request_id": req_id,
                        "timeout_seconds": timeout_s,
                    },
                },
                headers={"X-Request-ID": req_id},
            )
        except Exception:
            logger.exception(
                "unhandled_middleware_error method=%s path=%s request_id=%s",
                request.method,
                request.url.path,
                req_id,
            )
            return JSONResponse(
                status_code=500,
                content={
                    "error": "internal_error",
                    "message": "An unexpected internal error occurred.",
                    "details": {"request_id": req_id},
                },
                headers={"X-Request-ID": req_id},
            )

        dur_ms = (time.perf_counter() - t0) * 1000.0
        response.headers["X-Request-ID"] = req_id
        logger.info(
            "http_request method=%s path=%s status=%d duration_ms=%.1f request_id=%s",
            request.method,
            request.url.path,
            response.status_code,
            dur_ms,
            req_id,
        )
        return response

    @application.exception_handler(DomainNotFoundError)
    async def handle_domain_not_found(_conn: Any, exc: DomainNotFoundError) -> JSONResponse:
        return JSONResponse(
            status_code=404,
            content={
                "error": "domain_not_found",
                "message": str(exc),
                "details": {
                    "domain": exc.domain,
                    "available_domains": exc.available_domains,
                },
            },
        )

    @application.exception_handler(CaseNotFoundError)
    async def handle_case_not_found(_conn: Any, exc: CaseNotFoundError) -> JSONResponse:
        return JSONResponse(
            status_code=404,
            content={
                "error": "case_not_found",
                "message": str(exc),
                "details": {
                    "domain": exc.domain,
                    "case_id": exc.case_id,
                },
            },
        )

    @application.exception_handler(InvalidAssumptionsError)
    async def handle_invalid_assumptions(_conn: Any, exc: InvalidAssumptionsError) -> JSONResponse:
        return JSONResponse(
            status_code=400,
            content={
                "error": "invalid_assumptions",
                "message": str(exc),
                "details": {
                    "unknown_activities": exc.unknown_activities,
                    "valid_activities": exc.valid_activities,
                },
            },
        )

    @application.exception_handler(DataQualityError)
    async def handle_data_quality_error(_conn: Any, exc: DataQualityError) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content={
                "error": "data_quality_error",
                "message": str(exc),
                "quality_summary": exc.quality_summary,
            },
        )

    @application.exception_handler(SchemaDetectionError)
    async def handle_schema_detection_error(_conn: Any, exc: SchemaDetectionError) -> JSONResponse:
        payload = exc.to_dict()
        payload["quality_summary"] = None
        return JSONResponse(status_code=422, content=payload)

    @application.exception_handler(Exception)
    async def handle_unhandled_exception(request: Request, _exc: Exception) -> JSONResponse:
        req_id = getattr(getattr(request, "state", None), "request_id", None) or uuid.uuid4().hex[:12]
        logger.exception(
            "unhandled_route_error method=%s path=%s request_id=%s",
            request.method,
            request.url.path,
            req_id,
        )
        return JSONResponse(
            status_code=500,
            content={
                "error": "internal_error",
                "message": "An unexpected internal error occurred.",
                "details": {"request_id": req_id},
            },
        )

    @application.get("/health", response_model=HealthStatusResponse, tags=["health"])
    def health() -> HealthStatusResponse:
        return HealthStatusResponse(status="ok")

    application.include_router(meta_routes.router)
    application.include_router(metrics_routes.router)
    application.include_router(flow_routes.router)
    application.include_router(case_routes.router)
    application.include_router(unseen_routes.router)
    application.include_router(optimize_routes.router)
    application.include_router(sop_routes.router)
    application.include_router(copilot_routes.router)
    application.include_router(ml_routes.router)
    return application


app = create_app()

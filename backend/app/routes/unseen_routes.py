"""Jury-day route evaluating unseen uploaded event logs against frozen domain baselines."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile
from fastapi.responses import JSONResponse

from app.dependencies import get_registry
from app.registry import DomainRegistry, InvalidAssumptionsError
from app.schemas import DeleteUnseenResponse, ResponseMeta, UnseenRunResponse

router = APIRouter(prefix="/api", tags=["unseen-batch"])


def _max_upload_bytes() -> int:
    """Resolve max upload size in bytes from INNOVEDAM_MAX_UPLOAD_MB (default 25 MB)."""
    raw = os.environ.get("INNOVEDAM_MAX_UPLOAD_MB", "25").strip()
    try:
        mb = float(raw) if raw else 25.0
    except ValueError:
        mb = 25.0
    return max(1024, int(mb * 1024 * 1024))


def _parse_column_mapping(raw_mapping: str | None, valid_activities: list[str]) -> dict[str, str] | None:
    """Parse optional JSON column_mapping form field cleanly into dict[str, str]."""
    if raw_mapping is None or not raw_mapping.strip():
        return None
    try:
        parsed = json.loads(raw_mapping)
    except json.JSONDecodeError as exc:
        raise InvalidAssumptionsError(
            f"Invalid JSON in 'column_mapping': {exc}",
            valid_activities=valid_activities,
        ) from exc
    if not isinstance(parsed, dict) or not all(
        isinstance(k, str) and isinstance(v, str) for k, v in parsed.items()
    ):
        raise InvalidAssumptionsError(
            "Field 'column_mapping' must be a JSON object mapping canonical fields to column headers.",
            valid_activities=valid_activities,
        )
    return parsed


@router.post("/unseen/run", response_model=UnseenRunResponse)
async def run_unseen_batch_endpoint(
    file: UploadFile = File(..., description="Uploaded .xlsx or .csv event log batch."),
    domain: str | None = Form(default=None, description="Target domain_id using frozen baseline."),
    domain_query: str | None = Query(
        default=None,
        alias="domain",
        description="Optional ?domain= query fallback matching form 'domain'.",
    ),
    export_format: Literal["json", "csv"] = Form(
        default="json",
        description="Return JSON bundle (including csv/json export strings) or direct CSV attachment.",
    ),
    export_query: Literal["json", "csv"] | None = Query(
        default=None,
        alias="format",
        description="Optional ?format=json|csv override.",
    ),
    column_mapping: str | None = Form(
        default=None,
        description="Optional JSON mapping overrides after SchemaDetectionError confirmation.",
    ),
    sheet_name: str | None = Form(
        default=None,
        description="Optional Excel worksheet name override.",
    ),
    source_timezone: str | None = Form(
        default=None,
        description="Optional IANA timezone override for naive batch timestamps.",
    ),
    registry: DomainRegistry = Depends(get_registry),
) -> Any:
    """Ingest, reconstruct, and evaluate an unseen batch using the domain's frozen baseline."""
    target_domain = domain if (domain is not None and domain.strip()) else domain_query
    snap = registry.get_snapshot(target_domain)
    parsed_mapping = _parse_column_mapping(column_mapping, snap.known_activities)

    raw_name = Path(file.filename or "upload.csv").name
    suffix = Path(raw_name).suffix.casefold()
    if suffix not in {".xlsx", ".csv"}:
        return JSONResponse(
            status_code=400,
            content={
                "error": "unsupported_file_type",
                "message": f"Unsupported file extension '{suffix or 'none'}' for '{raw_name}'. Upload .xlsx or .csv.",
                "details": {
                    "filename": raw_name,
                    "allowed_extensions": [".xlsx", ".csv"],
                },
            },
        )

    max_bytes = _max_upload_bytes()
    chunks: list[bytes] = []
    total_bytes = 0
    while True:
        chunk = await file.read(65536)
        if not chunk:
            break
        total_bytes += len(chunk)
        if total_bytes > max_bytes:
            return JSONResponse(
                status_code=413,
                content={
                    "error": "file_too_large",
                    "message": (
                        f"Uploaded file '{raw_name}' exceeds maximum allowed size "
                        f"({round(max_bytes / (1024 * 1024), 2)} MB)."
                    ),
                    "details": {
                        "filename": raw_name,
                        "max_bytes": max_bytes,
                        "received_bytes": total_bytes,
                    },
                },
            )
        chunks.append(chunk)

    file_bytes = b"".join(chunks)
    if len(file_bytes) == 0:
        return JSONResponse(
            status_code=422,
            content={
                "error": "data_quality_error",
                "message": f"Uploaded file '{raw_name}' is empty (0 bytes).",
                "quality_summary": None,
            },
        )

    chosen_format = export_query if export_query is not None else export_format

    result = registry.run_unseen_batch(
        snap.domain_id,
        file_bytes=file_bytes,
        filename=raw_name,
        sheet_name=sheet_name,
        column_mapping=parsed_mapping,
        source_timezone=source_timezone,
    )

    if chosen_format == "csv":
        return Response(
            content=result["exports"]["csv"],
            media_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="{snap.domain_id}_unseen_results.csv"'
            },
        )

    return UnseenRunResponse(
        meta=ResponseMeta(**result["meta"]),
        run_id=result["run_id"],
        domain_id=result["domain_id"],
        label=result["label"],
        parent_domain=result["parent_domain"],
        created_at=result["created_at"],
        n_cases=result["n_cases"],
        baseline_version=result["baseline_version"],
        is_unseen=result["is_unseen"],
        rows=result["rows"],
        quality_summary=result["quality_summary"],
        batch_summary=result["batch_summary"],
        exports=result["exports"],
    )


@router.delete("/unseen/{run_id}", response_model=DeleteUnseenResponse)
def delete_unseen_batch_endpoint(
    run_id: str,
    registry: DomainRegistry = Depends(get_registry),
) -> DeleteUnseenResponse:
    """Remove a registered unseen batch run from memory and JSON persistence."""
    res = registry.delete_unseen_run(run_id)
    return DeleteUnseenResponse(**res)

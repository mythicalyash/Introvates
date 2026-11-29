"""JSON persistence helpers for registered unseen batch runs (outside engine)."""

from __future__ import annotations

import datetime as dt
import logging
import math
import os
from pathlib import Path
from typing import Any

import pandas as pd

from ingest import CANONICAL_COLUMNS, IngestionResult, QualitySummary, QuarantineEntry
from profile import DomainProfile

logger = logging.getLogger("innovedam.unseen_store")

DEFAULT_MAX_UNSEEN_RUNS = 10


def resolve_default_unseen_dir() -> Path:
    """Resolve persisted unseen runs directory from INNOVEDAM_UNSEEN_DIR or backend/artifacts/unseen."""
    env = os.environ.get("INNOVEDAM_UNSEEN_DIR", "").strip()
    if env:
        return Path(env).expanduser().resolve()
    return Path(__file__).resolve().parents[1] / "artifacts" / "unseen"


def resolve_max_unseen_runs(override: int | None = None) -> int:
    """Resolve max stored unseen runs from override or INNOVEDAM_MAX_UNSEEN_RUNS (default 10)."""
    if override is not None:
        return max(1, int(override))
    raw = os.environ.get("INNOVEDAM_MAX_UNSEEN_RUNS", "").strip()
    if not raw:
        return DEFAULT_MAX_UNSEEN_RUNS
    try:
        return max(1, int(raw))
    except ValueError:
        return DEFAULT_MAX_UNSEEN_RUNS


def normalize_unseen_ids(run_or_domain_id: str) -> tuple[str, str]:
    """Normalize run_id or 'unseen-<run_id>' cleanly into (run_id, domain_id)."""
    clean = run_or_domain_id.strip()
    if clean.startswith("unseen-"):
        return clean[len("unseen-") :], clean
    return clean, f"unseen-{clean}"


def _json_safe_cell(val: Any) -> Any:
    if val is None or val is pd.NA or val is pd.NaT:
        return None
    if isinstance(val, float) and math.isnan(val):
        return None
    if isinstance(val, pd.Timestamp):
        ts = val.tz_convert("UTC") if val.tzinfo is not None else val.tz_localize("UTC")
        return ts.isoformat()
    if isinstance(val, dt.datetime):
        return val.isoformat()
    if isinstance(val, dt.date):
        return val.isoformat()
    if isinstance(val, (bool, int, str, dict, list)):
        return val
    if isinstance(val, float):
        return int(val) if val.is_integer() else val
    return str(val)


def _serialize_dataframe(df: pd.DataFrame | None) -> dict[str, Any] | None:
    if df is None:
        return None
    ts_cols = [
        str(col)
        for col in df.columns
        if pd.api.types.is_datetime64_any_dtype(df[col])
        or any(isinstance(v, (pd.Timestamp, dt.datetime)) for v in df[col].dropna().tolist()[:5])
    ]
    rows: list[dict[str, Any]] = []
    for rec in df.to_dict(orient="records"):
        rows.append({str(k): _json_safe_cell(v) for k, v in rec.items()})
    return {
        "columns": [str(c) for c in df.columns],
        "timestamp_columns": ts_cols,
        "rows": rows,
    }


def _deserialize_dataframe(payload: dict[str, Any] | None) -> pd.DataFrame | None:
    if payload is None:
        return None
    cols = list(payload.get("columns", []))
    rows = list(payload.get("rows", []))
    df = pd.DataFrame(rows, columns=cols) if cols else pd.DataFrame(rows)
    for ts_col in payload.get("timestamp_columns", []):
        if ts_col in df.columns:
            df[ts_col] = pd.to_datetime(df[ts_col], utc=True, errors="coerce")
    return df


def serialize_ingestion_result(ingestion: IngestionResult) -> dict[str, Any]:
    """Serialize canonical IngestionResult into a JSON-compatible dictionary."""
    ev_rows: list[dict[str, Any]] = []
    if len(ingestion.events) > 0:
        for rec in ingestion.events.to_dict(orient="records"):
            ev_rows.append(
                {
                    "event_id": rec.get("event_id"),
                    "case_id": rec.get("case_id"),
                    "activity": rec.get("activity"),
                    "timestamp": _json_safe_cell(rec.get("timestamp")),
                    "resource": rec.get("resource"),
                    "lifecycle": rec.get("lifecycle"),
                    "attributes": rec.get("attributes") if isinstance(rec.get("attributes"), dict) else {},
                }
            )
    return {
        "events": ev_rows,
        "cases": _serialize_dataframe(ingestion.cases),
        "employees": _serialize_dataframe(ingestion.employees),
        "quality_summary": ingestion.quality.to_dict(),
    }


def deserialize_ingestion_result(
    payload: dict[str, Any],
    *,
    profile: DomainProfile,
) -> IngestionResult:
    """Rebuild canonical IngestionResult from persisted JSON using the parent DomainProfile."""
    ev_rows = list(payload.get("events", []))
    if ev_rows:
        events_df = pd.DataFrame(ev_rows)
        for col in CANONICAL_COLUMNS:
            if col not in events_df.columns:
                events_df[col] = None
        events_df = events_df[list(CANONICAL_COLUMNS)].copy()
    else:
        events_df = pd.DataFrame(columns=list(CANONICAL_COLUMNS))
    events_df["timestamp"] = pd.to_datetime(events_df["timestamp"], utc=True)

    q_raw = dict(payload.get("quality_summary", {}))
    quarantined = [
        QuarantineEntry(
            row_ref=str(entry.get("row_ref", "")),
            reasons=[str(r) for r in entry.get("reasons", [])],
            raw_values=dict(entry.get("raw_values", {})),
        )
        for entry in q_raw.get("quarantined_rows", [])
    ]
    quality = QualitySummary(
        source_file=str(q_raw.get("source_file", "unseen_upload")),
        file_format=str(q_raw.get("file_format", "csv")),
        domain_id=q_raw.get("domain_id"),
        timezone_used=str(q_raw.get("timezone_used", "UTC")),
        timezone_source=str(q_raw.get("timezone_source", "assumption:UTC_fallback")),
        sheet_selected=str(q_raw.get("sheet_selected", "")),
        cases_sheet_selected=q_raw.get("cases_sheet_selected"),
        resource_sheet_selected=q_raw.get("resource_sheet_selected"),
        column_mapping=dict(q_raw.get("column_mapping", {})),
        detection_confidence=dict(q_raw.get("detection_confidence", {})),
        detection_reasons=dict(q_raw.get("detection_reasons", {})),
        tie_break_rule=str(q_raw.get("tie_break_rule", "")),
        counts=dict(q_raw.get("counts", {})),
        dropped_duplicate_row_refs=list(q_raw.get("dropped_duplicate_row_refs", [])),
        quarantined_rows=quarantined,
        warnings=list(q_raw.get("warnings", [])),
    )

    return IngestionResult(
        events=events_df,
        quality=quality,
        cases=_deserialize_dataframe(payload.get("cases")),
        employees=_deserialize_dataframe(payload.get("employees")),
        profile=profile,
    )


def save_unseen_run_json(unseen_dir: Path, record: dict[str, Any]) -> Path:
    """Atomically write an unseen run record to <unseen_dir>/unseen-<run_id>.json."""
    import json

    unseen_dir.mkdir(parents=True, exist_ok=True)
    domain_id = str(record["domain_id"])
    target = unseen_dir / f"{domain_id}.json"
    tmp_target = unseen_dir / f".{domain_id}.{os.getpid()}.tmp"
    tmp_target.write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp_target.replace(target)
    return target


def load_unseen_run_records(unseen_dir: Path) -> list[dict[str, Any]]:
    """Load persisted unseen run JSON files sorted by (created_at, domain_id)."""
    import json

    if not unseen_dir.exists() or not unseen_dir.is_dir():
        return []
    records: list[dict[str, Any]] = []
    for path in sorted(unseen_dir.glob("unseen-*.json")):
        if not path.is_file():
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict) and data.get("domain_id") and data.get("parent_domain"):
                records.append(data)
        except Exception as exc:
            logger.warning("Skipping corrupt persisted unseen run at %s (%s)", path, type(exc).__name__)
    records.sort(
        key=lambda r: (
            str(r.get("created_at", "")),
            int(r.get("created_seq", 0)),
            str(r.get("domain_id", "")),
        )
    )
    return records


def enforce_unseen_retention_limit(unseen_dir: Path, max_runs: int) -> list[str]:
    """Delete oldest persisted unseen runs beyond max_runs; return evicted domain_ids."""
    records = load_unseen_run_records(unseen_dir)
    if len(records) <= max_runs:
        return []
    excess = len(records) - max_runs
    evicted: list[str] = []
    for rec in records[:excess]:
        did = str(rec["domain_id"])
        target = unseen_dir / f"{did}.json"
        try:
            target.unlink(missing_ok=True)
            evicted.append(did)
        except OSError as exc:
            logger.warning("Failed removing evicted unseen run %s: %s", target, exc)
    return evicted


def delete_unseen_run_file(unseen_dir: Path, domain_id: str) -> bool:
    """Delete a persisted unseen run JSON file if present."""
    target = unseen_dir / f"{domain_id}.json"
    if target.exists():
        target.unlink()
        return True
    return False

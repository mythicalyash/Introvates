"""Domain-agnostic workbook and CSV ingestion into a canonical event table.

Sheets and columns are discovered via content signals plus the parsed
DomainProfile/Readme metadata without hardcoded column or activity literals.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import datetime as dt
import hashlib
import json
import math
import os
from pathlib import Path
import re
from typing import Any
from zoneinfo import ZoneInfo

import openpyxl
from openpyxl.utils.datetime import CALENDAR_WINDOWS_1900, from_excel
import pandas as pd

from profile import DomainProfile, load_domain_profile

CANONICAL_COLUMNS: tuple[str, ...] = (
    "event_id",
    "case_id",
    "activity",
    "timestamp",
    "resource",
    "lifecycle",
    "attributes",
)

REQUIRED_FIELDS: tuple[str, ...] = ("case_id", "activity", "timestamp")
CONFIDENCE_THRESHOLD = 0.70
AMBIGUITY_MARGIN = 0.12

_EXCEL_SERIAL_MIN = 20000.0
_EXCEL_SERIAL_MAX = 80000.0
_PURE_DIGITS_RE = re.compile(r"^\d+$")
_SERIAL_STR_RE = re.compile(r"^\d{5}(?:\.\d+)?$")
_ID_CODE_RE = re.compile(r"^(?=.*\d)[A-Za-z0-9._:/-]{2,48}$")
_DATE_HINT_RE = re.compile(r"[-/:T]")


def _norm(value: Any) -> str:
    """Normalize arbitrary strings for case-insensitive comparisons."""
    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value).strip()).casefold()


def _is_blank(value: Any) -> bool:
    """Return True when a cell value is None, NaN, NaT, or whitespace-only."""
    if value is None:
        return True
    if isinstance(value, float) and math.isnan(value):
        return True
    if value is pd.NA or value is pd.NaT:
        return True
    return str(value).strip() == ""


def _json_safe_value(value: Any) -> Any:
    """Convert raw Python/pandas values into deterministic JSON-safe values."""
    if _is_blank(value):
        return None
    if isinstance(value, pd.Timestamp):
        return value.isoformat()
    if isinstance(value, dt.datetime):
        return value.isoformat()
    if isinstance(value, dt.date):
        return value.isoformat()
    if isinstance(value, (bool, int, str)):
        return value
    if isinstance(value, float):
        return int(value) if value.is_integer() else value
    return str(value)


@dataclass(frozen=True)
class ColumnCandidate:
    """Scored column mapping candidate surfaced for UI confirmation."""

    column: str
    confidence: float
    reasons: list[str]
    sample_values: list[str]


class SchemaDetectionError(ValueError):
    """Structured error raised when sheet or column confidence is insufficient."""

    def __init__(
        self,
        message: str,
        *,
        ambiguous_fields: list[str],
        field_confidences: dict[str, float],
        candidates_by_field: dict[str, list[ColumnCandidate]],
        sheet_candidates: list[dict[str, Any]],
    ) -> None:
        super().__init__(message)
        self.ambiguous_fields = ambiguous_fields
        self.field_confidences = field_confidences
        self.candidates_by_field = candidates_by_field
        self.sheet_candidates = sheet_candidates

    def to_dict(self) -> dict[str, Any]:
        """Serialize structured error payload for API/UI mapping confirmation."""
        return {
            "error": "schema_detection_low_confidence",
            "message": str(self),
            "ambiguous_fields": list(self.ambiguous_fields),
            "field_confidences": dict(self.field_confidences),
            "candidates_by_field": {
                k: [asdict(c) for c in v]
                for k, v in self.candidates_by_field.items()
            },
            "sheet_candidates": list(self.sheet_candidates),
        }


@dataclass(frozen=True)
class QuarantineEntry:
    """Invalid input row captured with source row reference and failure reasons."""

    row_ref: str
    reasons: list[str]
    raw_values: dict[str, Any]


@dataclass
class QualitySummary:
    """Data-quality and provenance summary emitted alongside canonical events."""

    source_file: str
    file_format: str
    domain_id: str | None
    timezone_used: str
    timezone_source: str
    sheet_selected: str
    cases_sheet_selected: str | None
    resource_sheet_selected: str | None
    column_mapping: dict[str, str | None]
    detection_confidence: dict[str, float]
    detection_reasons: dict[str, list[str]]
    tie_break_rule: str
    counts: dict[str, int]
    dropped_duplicate_row_refs: list[str] = field(default_factory=list)
    quarantined_rows: list[QuarantineEntry] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Convert summary to a deterministic plain JSON-serializable dict."""
        return asdict(self)

    def to_json(self, indent: int = 2) -> str:
        """Serialize summary to deterministic JSON."""
        return json.dumps(self.to_dict(), indent=indent, ensure_ascii=False)


@dataclass
class IngestionResult:
    """Output bundle containing canonical UTC event table and quality metadata."""

    events: pd.DataFrame
    quality: QualitySummary
    cases: pd.DataFrame | None
    employees: pd.DataFrame | None
    profile: DomainProfile | None


def _parse_single_timestamp(
    raw_val: Any,
    *,
    excel_epoch: dt.datetime,
    assume_tz: str,
) -> pd.Timestamp | None:
    """Parse native datetime, Excel serial number, or mixed date string into UTC."""
    if _is_blank(raw_val) or isinstance(raw_val, bool):
        return None

    parsed_dt: pd.Timestamp | None = None

    if isinstance(raw_val, pd.Timestamp):
        parsed_dt = raw_val
    elif isinstance(raw_val, dt.datetime):
        parsed_dt = pd.Timestamp(raw_val)
    elif isinstance(raw_val, dt.date):
        parsed_dt = pd.Timestamp(dt.datetime(raw_val.year, raw_val.month, raw_val.day))
    elif isinstance(raw_val, (int, float)):
        num = float(raw_val)
        if _EXCEL_SERIAL_MIN <= num <= _EXCEL_SERIAL_MAX:
            conv = from_excel(num, epoch=excel_epoch)
            if isinstance(conv, dt.datetime):
                parsed_dt = pd.Timestamp(conv)
            elif isinstance(conv, dt.date):
                parsed_dt = pd.Timestamp(dt.datetime(conv.year, conv.month, conv.day))
        else:
            return None
    else:
        text = str(raw_val).strip()
        if not text:
            return None
        if _SERIAL_STR_RE.match(text):
            num = float(text)
            if _EXCEL_SERIAL_MIN <= num <= _EXCEL_SERIAL_MAX:
                conv = from_excel(num, epoch=excel_epoch)
                if isinstance(conv, dt.datetime):
                    parsed_dt = pd.Timestamp(conv)
        if parsed_dt is None:
            if _PURE_DIGITS_RE.match(text) or not _DATE_HINT_RE.search(text):
                # Avoid misinterpreting plain words or short integers as timestamps.
                if not re.match(r"^[A-Za-z]{3,9}\s+\d{1,2},\s*\d{4}", text):
                    return None
            try:
                parsed_dt = pd.Timestamp(text)
            except Exception:
                for fmt in (
                    "%Y-%m-%d %H:%M:%S",
                    "%Y-%m-%d %H:%M",
                    "%d/%m/%Y %H:%M:%S",
                    "%d/%m/%Y %H:%M",
                    "%m/%d/%Y %H:%M:%S",
                    "%m/%d/%Y %H:%M",
                    "%d-%m-%Y %H:%M:%S",
                    "%d-%m-%Y %H:%M",
                ):
                    try:
                        parsed_dt = pd.Timestamp(dt.datetime.strptime(text, fmt))
                        break
                    except ValueError:
                        continue

    if parsed_dt is None or pd.isna(parsed_dt):
        return None
    if parsed_dt.tzinfo is None:
        return parsed_dt.tz_localize(ZoneInfo(assume_tz)).tz_convert("UTC")
    return parsed_dt.tz_convert("UTC")


def _timestamp_parse_rate(
    series: pd.Series, *, excel_epoch: dt.datetime, assume_tz: str
) -> float:
    """Measure fraction of non-blank values parseable as plausible timestamps."""
    non_blank = [v for v in series.tolist() if not _is_blank(v)]
    if not non_blank:
        return 0.0
    sample = non_blank if len(non_blank) <= 250 else non_blank[:250]
    ok = sum(
        1
        for v in sample
        if _parse_single_timestamp(v, excel_epoch=excel_epoch, assume_tz=assume_tz) is not None
    )
    return ok / len(sample)


def _is_metadata_sheet(df: pd.DataFrame, sheet_name: str, profile: DomainProfile | None) -> bool:
    """Detect whether an Excel sheet is a rule/metadata sheet rather than tabular log data."""
    if profile is not None:
        refs = " ".join(profile.source_of_each_field.values())
        if f"workbook:{sheet_name}!" in refs:
            return True
    if len(df.columns) <= 2:
        # Small 2-column key/value sheets (e.g., Readme or Policies) are metadata.
        first_col = [_norm(v) for v in df.iloc[:, 0].dropna().tolist()[:15]]
        if any("purpose" in x or "time convention" in x or "rule" in x for x in first_col):
            return True
    cols_norm = {_norm(c) for c in df.columns}
    if {"route", "sequence", "activity"}.issubset(cols_norm) or {"rule", "description"}.issubset(cols_norm):
        return True
    return False


def _read_excel_tables(path: Path) -> tuple[dict[str, pd.DataFrame], dict[str, list[int]], dt.datetime]:
    """Load all non-empty worksheets preserving raw Python cell types and 1-based row numbers."""
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        excel_epoch = wb.epoch or CALENDAR_WINDOWS_1900
        tables: dict[str, pd.DataFrame] = {}
        row_nums: dict[str, list[int]] = {}
        for sheet_name in wb.sheetnames:
            ws = wb[sheet_name]
            iter_rows = list(ws.iter_rows(values_only=True))
            if not iter_rows:
                continue
            header_idx: int | None = None
            headers: list[str] = []
            for r_i, raw_r in enumerate(iter_rows, start=1):
                if any(not _is_blank(x) for x in raw_r):
                    header_idx = r_i
                    headers = [
                        str(x).strip() if not _is_blank(x) else f"col_{c_i}"
                        for c_i, x in enumerate(raw_r)
                    ]
                    break
            if header_idx is None:
                continue
            data_rows: list[list[Any]] = []
            excel_rows: list[int] = []
            width = len(headers)
            for r_i, raw_r in enumerate(iter_rows[header_idx:], start=header_idx + 1):
                vals = list(raw_r[:width]) + [None] * max(0, width - len(raw_r))
                if any(not _is_blank(x) for x in vals):
                    data_rows.append(vals)
                    excel_rows.append(r_i)
            df = pd.DataFrame(data_rows, columns=headers)
            tables[sheet_name] = df
            row_nums[sheet_name] = excel_rows
        return tables, row_nums, excel_epoch
    finally:
        wb.close()


def _read_csv_table(path: Path) -> tuple[pd.DataFrame, list[int]]:
    """Load a CSV file preserving raw string values and 1-based file row numbers."""
    df = pd.read_csv(path, dtype=object, keep_default_na=True)
    df.columns = [str(c).strip() for c in df.columns]
    file_rows = list(range(2, len(df) + 2))
    return df, file_rows


def _extract_profile_vocab(profile: DomainProfile | None) -> dict[str, Any]:
    """Pull expected sets and token hints dynamically from DomainProfile."""
    sop_activities: set[str] = set()
    auth_values: set[str] = set()
    lifecycle_markers: set[str] = set()
    start_marker: str | None = None
    complete_marker: str | None = None
    sort_key: str | None = None
    pairing_keys: list[str] = []
    first_anchor: str | None = None

    if profile is not None:
        if profile.standard_paths:
            for rt in profile.standard_paths:
                for st in rt.steps:
                    sop_activities.add(_norm(st.activity))
        if profile.authorized_alternatives:
            for alt in profile.authorized_alternatives:
                for st in alt.steps:
                    sop_activities.add(_norm(st.activity))
                if alt.authorization_rule:
                    auth_values.add(_norm(alt.authorization_rule.condition_value))
        if profile.lifecycle_definition:
            start_marker = profile.lifecycle_definition.start_marker
            complete_marker = profile.lifecycle_definition.complete_marker
            lifecycle_markers = {_norm(start_marker), _norm(complete_marker)}
            sort_key = _norm(profile.lifecycle_definition.sort_key)
            pairing_keys = [_norm(k) for k in profile.lifecycle_definition.pairing_keys]
        if profile.wait_definition and profile.wait_definition.first_step_anchor:
            first_anchor = _norm(profile.wait_definition.first_step_anchor)

    return {
        "sop_activities": sop_activities,
        "auth_values": auth_values,
        "lifecycle_markers": lifecycle_markers,
        "start_marker": start_marker,
        "complete_marker": complete_marker,
        "sort_key": sort_key,
        "pairing_keys": pairing_keys,
        "first_anchor": first_anchor,
    }


def _select_sheets(
    tables: dict[str, pd.DataFrame],
    profile: DomainProfile | None,
    *,
    excel_epoch: dt.datetime,
    assume_tz: str,
    sheet_override: str | None,
) -> tuple[str, str | None, str | None, list[dict[str, Any]]]:
    """Identify event log, cases, and resource directory sheets via content signals."""
    data_sheets = {
        name: df
        for name, df in tables.items()
        if not _is_metadata_sheet(df, name, profile) and len(df) > 0
    }
    if not data_sheets:
        raise SchemaDetectionError(
            "No tabular data sheets found in workbook.",
            ambiguous_fields=["sheet"],
            field_confidences={"sheet": 0.0},
            candidates_by_field={},
            sheet_candidates=[],
        )

    vocab = _extract_profile_vocab(profile)
    sop_acts = vocab["sop_activities"]
    lc_markers = vocab["lifecycle_markers"]
    auth_vals = vocab["auth_values"]

    sheet_profiles: list[dict[str, Any]] = []
    for name, df in data_sheets.items():
        n_rows = len(df)
        has_ts = False
        has_sop = False
        has_lc = False
        has_auth = False
        unique_key_cols: list[str] = []
        repeating_id_cols: list[str] = []

        for col in df.columns:
            s = df[col]
            non_blank = [v for v in s.tolist() if not _is_blank(v)]
            if not non_blank:
                continue
            ts_rate = _timestamp_parse_rate(s, excel_epoch=excel_epoch, assume_tz=assume_tz)
            if ts_rate >= 0.85:
                has_ts = True
                continue
            norm_vals = [_norm(v) for v in non_blank]
            nunique = len(set(norm_vals))
            unique_ratio = nunique / len(norm_vals)

            if sop_acts and sum(1 for v in norm_vals if v in sop_acts) / len(norm_vals) >= 0.60:
                has_sop = True
            if lc_markers and set(norm_vals).issubset(lc_markers) and nunique == 2:
                has_lc = True
            if auth_vals and any(v in auth_vals for v in norm_vals):
                has_auth = True

            is_id_token = bool(non_blank) and all(
                _ID_CODE_RE.match(str(v).strip()) for v in non_blank[:30]
            )
            if (unique_ratio >= 0.99 and n_rows >= 2) or (
                n_rows == 1 and len(norm_vals) == 1 and is_id_token
            ):
                unique_key_cols.append(col)
            elif 1 <= nunique < n_rows and (len(norm_vals) / nunique) >= 1.8:
                if any(_ID_CODE_RE.match(str(v).strip()) for v in non_blank[:30]):
                    repeating_id_cols.append(col)

        event_score = 0.0
        if has_ts:
            event_score += 0.35
        if repeating_id_cols:
            event_score += 0.25
        if has_sop:
            event_score += 0.25
        if has_lc:
            event_score += 0.15
        if n_rows >= 100:
            event_score += 0.05

        sheet_profiles.append(
            {
                "sheet": name,
                "rows": n_rows,
                "cols": len(df.columns),
                "has_ts": has_ts,
                "has_sop": has_sop,
                "has_lc": has_lc,
                "has_auth": has_auth,
                "unique_key_cols": unique_key_cols,
                "repeating_id_cols": repeating_id_cols,
                "event_score": round(min(event_score, 1.0), 4),
            }
        )

    sheet_profiles.sort(key=lambda sp: (-sp["event_score"], -sp["rows"], sp["sheet"]))

    if sheet_override is not None:
        if sheet_override not in tables:
            raise SchemaDetectionError(
                f"Specified sheet {sheet_override!r} not found in workbook.",
                ambiguous_fields=["sheet"],
                field_confidences={"sheet": 0.0},
                candidates_by_field={},
                sheet_candidates=sheet_profiles,
            )
        event_sheet = sheet_override
    elif len(sheet_profiles) == 1:
        event_sheet = sheet_profiles[0]["sheet"]
    else:
        top = sheet_profiles[0]
        second = sheet_profiles[1]
        if top["event_score"] < CONFIDENCE_THRESHOLD or (top["event_score"] - second["event_score"]) < 0.05:
            raise SchemaDetectionError(
                "Unable to unambiguously select the event table sheet.",
                ambiguous_fields=["sheet"],
                field_confidences={"sheet": top["event_score"]},
                candidates_by_field={},
                sheet_candidates=sheet_profiles,
            )
        event_sheet = top["sheet"]

    df_ev = tables[event_sheet]
    ev_col_sets = {
        col: {str(v).strip() for v in df_ev[col].tolist() if not _is_blank(v)}
        for col in df_ev.columns
    }

    # Detect auxiliary Cases and Resource directory sheets via ID overlap + content signals.
    cases_sheet: str | None = None
    resource_sheet: str | None = None
    best_cases_score = 0.0
    best_res_score = 0.0

    for sp in sheet_profiles:
        sname = sp["sheet"]
        if sname == event_sheet:
            continue
        df_other = tables[sname]
        max_ev_overlap = 0.0
        for key_col in sp["unique_key_cols"]:
            other_ids = {str(v).strip() for v in df_other[key_col].tolist() if not _is_blank(v)}
            if not other_ids:
                continue
            for ev_vals in ev_col_sets.values():
                if not ev_vals:
                    continue
                overlap = len(other_ids & ev_vals) / max(len(other_ids), 1)
                if overlap > max_ev_overlap:
                    max_ev_overlap = overlap

        if max_ev_overlap < 0.50:
            continue

        if sp["has_ts"] or sp["has_auth"]:
            score = max_ev_overlap + (0.2 if sp["has_ts"] else 0.0) + (0.1 if sp["has_auth"] else 0.0)
            if score > best_cases_score:
                best_cases_score = score
                cases_sheet = sname
        else:
            score = max_ev_overlap + (0.1 if len(df_other) <= 100 else 0.0)
            if score > best_res_score:
                best_res_score = score
                resource_sheet = sname

    return event_sheet, cases_sheet, resource_sheet, sheet_profiles


def _sample_vals(series: pd.Series, limit: int = 3) -> list[str]:
    """Collect deterministic non-blank sample string representations."""
    seen: list[str] = []
    for v in series.tolist():
        if not _is_blank(v):
            sv = str(v).strip()
            if sv not in seen:
                seen.append(sv)
                if len(seen) >= limit:
                    break
    return seen


def _detect_columns(
    df_ev: pd.DataFrame,
    *,
    df_cases: pd.DataFrame | None,
    df_res: pd.DataFrame | None,
    profile: DomainProfile | None,
    excel_epoch: dt.datetime,
    assume_tz: str,
    column_mapping: dict[str, str] | None,
    sheet_candidates: list[dict[str, Any]],
) -> tuple[dict[str, str | None], dict[str, float], dict[str, list[str]], list[str]]:
    """Detect canonical columns purely from content signals + profile/auxiliary sheets."""
    vocab = _extract_profile_vocab(profile)
    sop_acts: set[str] = vocab["sop_activities"]
    lc_markers: set[str] = vocab["lifecycle_markers"]
    sort_key: str | None = vocab["sort_key"]
    pairing_keys: list[str] = vocab["pairing_keys"]

    cols = [str(c) for c in df_ev.columns]
    n_rows = len(df_ev)
    overrides = dict(column_mapping or {})

    # Precompute column content statistics.
    col_stats: dict[str, dict[str, Any]] = {}
    for col in cols:
        s = df_ev[col]
        non_blank = [v for v in s.tolist() if not _is_blank(v)]
        n_nb = len(non_blank)
        str_vals = [str(v).strip() for v in non_blank]
        norm_vals = [_norm(v) for v in non_blank]
        distinct_raw = set(str_vals)
        distinct_norm = set(norm_vals)
        ts_rate = _timestamp_parse_rate(s, excel_epoch=excel_epoch, assume_tz=assume_tz)
        numeric_rate = (
            sum(
                1
                for v in non_blank
                if isinstance(v, (int, float)) and not isinstance(v, bool)
                or re.match(r"^-?\d+(?:\.\d+)?$", str(v).strip())
            )
            / max(n_nb, 1)
        )
        id_code_rate = (
            sum(1 for v in str_vals[:200] if _ID_CODE_RE.match(v)) / max(min(n_nb, 200), 1)
        )
        avg_len = sum(len(v) for v in str_vals[:200]) / max(min(n_nb, 200), 1)
        has_spaces_rate = sum(1 for v in str_vals[:200] if " " in v) / max(min(n_nb, 200), 1)

        col_stats[col] = {
            "non_blank": n_nb,
            "str_set": distinct_raw,
            "norm_set": distinct_norm,
            "nunique": len(distinct_raw),
            "unique_ratio": len(distinct_raw) / max(n_nb, 1),
            "ts_rate": ts_rate,
            "numeric_rate": numeric_rate,
            "id_code_rate": id_code_rate,
            "avg_len": avg_len,
            "has_spaces_rate": has_spaces_rate,
            "samples": _sample_vals(s),
        }

    # Auxiliary key sets for cross-table overlap signals.
    cases_key_sets: list[set[str]] = []
    if df_cases is not None and len(df_cases) > 0:
        for c in df_cases.columns:
            vals = {str(v).strip() for v in df_cases[c].tolist() if not _is_blank(v)}
            if len(vals) / len(df_cases) >= 0.95:
                cases_key_sets.append(vals)

    res_key_sets: list[set[str]] = []
    if df_res is not None and len(df_res) > 0:
        for c in df_res.columns:
            vals = {str(v).strip() for v in df_res[c].tolist() if not _is_blank(v)}
            if len(vals) / len(df_res) >= 0.95:
                res_key_sets.append(vals)

    candidates_by_field: dict[str, list[ColumnCandidate]] = {}
    selected: dict[str, str | None] = {}
    confidences: dict[str, float] = {}
    reasons_map: dict[str, list[str]] = {}
    ambiguous: list[str] = []
    claimed: set[str] = set()
    warnings: list[str] = []

    def _apply_override(role: str) -> bool:
        if role in overrides and overrides[role] is not None:
            col = overrides[role]
            if col not in cols:
                raise SchemaDetectionError(
                    f"Mapped column {col!r} for role {role!r} does not exist in table.",
                    ambiguous_fields=[role],
                    field_confidences={role: 0.0},
                    candidates_by_field=candidates_by_field,
                    sheet_candidates=sheet_candidates,
                )
            selected[role] = col
            confidences[role] = 1.0
            reasons_map[role] = ["explicit_column_mapping"]
            claimed.add(col)
            return True
        return False

    def _pick_role(
        role: str,
        scored: list[ColumnCandidate],
        *,
        required: bool,
        allow_none_below: float | None = None,
    ) -> None:
        scored_sorted = sorted(scored, key=lambda c: (-c.confidence, c.column))
        candidates_by_field[role] = scored_sorted
        if not scored_sorted:
            if required:
                ambiguous.append(role)
                confidences[role] = 0.0
                reasons_map[role] = ["no_candidates"]
                selected[role] = None
            else:
                selected[role] = None
                confidences[role] = 0.0
                reasons_map[role] = ["not_present"]
            return

        top = scored_sorted[0]
        if allow_none_below is not None and top.confidence < allow_none_below:
            selected[role] = None
            confidences[role] = top.confidence
            reasons_map[role] = ["below_presence_threshold"]
            return

        margin_too_small = (
            len(scored_sorted) > 1
            and scored_sorted[1].confidence >= CONFIDENCE_THRESHOLD * 0.85
            and (top.confidence - scored_sorted[1].confidence) < AMBIGUITY_MARGIN
        )
        if top.confidence < CONFIDENCE_THRESHOLD or margin_too_small:
            if required or margin_too_small:
                ambiguous.append(role)
                selected[role] = None
                confidences[role] = top.confidence
                reasons_map[role] = list(top.reasons) + (["narrow_margin"] if margin_too_small else ["low_confidence"])
                return
            selected[role] = None
            confidences[role] = top.confidence
            reasons_map[role] = list(top.reasons) + ["optional_low_confidence"]
            return

        selected[role] = top.column
        confidences[role] = top.confidence
        reasons_map[role] = list(top.reasons)
        claimed.add(top.column)

    # 1. Timestamp
    if not _apply_override("timestamp"):
        ts_cands: list[ColumnCandidate] = []
        for col in cols:
            st = col_stats[col]
            if st["ts_rate"] <= 0.10:
                continue
            score = st["ts_rate"] * 0.94
            reasons = [f"ts_parse_rate={st['ts_rate']:.3f}"]
            if sort_key and _norm(col) == sort_key:
                score += 0.06
                reasons.append("matches_profile_sort_key")
            ts_cands.append(ColumnCandidate(col, round(min(score, 1.0), 4), reasons, st["samples"]))
        _pick_role("timestamp", ts_cands, required=True)

    # 2. Lifecycle (optional)
    if not _apply_override("lifecycle"):
        lc_cands: list[ColumnCandidate] = []
        for col in cols:
            if col in claimed:
                continue
            st = col_stats[col]
            if st["ts_rate"] >= 0.50 or st["non_blank"] == 0:
                continue
            if lc_markers and st["norm_set"].issubset(lc_markers) and 1 <= st["nunique"] <= 2:
                overlap = len(st["norm_set"] & lc_markers) / len(lc_markers)
                score = 0.65 + 0.35 * overlap
                lc_cands.append(
                    ColumnCandidate(
                        col,
                        round(score, 4),
                        ["matches_profile_lifecycle_markers"],
                        st["samples"],
                    )
                )
            elif not lc_markers and st["nunique"] == 2:
                vc = df_ev[col].dropna().astype(str).str.strip().str.casefold().value_counts()
                ratio = float(vc.min()) / float(vc.max()) if len(vc) == 2 and vc.max() > 0 else 0.0
                if st["norm_set"].issubset({"start", "complete", "completed", "begin", "end"}):
                    lc_cands.append(
                        ColumnCandidate(col, round(0.85 + 0.15 * ratio, 4), ["standard_lifecycle_tokens"], st["samples"])
                    )
        _pick_role("lifecycle", lc_cands, required=False, allow_none_below=0.70)

    # 3. Activity
    if not _apply_override("activity"):
        act_cands: list[ColumnCandidate] = []
        for col in cols:
            if col in claimed:
                continue
            st = col_stats[col]
            if st["ts_rate"] >= 0.50 or st["numeric_rate"] >= 0.80 or st["non_blank"] == 0:
                continue
            sop_mismatch_penalty = False
            if sop_acts:
                non_blank_norm = [_norm(v) for v in df_ev[col].tolist() if not _is_blank(v)]
                match_rate = sum(1 for v in non_blank_norm if v in sop_acts) / max(len(non_blank_norm), 1)
                if match_rate >= 0.50:
                    score = 0.55 + 0.45 * match_rate
                    act_cands.append(
                        ColumnCandidate(col, round(score, 4), [f"sop_vocab_match={match_rate:.3f}"], st["samples"])
                    )
                    continue
                if match_rate < 0.20:
                    sop_mismatch_penalty = True

            # Content-only fallback when profile has no SOP vocabulary.
            if st["nunique"] < 2 or st["unique_ratio"] > 0.45:
                continue
            avg_rep = st["non_blank"] / max(st["nunique"], 1)
            if avg_rep < 1.5:
                continue
            score = 0.42
            reasons: list[str] = [f"cardinality={st['nunique']}"]
            if 6 <= st["nunique"] <= 40:
                score += 0.30
                reasons.append("process_step_cardinality_6plus")
            elif 4 <= st["nunique"] <= 5:
                score += 0.20
                reasons.append("process_step_cardinality_4_5")
            elif 2 <= st["nunique"] <= 3:
                score += 0.15
                reasons.append("process_step_cardinality_2_3")
            if st["id_code_rate"] < 0.20:
                score += 0.15
                reasons.append("descriptive_labels")
            else:
                score -= 0.25
                reasons.append("code_id_penalty")
            if st["has_spaces_rate"] > 0.01:
                score += 0.05
                reasons.append("multi_word_labels")
            if sop_mismatch_penalty:
                score -= 0.35
                reasons.append("not_in_sop_vocab")
            if res_key_sets and any(len(st["str_set"] & rk) / max(len(rk), 1) >= 0.50 for rk in res_key_sets):
                score -= 0.40
                reasons.append("resource_dir_overlap_penalty")
            if cases_key_sets and any(len(st["str_set"] & ck) / max(len(ck), 1) >= 0.50 for ck in cases_key_sets):
                score -= 0.40
                reasons.append("cases_key_overlap_penalty")
            act_cands.append(ColumnCandidate(col, round(max(0.0, min(score, 1.0)), 4), reasons, st["samples"]))
        _pick_role("activity", act_cands, required=True)

    # 4. Event ID (optional: stable source row id, else synthesized hash)
    if not _apply_override("event_id"):
        dedup_n = max(len(df_ev.drop_duplicates()), 1)
        eid_cands: list[ColumnCandidate] = []
        for col in cols:
            if col in claimed:
                continue
            st = col_stats[col]
            if st["ts_rate"] >= 0.50 or st["non_blank"] == 0:
                continue
            uniq_vs_dedup = st["nunique"] / dedup_n
            if uniq_vs_dedup >= 0.98 and st["has_spaces_rate"] == 0.0 and st["avg_len"] <= 64:
                score = 0.70 + 0.25 * min(uniq_vs_dedup, 1.0) + (0.05 if st["id_code_rate"] >= 0.8 else 0.0)
                eid_cands.append(
                    ColumnCandidate(col, round(min(score, 1.0), 4), [f"row_uniqueness={uniq_vs_dedup:.3f}"], st["samples"])
                )
        _pick_role("event_id", eid_cands, required=False, allow_none_below=0.70)

    # 5. Case ID
    if not _apply_override("case_id"):
        case_cands: list[ColumnCandidate] = []
        act_col_selected = selected.get("activity")
        repeating_id_nunique = [
            col_stats[c]["nunique"]
            for c in cols
            if c not in claimed
            and col_stats[c]["ts_rate"] < 0.50
            and col_stats[c]["non_blank"] > 0
            and col_stats[c]["id_code_rate"] >= 0.80
            and not (col_stats[c]["unique_ratio"] >= 0.98 and n_rows >= 5)
            and not (col_stats[c]["numeric_rate"] >= 0.95 and col_stats[c]["nunique"] <= 30)
        ]
        max_rep_id_nunique = max(repeating_id_nunique) if repeating_id_nunique else 0
        strict_max_rep_id = repeating_id_nunique.count(max_rep_id_nunique) == 1 if max_rep_id_nunique else False

        # Measure per-entity activity diversity when activity column was already identified.
        mean_act_diversity: dict[str, float] = {}
        if act_col_selected is not None and act_col_selected in df_ev.columns:
            for c in cols:
                if c in claimed:
                    continue
                st_c = col_stats[c]
                if (
                    st_c["ts_rate"] >= 0.50
                    or st_c["non_blank"] == 0
                    or (st_c["numeric_rate"] >= 0.95 and st_c["nunique"] <= 30)
                    or (st_c["unique_ratio"] >= 0.98 and n_rows >= 5)
                ):
                    continue
                tmp = df_ev[[c, act_col_selected]].copy()
                tmp = tmp[~tmp[c].map(_is_blank) & ~tmp[act_col_selected].map(_is_blank)]
                if len(tmp) > 0:
                    tmp["_cid_norm"] = tmp[c].astype(str).str.strip()
                    tmp["_act_norm"] = tmp[act_col_selected].astype(str).str.strip()
                    mean_act_diversity[c] = float(tmp.groupby("_cid_norm")["_act_norm"].nunique().mean())

        top_div_val = max(mean_act_diversity.values()) if mean_act_diversity else 0.0
        second_div_val = (
            sorted(mean_act_diversity.values(), reverse=True)[1]
            if len(mean_act_diversity) >= 2
            else 0.0
        )
        clear_div_leader = (
            top_div_val >= 2.0
            and (len(mean_act_diversity) == 1 or top_div_val >= second_div_val * 1.25)
        )

        for col in cols:
            if col in claimed:
                continue
            st = col_stats[col]
            if st["ts_rate"] >= 0.50 or st["non_blank"] == 0:
                continue
            # Check Cases auxiliary table overlap first.
            best_overlap = 0.0
            if cases_key_sets:
                for ck in cases_key_sets:
                    ov = len(st["str_set"] & ck) / max(len(ck), 1)
                    if ov > best_overlap:
                        best_overlap = ov

            if best_overlap >= 0.70:
                score = 0.60 + 0.40 * best_overlap
                reasons = [f"cases_sheet_overlap={best_overlap:.3f}"]
                if pairing_keys and _norm(col) in pairing_keys:
                    score = min(1.0, score + 0.05)
                    reasons.append("matches_profile_pairing_key")
                case_cands.append(ColumnCandidate(col, round(score, 4), reasons, st["samples"]))
                continue

            if cases_key_sets and best_overlap < 0.20:
                # Another column joins to Cases; non-matching ID columns are auxiliary/resource keys.
                has_cases_join = any(
                    max(
                        (len(col_stats[c]["str_set"] & ck) / max(len(ck), 1) for ck in cases_key_sets),
                        default=0.0,
                    )
                    >= 0.70
                    for c in cols
                    if c not in claimed
                )
                if has_cases_join:
                    continue

            # Content-only fallback when Cases sheet absent.
            if st["numeric_rate"] >= 0.95 and st["nunique"] <= 30:
                # Small integer step counters (e.g., 1..10) are not case IDs.
                continue
            if st["unique_ratio"] >= 0.98 and n_rows >= 5:
                continue
            if res_key_sets and any(len(st["str_set"] & rk) / max(len(rk), 1) >= 0.70 for rk in res_key_sets):
                continue

            avg_events = st["non_blank"] / max(st["nunique"], 1)
            if avg_events < 1.2:
                continue
            score = 0.30
            reasons = [f"events_per_id={avg_events:.2f}"]
            if st["id_code_rate"] >= 0.80:
                score += 0.35
                reasons.append("id_token_pattern")
                div = mean_act_diversity.get(col)
                if clear_div_leader and div is not None:
                    if div == top_div_val:
                        score += 0.25
                        reasons.append(f"trace_activity_diversity_leader={div:.2f}")
                    else:
                        score -= 0.15
                        reasons.append(f"specialized_low_diversity={div:.2f}")
                elif strict_max_rep_id and st["nunique"] == max_rep_id_nunique:
                    score += 0.15
                    reasons.append("finest_repeating_id_granularity")
            if 1.5 <= avg_events <= 35:
                score += 0.15
                reasons.append("case_multiplicity_range")
            if st["nunique"] >= 10:
                score += 0.10
                reasons.append(f"distinct_entities={st['nunique']}")
            score = min(score, 0.92)
            if pairing_keys and _norm(col) in pairing_keys:
                score = min(1.0, score + 0.08)
                reasons.append("matches_profile_pairing_key")
            case_cands.append(ColumnCandidate(col, round(max(0.0, score), 4), reasons, st["samples"]))
        _pick_role("case_id", case_cands, required=True)

    # 6. Resource (optional if absent on minimal logs, ambiguous if competing actors)
    if not _apply_override("resource"):
        res_cands: list[ColumnCandidate] = []
        for col in cols:
            if col in claimed:
                continue
            st = col_stats[col]
            if st["ts_rate"] >= 0.50 or st["non_blank"] == 0:
                continue
            if st["numeric_rate"] >= 0.95 and st["nunique"] <= 30:
                continue

            best_overlap = 0.0
            if res_key_sets:
                for rk in res_key_sets:
                    ov = len(st["str_set"] & rk) / max(len(rk), 1)
                    if ov > best_overlap:
                        best_overlap = ov

            if best_overlap >= 0.70:
                score = 0.65 + 0.35 * best_overlap
                res_cands.append(
                    ColumnCandidate(col, round(score, 4), [f"resource_sheet_overlap={best_overlap:.3f}"], st["samples"])
                )
                continue

            if st["nunique"] < 2 or st["unique_ratio"] >= 0.95:
                continue
            score = 0.35
            reasons = [f"cardinality={st['nunique']}"]
            if st["id_code_rate"] >= 0.80:
                score += 0.35
                reasons.append("actor_id_pattern")
            if st["nunique"] >= 10:
                score += 0.15
                reasons.append("actor_level_cardinality")
            elif st["nunique"] <= 5:
                score -= 0.10
                reasons.append("coarse_grouping_cardinality")
            res_cands.append(ColumnCandidate(col, round(max(0.0, min(score, 1.0)), 4), reasons, st["samples"]))

        _pick_role("resource", res_cands, required=False, allow_none_below=0.50)
        if selected.get("resource") is None and "resource" not in ambiguous:
            warnings.append("no_resource_column_detected")

    if ambiguous:
        raise SchemaDetectionError(
            f"Low-confidence schema detection for fields: {', '.join(ambiguous)}",
            ambiguous_fields=ambiguous,
            field_confidences=confidences,
            candidates_by_field=candidates_by_field,
            sheet_candidates=sheet_candidates,
        )

    return selected, confidences, reasons_map, warnings


def _synthesize_event_id(case_id: str, activity: str, ts_iso: str, row_idx: int) -> str:
    """Create a deterministic event identifier hash when no source row ID exists."""
    payload = f"{case_id}|{activity}|{ts_iso}|{row_idx}".encode("utf-8")
    return f"evt_{hashlib.sha256(payload).hexdigest()[:16]}"


def _normalize_cases_table(
    df_cases: pd.DataFrame | None,
    *,
    excel_epoch: dt.datetime,
    assume_tz: str,
) -> pd.DataFrame | None:
    """Convert any timestamp-like columns in the auxiliary Cases table to UTC."""
    if df_cases is None:
        return None
    out = df_cases.copy()
    for col in out.columns:
        if _timestamp_parse_rate(out[col], excel_epoch=excel_epoch, assume_tz=assume_tz) >= 0.85:
            out[col] = [
                _parse_single_timestamp(v, excel_epoch=excel_epoch, assume_tz=assume_tz)
                for v in out[col].tolist()
            ]
    return out


def ingest_file(
    path: str | Path,
    *,
    profile: DomainProfile | None = None,
    sheet_name: str | None = None,
    column_mapping: dict[str, str] | None = None,
    source_timezone: str | None = None,
) -> IngestionResult:
    """Ingest an .xlsx workbook or .csv file into canonical UTC events and quality metadata."""
    file_path = Path(path)
    suffix = file_path.suffix.casefold()
    if suffix not in {".xlsx", ".csv"}:
        raise ValueError(f"Unsupported file type {file_path.suffix!r}; expected .xlsx or .csv")

    excel_epoch = CALENDAR_WINDOWS_1900
    loaded_profile = profile

    if suffix == ".xlsx":
        if loaded_profile is None:
            candidate_prof = load_domain_profile(file_path)
            if candidate_prof.domain_id is not None or candidate_prof.standard_paths is not None or candidate_prof.policies is not None:
                loaded_profile = candidate_prof
        tables, row_nums, excel_epoch = _read_excel_tables(file_path)
        file_format = "xlsx"
    else:
        csv_df, csv_rows = _read_csv_table(file_path)
        tables = {"csv": csv_df}
        row_nums = {"csv": csv_rows}
        file_format = "csv"

    if source_timezone is not None:
        assume_tz = source_timezone
        tz_source = "caller_override"
    elif loaded_profile is not None and loaded_profile.time_convention and loaded_profile.time_convention.timezone:
        assume_tz = loaded_profile.time_convention.timezone
        tz_source = f"workbook:{loaded_profile.time_convention.cell_ref}"
    else:
        assume_tz = "UTC"
        tz_source = "assumption:UTC_fallback"

    if file_format == "csv":
        event_sheet = "csv"
        cases_sheet = None
        resource_sheet = None
        sheet_candidates: list[dict[str, Any]] = [{"sheet": "csv", "rows": len(tables["csv"]), "cols": len(tables["csv"].columns), "event_score": 1.0}]
    else:
        event_sheet, cases_sheet, resource_sheet, sheet_candidates = _select_sheets(
            tables,
            loaded_profile,
            excel_epoch=excel_epoch,
            assume_tz=assume_tz,
            sheet_override=sheet_name,
        )

    df_ev_raw = tables[event_sheet]
    ev_row_nums = row_nums[event_sheet]
    df_cases_raw = tables[cases_sheet] if cases_sheet else None
    df_res_raw = tables[resource_sheet] if resource_sheet else None

    mapping, confidences, reasons_map, warnings = _detect_columns(
        df_ev_raw,
        df_cases=df_cases_raw,
        df_res=df_res_raw,
        profile=loaded_profile,
        excel_epoch=excel_epoch,
        assume_tz=assume_tz,
        column_mapping=column_mapping,
        sheet_candidates=sheet_candidates,
    )
    if tz_source == "assumption:UTC_fallback":
        warnings.append("naive_timestamps_assumed_UTC")

    case_col = mapping["case_id"]
    act_col = mapping["activity"]
    ts_col = mapping["timestamp"]
    res_col = mapping.get("resource")
    lc_col = mapping.get("lifecycle")
    eid_col = mapping.get("event_id")

    mapped_src_cols = {c for c in mapping.values() if c is not None}
    extra_cols = sorted(str(c) for c in df_ev_raw.columns if str(c) not in mapped_src_cols)

    # Extract lifecycle marker strings from profile if available.
    start_marker_norm = (
        _norm(loaded_profile.lifecycle_definition.start_marker)
        if loaded_profile and loaded_profile.lifecycle_definition
        else "start"
    )
    complete_marker_norm = (
        _norm(loaded_profile.lifecycle_definition.complete_marker)
        if loaded_profile and loaded_profile.lifecycle_definition
        else "complete"
    )

    quarantined: list[QuarantineEntry] = []
    valid_records: list[dict[str, Any]] = []

    raw_dicts = df_ev_raw.to_dict(orient="records")
    for src_idx, (excel_r, raw_row) in enumerate(zip(ev_row_nums, raw_dicts)):
        row_ref = f"{event_sheet}!row_{excel_r}"
        case_val = raw_row.get(case_col) if case_col else None
        act_val = raw_row.get(act_col) if act_col else None
        ts_raw = raw_row.get(ts_col) if ts_col else None

        bad_reasons: list[str] = []
        if _is_blank(case_val):
            bad_reasons.append("missing_case_id")
        if _is_blank(act_val):
            bad_reasons.append("missing_activity")
        ts_utc = _parse_single_timestamp(ts_raw, excel_epoch=excel_epoch, assume_tz=assume_tz)
        if ts_utc is None:
            bad_reasons.append("missing_or_invalid_timestamp")

        if bad_reasons:
            quarantined.append(
                QuarantineEntry(
                    row_ref=row_ref,
                    reasons=bad_reasons,
                    raw_values={str(k): _json_safe_value(v) for k, v in raw_row.items()},
                )
            )
            continue

        res_val = raw_row.get(res_col) if res_col else None
        lc_val = raw_row.get(lc_col) if lc_col else None
        eid_val = raw_row.get(eid_col) if eid_col else None

        lc_str = str(lc_val).strip() if not _is_blank(lc_val) else None
        if lc_str is not None:
            lc_n = _norm(lc_str)
            if lc_n == start_marker_norm:
                lc_rank = 0
            elif lc_n == complete_marker_norm:
                lc_rank = 1
            else:
                lc_rank = 2
        else:
            lc_rank = 0

        attrs = {c: _json_safe_value(raw_row.get(c)) for c in extra_cols}
        # Exact dedup signature across every source column value.
        dedup_sig = json.dumps(
            {str(k): _json_safe_value(v) for k, v in sorted(raw_row.items())},
            sort_keys=True,
            ensure_ascii=False,
        )

        valid_records.append(
            {
                "event_id": str(eid_val).strip() if not _is_blank(eid_val) else None,
                "case_id": str(case_val).strip(),
                "activity": str(act_val).strip(),
                "timestamp": ts_utc,
                "resource": str(res_val).strip() if not _is_blank(res_val) else None,
                "lifecycle": lc_str,
                "attributes": attrs,
                "_lifecycle_rank": lc_rank,
                "_source_row_idx": src_idx,
                "_row_ref": row_ref,
                "_dedup_sig": dedup_sig,
            }
        )

    # Drop exact duplicates deterministically (keep first occurrence).
    seen_sigs: set[str] = set()
    dedup_records: list[dict[str, Any]] = []
    dropped_dup_refs: list[str] = []
    for rec in valid_records:
        sig = rec["_dedup_sig"]
        if sig in seen_sigs:
            dropped_dup_refs.append(rec["_row_ref"])
            continue
        seen_sigs.add(sig)
        dedup_records.append(rec)

    tie_break_rule = (
        "case_id asc, timestamp (UTC) asc, "
        "lifecycle_rank (start=0, complete=1, other/absent=2) asc, "
        "original_row_order asc"
    )

    if dedup_records:
        df_clean = pd.DataFrame(dedup_records)
        df_clean = df_clean.sort_values(
            ["case_id", "timestamp", "_lifecycle_rank", "_source_row_idx"],
            kind="mergesort",
        ).reset_index(drop=True)

        # Synthesize hash event_id deterministically where missing.
        if eid_col is None or df_clean["event_id"].isna().any():
            synthesized = []
            for idx, row in df_clean.iterrows():
                if not _is_blank(row["event_id"]):
                    synthesized.append(row["event_id"])
                else:
                    synthesized.append(
                        _synthesize_event_id(
                            row["case_id"],
                            row["activity"],
                            row["timestamp"].isoformat(),
                            int(idx),
                        )
                    )
            df_clean["event_id"] = synthesized

        # Measure identical-timestamp ties inside a case.
        tie_sizes = df_clean.groupby(["case_id", "timestamp"]).size()
        ties = tie_sizes[tie_sizes > 1]
        tie_groups_count = int(len(ties))
        tie_rows_count = int(ties.sum()) if tie_groups_count else 0

        events_df = df_clean[list(CANONICAL_COLUMNS)].copy()
        events_df["timestamp"] = pd.to_datetime(events_df["timestamp"], utc=True)
    else:
        events_df = pd.DataFrame(columns=list(CANONICAL_COLUMNS))
        events_df["timestamp"] = pd.to_datetime(events_df["timestamp"], utc=True)
        tie_groups_count = 0
        tie_rows_count = 0

    cases_df = _normalize_cases_table(df_cases_raw, excel_epoch=excel_epoch, assume_tz=assume_tz)
    cases_count = len(cases_df) if cases_df is not None else int(events_df["case_id"].nunique())
    null_res_count = int(events_df["resource"].isna().sum()) if len(events_df) else 0

    quality = QualitySummary(
        source_file=file_path.name,
        file_format=file_format,
        domain_id=loaded_profile.domain_id if loaded_profile else None,
        timezone_used=assume_tz,
        timezone_source=tz_source,
        sheet_selected=event_sheet,
        cases_sheet_selected=cases_sheet,
        resource_sheet_selected=resource_sheet,
        column_mapping=mapping,
        detection_confidence=confidences,
        detection_reasons=reasons_map,
        tie_break_rule=tie_break_rule,
        counts={
            "raw_event_rows": len(df_ev_raw),
            "cases": cases_count,
            "cases_in_event_log": int(events_df["case_id"].nunique()) if len(events_df) else 0,
            "events": len(events_df),
            "exact_duplicates_dropped": len(dropped_dup_refs),
            "quarantined": len(quarantined),
            "timestamp_tie_groups_in_case": tie_groups_count,
            "timestamp_tie_rows_in_case": tie_rows_count,
            "null_resource_events": null_res_count,
        },
        dropped_duplicate_row_refs=dropped_dup_refs,
        quarantined_rows=quarantined,
        warnings=warnings,
    )

    return IngestionResult(
        events=events_df,
        quality=quality,
        cases=cases_df,
        employees=df_res_raw.copy() if df_res_raw is not None else None,
        profile=loaded_profile,
    )


def main() -> None:
    """Ingest all public PS-03 workbooks under ../data and print per-domain counts."""
    data_dir = Path(os.path.abspath(__file__)).parent.parent / "data"
    workbooks = sorted(p for p in data_dir.glob("*.xlsx") if p.is_file())
    summaries = [ingest_file(wb).quality.to_dict() for wb in workbooks]
    print(json.dumps(summaries, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()

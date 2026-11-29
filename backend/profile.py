"""Domain-agnostic workbook rule loader and opt-in profiler.

All domain rules, SOP steps, controls, and metric definitions are read directly
from the workbook. Missing definitions remain ``None`` tagged ``"missing"``
unless the caller explicitly invokes opt-in data inference.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import asdict, dataclass, field
import hashlib
import json
import os
from pathlib import Path
import re
from typing import Any

import openpyxl
from openpyxl.utils import get_column_letter
import pandas as pd

SCHEMA_VERSION = "1.0.0"
DEFAULT_PROFILE_VERSION = "v1"

VALID_EXACT_SOURCES = {"inferred", "assumption", "missing"}
WORKBOOK_SOURCE_PATTERN = re.compile(r"^workbook:[^!]+!.+$")

_TIMEZONE_ALIASES: dict[str, str] = {
    "IST": "Asia/Kolkata",
    "UTC": "UTC",
}

_UNIT_TOKENS: tuple[str, ...] = ("minutes", "seconds", "hours")


def _norm(value: Any) -> str:
    """Normalize text for case-insensitive header and key matching."""
    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value).strip()).casefold()


def _format_row_span(sheet: str, rows: list[int], max_col: int) -> str:
    """Format contiguous or disjoint row spans as an Excel range reference."""
    end_col = get_column_letter(max_col)
    if not rows:
        return f"{sheet}!A1"
    sorted_rows = sorted(set(rows))
    ranges: list[tuple[int, int]] = []
    start = prev = sorted_rows[0]
    for r in sorted_rows[1:]:
        if r == prev + 1:
            prev = r
        else:
            ranges.append((start, prev))
            start = prev = r
    ranges.append((start, prev))
    parts = [
        f"A{s}:{end_col}{e}" if s != e else f"A{s}:{end_col}{s}"
        for s, e in ranges
    ]
    return f"{sheet}!{','.join(parts)}"


def _format_cell_refs(sheet: str, refs: list[str]) -> str:
    """Join one or more sheet-local cell refs under a single sheet prefix."""
    return f"{sheet}!{','.join(refs)}"


def check_source_tag(tag: str) -> None:
    """Verify a provenance tag conforms to the allowed source grammar."""
    if tag in VALID_EXACT_SOURCES:
        return
    if WORKBOOK_SOURCE_PATTERN.match(tag):
        return
    raise ValueError(f"Invalid source_of_each_field tag: {tag!r}")


@dataclass(frozen=True)
class TimeConvention:
    """Timestamp timezone and duration unit specification parsed from Readme."""

    raw_text: str
    timezone: str | None
    duration_unit: str | None
    cell_ref: str


@dataclass(frozen=True)
class SopStep:
    """Single step row within a SOP route."""

    sequence: int
    activity: str
    control: str | None
    cell_ref: str | None = None


@dataclass(frozen=True)
class RouteSpec:
    """Ordered sequence of steps belonging to one SOP route."""

    route: str
    steps: list[SopStep]
    cell_ref: str | None = None


@dataclass(frozen=True)
class AuthorizationRule:
    """Policy rule gating validity of an alternative route."""

    rule_id: str | None
    raw_text: str
    condition_field: str
    condition_operator: str
    condition_value: str
    cell_ref: str


@dataclass(frozen=True)
class AuthorizedAlternative:
    """Authorized alternative SOP route paired with its policy gate."""

    route: str
    steps: list[SopStep]
    authorization_rule: AuthorizationRule | None
    cell_ref: str


@dataclass(frozen=True)
class ControlOccurrence:
    """Location of a control step inside a specific SOP route."""

    route: str
    sequence: int
    cell_ref: str


@dataclass(frozen=True)
class MandatoryControl:
    """Mandatory control activity extracted from the SOP table."""

    activity: str
    control: str
    occurrences: list[ControlOccurrence]


@dataclass(frozen=True)
class LifecycleDefinition:
    """Event lifecycle pairing specification parsed from Policies."""

    rule_id: str | None
    raw_text: str
    start_marker: str
    complete_marker: str
    pairing_keys: list[str]
    sort_key: str
    cell_ref: str


@dataclass(frozen=True)
class WaitDefinition:
    """Waiting-time formula parsed from Policies."""

    rule_id: str | None
    raw_text: str
    formula: str
    first_step_anchor: str | None
    unit: str | None
    cell_ref: str


@dataclass(frozen=True)
class ProcessingDefinition:
    """Processing-time definition when present or explicitly inferred."""

    rule_id: str | None
    raw_text: str
    formula: str
    pairing_keys: list[str]
    unit: str | None
    cell_ref: str | None


@dataclass(frozen=True)
class PolicyRule:
    """Verbatim policy row read from the Policies sheet."""

    rule_id: str
    description: str
    cell_ref: str


@dataclass(frozen=True)
class InferenceMetadata:
    """Audit metadata attached only when opt-in inference populates fields."""

    method: str
    n_total_cases: int
    n_complete_cases: int
    tie_break_rule: str
    fields_inferred: list[str]


@dataclass
class DomainProfile:
    """JSON-serializable, versioned process profile parsed from a workbook."""

    schema_version: str
    profile_version: str
    sop_digest: str | None
    domain_id: str | None
    time_convention: TimeConvention | None
    standard_paths: list[RouteSpec] | None
    authorized_alternatives: list[AuthorizedAlternative] | None
    mandatory_controls: list[MandatoryControl] | None
    approval_activities: list[str] | None
    terminal_activities: list[str] | None
    lifecycle_definition: LifecycleDefinition | None
    wait_definition: WaitDefinition | None
    processing_definition: ProcessingDefinition | None
    targets: list[dict[str, Any]] | dict[str, Any] | None
    cost_rates: list[dict[str, Any]] | dict[str, Any] | None
    policies: list[PolicyRule] | None
    inference_metadata: InferenceMetadata | None = None
    source_of_each_field: dict[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.verify_provenance()

    def verify_provenance(self) -> None:
        """Ensure every tracked field has a valid source and null/missing alignment."""
        tracked_fields = (
            "schema_version",
            "profile_version",
            "sop_digest",
            "domain_id",
            "time_convention",
            "standard_paths",
            "authorized_alternatives",
            "mandatory_controls",
            "approval_activities",
            "terminal_activities",
            "lifecycle_definition",
            "wait_definition",
            "processing_definition",
            "targets",
            "cost_rates",
            "policies",
        )
        for fname in tracked_fields:
            if fname not in self.source_of_each_field:
                raise ValueError(f"Missing provenance entry for field {fname!r}")
            src = self.source_of_each_field[fname]
            check_source_tag(src)
            val = getattr(self, fname)
            if src == "missing" and val is not None:
                raise ValueError(f"Field {fname!r} tagged 'missing' must be None")
            if src != "missing" and val is None:
                raise ValueError(f"Field {fname!r} with source {src!r} cannot be None")

    def to_dict(self) -> dict[str, Any]:
        """Convert profile into a plain JSON-serializable dictionary."""
        return asdict(self)

    def to_json(self, indent: int = 2) -> str:
        """Serialize profile deterministically to a JSON string."""
        return json.dumps(self.to_dict(), indent=indent, ensure_ascii=False)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> DomainProfile:
        """Reconstruct a DomainProfile from a plain JSON dictionary."""
        tc_raw = data.get("time_convention")
        tc = TimeConvention(**tc_raw) if tc_raw is not None else None

        std_raw = data.get("standard_paths")
        std_paths = (
            [
                RouteSpec(
                    route=r["route"],
                    cell_ref=r.get("cell_ref"),
                    steps=[SopStep(**s) for s in r["steps"]],
                )
                for r in std_raw
            ]
            if std_raw is not None
            else None
        )

        alt_raw = data.get("authorized_alternatives")
        alts = (
            [
                AuthorizedAlternative(
                    route=a["route"],
                    cell_ref=a["cell_ref"],
                    authorization_rule=(
                        AuthorizationRule(**a["authorization_rule"])
                        if a.get("authorization_rule") is not None
                        else None
                    ),
                    steps=[SopStep(**s) for s in a["steps"]],
                )
                for a in alt_raw
            ]
            if alt_raw is not None
            else None
        )

        mand_raw = data.get("mandatory_controls")
        mands = (
            [
                MandatoryControl(
                    activity=m["activity"],
                    control=m["control"],
                    occurrences=[ControlOccurrence(**occ) for occ in m["occurrences"]],
                )
                for m in mand_raw
            ]
            if mand_raw is not None
            else None
        )

        lc_raw = data.get("lifecycle_definition")
        lc = LifecycleDefinition(**lc_raw) if lc_raw is not None else None

        wt_raw = data.get("wait_definition")
        wt = WaitDefinition(**wt_raw) if wt_raw is not None else None

        pr_raw = data.get("processing_definition")
        pr = ProcessingDefinition(**pr_raw) if pr_raw is not None else None

        pol_raw = data.get("policies")
        pols = [PolicyRule(**p) for p in pol_raw] if pol_raw is not None else None

        inf_raw = data.get("inference_metadata")
        inf = InferenceMetadata(**inf_raw) if inf_raw is not None else None

        return cls(
            schema_version=data["schema_version"],
            profile_version=data["profile_version"],
            sop_digest=data.get("sop_digest"),
            domain_id=data.get("domain_id"),
            time_convention=tc,
            standard_paths=std_paths,
            authorized_alternatives=alts,
            mandatory_controls=mands,
            approval_activities=data.get("approval_activities"),
            terminal_activities=data.get("terminal_activities"),
            lifecycle_definition=lc,
            wait_definition=wt,
            processing_definition=pr,
            targets=data.get("targets"),
            cost_rates=data.get("cost_rates"),
            policies=pols,
            inference_metadata=inf,
            source_of_each_field=dict(data["source_of_each_field"]),
        )


def _locate_sheet(wb: openpyxl.Workbook, keywords: tuple[str, ...]) -> str | None:
    """Find exact sheet title matching any normalized keyword."""
    by_norm = {_norm(name): name for name in wb.sheetnames}
    for kw in keywords:
        if kw in by_norm:
            return by_norm[kw]
    for name in wb.sheetnames:
        nk = _norm(name)
        if any(kw in nk for kw in keywords):
            return name
    return None


def _read_sheet_rows(ws: Any) -> list[tuple[int, list[Any]]]:
    """Read non-empty rows as (1-based row_index, cell_values)."""
    rows: list[tuple[int, list[Any]]] = []
    for r_idx, row_vals in enumerate(ws.iter_rows(values_only=True), start=1):
        vals = list(row_vals)
        if any(v is not None and str(v).strip() != "" for v in vals):
            rows.append((r_idx, vals))
    return rows


def _parse_time_convention(raw_text: str, cell_ref: str) -> TimeConvention:
    """Parse timezone label and duration unit from Readme time convention text."""
    tz: str | None = None
    paren_match = re.search(r"\(([A-Za-z0-9_/+:-]+)\)", raw_text)
    if paren_match:
        token = paren_match.group(1).strip()
        tz = _TIMEZONE_ALIASES.get(token.upper(), token)
    else:
        for alias, iana in _TIMEZONE_ALIASES.items():
            if re.search(rf"\b{alias}\b", raw_text, flags=re.IGNORECASE):
                tz = iana
                break

    unit: str | None = None
    lower = raw_text.casefold()
    for candidate in _UNIT_TOKENS:
        if candidate in lower:
            unit = candidate
            break
    return TimeConvention(raw_text=raw_text, timezone=tz, duration_unit=unit, cell_ref=cell_ref)


def _parse_readme(
    ws: Any, sheet_name: str
) -> tuple[str | None, str | None, TimeConvention | None, str | None, str | None, str | None]:
    """Parse domain_id, optional version, and time_convention from Readme tab."""
    rows = _read_sheet_rows(ws)
    domain_id: str | None = None
    domain_src: str | None = None
    wb_version: str | None = None
    wb_version_src: str | None = None
    time_conv: TimeConvention | None = None
    time_src: str | None = None

    for r_idx, vals in rows:
        a_val = str(vals[0]).strip() if len(vals) > 0 and vals[0] is not None else ""
        b_val = str(vals[1]).strip() if len(vals) > 1 and vals[1] is not None else ""
        if r_idx == 1 and a_val:
            if "|" in a_val:
                parts = [p.strip() for p in a_val.split("|") if p.strip()]
                domain_id = parts[-1] if parts else a_val
            else:
                domain_id = a_val
            domain_src = f"workbook:{sheet_name}!A1"
            continue

        key_norm = _norm(a_val)
        if key_norm == "time convention" or ("time" in key_norm and "convention" in key_norm):
            if b_val:
                ref = f"{sheet_name}!A{r_idx}:B{r_idx}"
                time_conv = _parse_time_convention(b_val, ref)
                time_src = f"workbook:{ref}"
        elif key_norm in {"version", "sop version", "profile version"} and b_val:
            wb_version = b_val
            wb_version_src = f"workbook:{sheet_name}!A{r_idx}:B{r_idx}"

    return domain_id, domain_src, time_conv, time_src, wb_version, wb_version_src


def _parse_policies(
    ws: Any, sheet_name: str, duration_unit: str | None
) -> tuple[
    list[PolicyRule] | None,
    str | None,
    LifecycleDefinition | None,
    str | None,
    WaitDefinition | None,
    str | None,
    ProcessingDefinition | None,
    str | None,
    AuthorizationRule | None,
]:
    """Parse policy rows and extract structured lifecycle, wait, and auth rules."""
    rows = _read_sheet_rows(ws)
    if len(rows) < 2:
        return None, None, None, None, None, None, None, None, None

    header_row_idx, headers = rows[0]
    norm_headers = [_norm(h) for h in headers]
    rule_col = next((i for i, h in enumerate(norm_headers) if "rule" in h or h == "id"), 0)
    desc_col = next((i for i, h in enumerate(norm_headers) if "desc" in h or "text" in h), 1)
    max_col = max(len(headers), 2)

    policies: list[PolicyRule] = []
    data_row_indices: list[int] = []
    lifecycle_def: LifecycleDefinition | None = None
    lifecycle_src: str | None = None
    wait_def: WaitDefinition | None = None
    wait_src: str | None = None
    proc_def: ProcessingDefinition | None = None
    proc_src: str | None = None
    auth_rule: AuthorizationRule | None = None

    for r_idx, vals in rows[1:]:
        rule_id = str(vals[rule_col]).strip() if rule_col < len(vals) and vals[rule_col] is not None else ""
        desc = str(vals[desc_col]).strip() if desc_col < len(vals) and vals[desc_col] is not None else ""
        if not rule_id and not desc:
            continue
        end_letter = get_column_letter(max_col)
        ref = f"{sheet_name}!A{r_idx}:{end_letter}{r_idx}"
        policies.append(PolicyRule(rule_id=rule_id, description=desc, cell_ref=ref))
        data_row_indices.append(r_idx)

        lc_match = re.search(
            r"pair\s+([A-Za-z0-9_]+)\s+and\s+([A-Za-z0-9_]+)\s+by\s+(.+?)\s*;\s*sort\s+by\s+([A-Za-z0-9_]+)",
            desc,
            flags=re.IGNORECASE,
        )
        if lc_match and lifecycle_def is None:
            raw_keys = re.split(r"\s*(?:,|and)\s*", lc_match.group(3).strip())
            pairing_keys = [k.strip() for k in raw_keys if k.strip()]
            lifecycle_def = LifecycleDefinition(
                rule_id=rule_id or None,
                raw_text=desc,
                start_marker=lc_match.group(1),
                complete_marker=lc_match.group(2),
                pairing_keys=pairing_keys,
                sort_key=lc_match.group(4),
                cell_ref=ref,
            )
            lifecycle_src = f"workbook:{ref}"

        wt_match = re.search(
            r"waiting\s+time\s*=\s*(.+?)(?:\s*\(\s*first\s*:\s*([A-Za-z0-9_]+)\s*\))?\.?$",
            desc,
            flags=re.IGNORECASE,
        )
        if wt_match and wait_def is None:
            wait_def = WaitDefinition(
                rule_id=rule_id or None,
                raw_text=desc,
                formula=wt_match.group(1).strip(),
                first_step_anchor=wt_match.group(2).strip() if wt_match.group(2) else None,
                unit=duration_unit,
                cell_ref=ref,
            )
            wait_src = f"workbook:{ref}"

        pr_match = re.search(
            r"processing\s+time\s*=\s*(.+?)\.?$",
            desc,
            flags=re.IGNORECASE,
        )
        if pr_match and proc_def is None:
            proc_def = ProcessingDefinition(
                rule_id=rule_id or None,
                raw_text=desc,
                formula=pr_match.group(1).strip(),
                pairing_keys=lifecycle_def.pairing_keys if lifecycle_def else [],
                unit=duration_unit,
                cell_ref=ref,
            )
            proc_src = f"workbook:{ref}"

        auth_match = re.search(
            r"alternative\s+route.*?valid\s+only\s+if\s+([A-Za-z0-9_]+)\s*=\s*([A-Za-z0-9_ -]+?)\.?$",
            desc,
            flags=re.IGNORECASE,
        )
        if auth_match and auth_rule is None:
            auth_rule = AuthorizationRule(
                rule_id=rule_id or None,
                raw_text=desc,
                condition_field=auth_match.group(1).strip(),
                condition_operator="==",
                condition_value=auth_match.group(2).strip(),
                cell_ref=ref,
            )

    if not policies:
        return None, None, None, None, None, None, None, None, None

    pol_span = f"workbook:{_format_row_span(sheet_name, data_row_indices, max_col)}"
    return (
        policies,
        pol_span,
        lifecycle_def,
        lifecycle_src,
        wait_def,
        wait_src,
        proc_def,
        proc_src,
        auth_rule,
    )


def _parse_sop(
    ws: Any, sheet_name: str, auth_rule: AuthorizationRule | None
) -> tuple[
    list[RouteSpec] | None,
    str | None,
    list[AuthorizedAlternative] | None,
    str | None,
    list[MandatoryControl] | None,
    str | None,
    list[str] | None,
    str | None,
    list[str] | None,
    str | None,
    str | None,
]:
    """Parse SOP routes, mandatory controls, and optional explicit control columns."""
    rows = _read_sheet_rows(ws)
    if len(rows) < 2:
        return None, None, None, None, None, None, None, None, None, None, None

    _, headers = rows[0]
    norm_headers = [_norm(h) for h in headers]
    max_col = len(headers)

    route_col = next((i for i, h in enumerate(norm_headers) if "route" in h or "path" in h), None)
    seq_col = next((i for i, h in enumerate(norm_headers) if "seq" in h or "order" in h or "step" in h), None)
    act_col = next((i for i, h in enumerate(norm_headers) if "activ" in h), None)
    ctrl_col = next((i for i, h in enumerate(norm_headers) if "control" in h), None)
    appr_col = next((i for i, h in enumerate(norm_headers) if "approv" in h), None)
    term_col = next((i for i, h in enumerate(norm_headers) if "terminal" in h), None)

    if act_col is None or seq_col is None:
        return None, None, None, None, None, None, None, None, None, None, None

    end_letter = get_column_letter(max_col)
    grouped: dict[str, list[tuple[int, int, str, str | None, str]]] = {}
    mandatory_map: dict[str, list[tuple[str, int, str, str]]] = {}
    explicit_approvals: list[str] = []
    explicit_appr_cells: list[str] = []
    explicit_terminals: list[str] = []
    explicit_term_cells: list[str] = []
    all_rows: list[int] = [rows[0][0]]

    for r_idx, vals in rows[1:]:
        act_raw = vals[act_col] if act_col < len(vals) else None
        seq_raw = vals[seq_col] if seq_col < len(vals) else None
        if act_raw is None or seq_raw is None:
            continue
        activity = str(act_raw).strip()
        sequence = int(seq_raw)
        route_name = (
            str(vals[route_col]).strip()
            if route_col is not None and route_col < len(vals) and vals[route_col] is not None
            else "Standard"
        )
        control = (
            str(vals[ctrl_col]).strip()
            if ctrl_col is not None and ctrl_col < len(vals) and vals[ctrl_col] is not None
            else None
        )
        row_ref = f"{sheet_name}!A{r_idx}:{end_letter}{r_idx}"
        all_rows.append(r_idx)
        grouped.setdefault(route_name, []).append((sequence, r_idx, activity, control, row_ref))

        if control is not None and _norm(control) == "mandatory":
            act_letter = get_column_letter(act_col + 1)
            ctrl_letter = get_column_letter(ctrl_col + 1)
            local_ref = f"{act_letter}{r_idx}:{ctrl_letter}{r_idx}"
            mandatory_map.setdefault(activity, []).append((route_name, sequence, row_ref, local_ref))

        if appr_col is not None and appr_col < len(vals):
            flag = _norm(vals[appr_col])
            if flag in {"true", "yes", "1", "y"}:
                explicit_approvals.append(activity)
                explicit_appr_cells.append(f"{get_column_letter(appr_col + 1)}{r_idx}")

        if term_col is not None and term_col < len(vals):
            flag = _norm(vals[term_col])
            if flag in {"true", "yes", "1", "y"}:
                explicit_terminals.append(activity)
                explicit_term_cells.append(f"{get_column_letter(term_col + 1)}{r_idx}")

    standard_paths: list[RouteSpec] = []
    standard_rows: list[int] = []
    alt_paths: list[AuthorizedAlternative] = []
    alt_rows: list[int] = []

    for route_name, entries in grouped.items():
        sorted_entries = sorted(entries, key=lambda x: (x[0], x[1]))
        steps = [
            SopStep(sequence=seq, activity=act, control=ctrl, cell_ref=r_ref)
            for seq, _, act, ctrl, r_ref in sorted_entries
        ]
        r_indices = [r_i for _, r_i, _, _, _ in sorted_entries]
        span = _format_row_span(sheet_name, r_indices, max_col)
        rn_norm = _norm(route_name)
        if "alternative" in rn_norm:
            alt_paths.append(
                AuthorizedAlternative(
                    route=route_name,
                    steps=steps,
                    authorization_rule=auth_rule,
                    cell_ref=span,
                )
            )
            alt_rows.extend(r_indices)
        elif "standard" in rn_norm or route_col is None:
            standard_paths.append(RouteSpec(route=route_name, steps=steps, cell_ref=span))
            standard_rows.extend(r_indices)

    mandatory_controls: list[MandatoryControl] | None = None
    mandatory_src: str | None = None
    if mandatory_map:
        mandatory_controls = []
        local_refs: list[str] = []
        sorted_items = sorted(
            mandatory_map.items(),
            key=lambda kv: (min(item[1] for item in kv[1]), kv[0]),
        )
        for act_name, occs in sorted_items:
            occ_objs = [
                ControlOccurrence(route=rt, sequence=sq, cell_ref=rf)
                for rt, sq, rf, _ in sorted(occs, key=lambda x: (x[1], x[0]))
            ]
            mandatory_controls.append(
                MandatoryControl(activity=act_name, control="Mandatory", occurrences=occ_objs)
            )
            local_refs.extend(loc for _, _, _, loc in occs)
        mandatory_src = f"workbook:{_format_cell_refs(sheet_name, local_refs)}"

    std_out = standard_paths or None
    std_src = f"workbook:{_format_row_span(sheet_name, standard_rows, max_col)}" if std_out else None
    alt_out = alt_paths or None
    alt_src = f"workbook:{_format_row_span(sheet_name, alt_rows, max_col)}" if alt_out else None

    appr_out = sorted(set(explicit_approvals)) if explicit_approvals else None
    appr_src = f"workbook:{_format_cell_refs(sheet_name, explicit_appr_cells)}" if appr_out else None
    term_out = sorted(set(explicit_terminals)) if explicit_terminals else None
    term_src = f"workbook:{_format_cell_refs(sheet_name, explicit_term_cells)}" if term_out else None

    sop_full_span = _format_row_span(sheet_name, all_rows, max_col)
    return (
        std_out,
        std_src,
        alt_out,
        alt_src,
        mandatory_controls,
        mandatory_src,
        appr_out,
        appr_src,
        term_out,
        term_src,
        sop_full_span,
    )


def _parse_optional_table(
    wb: openpyxl.Workbook, keywords: tuple[str, ...]
) -> tuple[list[dict[str, Any]] | None, str | None]:
    """Parse an optional auxiliary sheet (e.g., Targets/SLAs or Cost_Rates) if present."""
    sheet_name = _locate_sheet(wb, keywords)
    if sheet_name is None:
        return None, None
    ws = wb[sheet_name]
    rows = _read_sheet_rows(ws)
    if len(rows) < 2:
        return None, None
    _, headers = rows[0]
    clean_headers = [str(h).strip() if h is not None else f"col_{i}" for i, h in enumerate(headers)]
    max_col = len(clean_headers)
    records: list[dict[str, Any]] = []
    data_rows: list[int] = []
    for r_idx, vals in rows[1:]:
        rec = {
            clean_headers[i]: vals[i] if i < len(vals) else None
            for i in range(max_col)
        }
        records.append(rec)
        data_rows.append(r_idx)
    if not records:
        return None, None
    return records, f"workbook:{_format_row_span(sheet_name, data_rows, max_col)}"


def _compute_sop_digest(payload: dict[str, Any]) -> str:
    """Compute deterministic SHA-256 hex digest over canonical workbook rule fields."""
    encoded = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def load_domain_profile(
    workbook_path: str | Path,
    *,
    profile_version: str = DEFAULT_PROFILE_VERSION,
) -> DomainProfile:
    """Parse a workbook's explicit rule tabs into a versioned DomainProfile.

    Fields not explicitly defined in the workbook are left as ``None`` with source
    ``"missing"``. No statistical or heuristic inference is performed here.
    """
    path = Path(workbook_path)
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        readme_name = _locate_sheet(wb, ("readme",))
        policies_name = _locate_sheet(wb, ("policies", "policy"))
        sop_name = _locate_sheet(wb, ("sop",))

        domain_id: str | None = None
        domain_src: str | None = None
        time_conv: TimeConvention | None = None
        time_src: str | None = None
        wb_ver: str | None = None
        wb_ver_src: str | None = None
        if readme_name is not None:
            domain_id, domain_src, time_conv, time_src, wb_ver, wb_ver_src = _parse_readme(
                wb[readme_name], readme_name
            )

        effective_version = wb_ver if wb_ver is not None else profile_version
        effective_version_src = wb_ver_src if wb_ver_src is not None else "assumption"

        duration_unit = time_conv.duration_unit if time_conv is not None else None

        policies = pol_src = lifecycle_def = lifecycle_src = wait_def = wait_src = None
        proc_def = proc_src = auth_rule = None
        if policies_name is not None:
            (
                policies,
                pol_src,
                lifecycle_def,
                lifecycle_src,
                wait_def,
                wait_src,
                proc_def,
                proc_src,
                auth_rule,
            ) = _parse_policies(wb[policies_name], policies_name, duration_unit)

        std_paths = std_src = alt_paths = alt_src = mand_ctrls = mand_src = None
        appr_acts = appr_src = term_acts = term_src = sop_span = None
        if sop_name is not None:
            (
                std_paths,
                std_src,
                alt_paths,
                alt_src,
                mand_ctrls,
                mand_src,
                appr_acts,
                appr_src,
                term_acts,
                term_src,
                sop_span,
            ) = _parse_sop(wb[sop_name], sop_name, auth_rule)

        targets, targets_src = _parse_optional_table(wb, ("targets", "target", "slas", "sla"))
        cost_rates, cost_src = _parse_optional_table(wb, ("cost_rates", "cost rates", "costs", "rates"))

        digest_source = (
            f"workbook:{sop_span}"
            if sop_span is not None
            else (pol_src or domain_src)
        )
        sop_digest: str | None = None
        if digest_source is not None:
            digest_payload = {
                "domain_id": domain_id,
                "time_convention": asdict(time_conv) if time_conv else None,
                "standard_paths": [asdict(r) for r in std_paths] if std_paths else None,
                "authorized_alternatives": [asdict(a) for a in alt_paths] if alt_paths else None,
                "mandatory_controls": [asdict(m) for m in mand_ctrls] if mand_ctrls else None,
                "policies": [asdict(p) for p in policies] if policies else None,
                "targets": targets,
                "cost_rates": cost_rates,
            }
            sop_digest = _compute_sop_digest(digest_payload)

        sources = {
            "schema_version": "assumption",
            "profile_version": effective_version_src,
            "sop_digest": digest_source if sop_digest is not None else "missing",
            "domain_id": domain_src or "missing",
            "time_convention": time_src or "missing",
            "standard_paths": std_src or "missing",
            "authorized_alternatives": alt_src or "missing",
            "mandatory_controls": mand_src or "missing",
            "approval_activities": appr_src or "missing",
            "terminal_activities": term_src or "missing",
            "lifecycle_definition": lifecycle_src or "missing",
            "wait_definition": wait_src or "missing",
            "processing_definition": proc_src or "missing",
            "targets": targets_src or "missing",
            "cost_rates": cost_src or "missing",
            "policies": pol_src or "missing",
        }

        return DomainProfile(
            schema_version=SCHEMA_VERSION,
            profile_version=effective_version,
            sop_digest=sop_digest,
            domain_id=domain_id,
            time_convention=time_conv,
            standard_paths=std_paths,
            authorized_alternatives=alt_paths,
            mandatory_controls=mand_ctrls,
            approval_activities=appr_acts,
            terminal_activities=term_acts,
            lifecycle_definition=lifecycle_def,
            wait_definition=wait_def,
            processing_definition=proc_def,
            targets=targets,
            cost_rates=cost_rates,
            policies=policies,
            inference_metadata=None,
            source_of_each_field=sources,
        )
    finally:
        wb.close()


def _detect_column(columns: list[str], candidates: tuple[str, ...]) -> str | None:
    """Locate a DataFrame column by exact normalized match then substring match."""
    norm_map = {_norm(c): str(c) for c in columns}
    for cand in candidates:
        if cand in norm_map:
            return norm_map[cand]
    for col in columns:
        nc = _norm(col)
        if any(cand in nc for cand in candidates):
            return str(col)
    return None


def infer_missing_profile_fields(
    profile: DomainProfile,
    workbook_path: str | Path,
    *,
    infer_processing: bool = True,
) -> DomainProfile:
    """Explicit opt-in inference for fields tagged ``"missing"`` in a DomainProfile.

    Never overwrites fields defined by the workbook or assumptions. Any field
    populated by this function is strictly tagged ``"inferred"`` alongside
    sample-size metadata.
    """
    data = profile.to_dict()
    sources: dict[str, str] = dict(data["source_of_each_field"])
    fields_inferred: list[str] = []

    path = Path(workbook_path)
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        ev_sheet = _locate_sheet(wb, ("event_log", "events"))
        ca_sheet = _locate_sheet(wb, ("cases", "case"))
    finally:
        wb.close()

    n_total_cases = 0
    n_complete_cases = 0
    tie_break_rule = "count desc, tuple(activity_path) asc"

    if ev_sheet is not None:
        df_ev = pd.read_excel(path, sheet_name=ev_sheet, engine="openpyxl")
        ev_cols = [str(c) for c in df_ev.columns]

        lc = profile.lifecycle_definition
        case_col: str | None = None
        step_col: str | None = None
        ts_col: str | None = None
        if lc is not None:
            for key in lc.pairing_keys:
                matched = _detect_column(ev_cols, (_norm(key),))
                if matched and "case" in _norm(matched):
                    case_col = matched
                elif matched:
                    step_col = matched
            ts_col = _detect_column(ev_cols, (_norm(lc.sort_key),))

        if case_col is None:
            case_col = _detect_column(ev_cols, ("case_id", "case"))
        if ts_col is None:
            ts_col = _detect_column(ev_cols, ("timestamp", "time", "date"))
        act_col = _detect_column(ev_cols, ("activity", "step_name"))
        lc_col = _detect_column(ev_cols, ("lifecycle", "event_type"))
        ev_id_col = _detect_column(ev_cols, ("event_id",))

        if case_col and ts_col and act_col:
            df_work = df_ev.copy()
            df_work["_ts"] = pd.to_datetime(df_work[ts_col], errors="coerce")
            df_work["_row"] = range(len(df_work))

            if lc is not None and lc_col is not None:
                start_mask = df_work[lc_col].astype(str).str.strip().str.casefold() == lc.start_marker.casefold()
                if start_mask.any():
                    df_work = df_work[start_mask].copy()

            all_case_ids = set(df_work[case_col].dropna().astype(str))
            n_total_cases = len(all_case_ids)

            complete_ids = set(all_case_ids)
            if ca_sheet is not None:
                df_ca = pd.read_excel(path, sheet_name=ca_sheet, engine="openpyxl")
                ca_cols = [str(c) for c in df_ca.columns]
                ca_case_col = _detect_column(ca_cols, (_norm(case_col), "case_id", "case"))
                status_col = _detect_column(ca_cols, ("status", "state"))
                if ca_case_col and status_col:
                    norm_statuses = df_ca[status_col].astype(str).str.strip().str.casefold()
                    completed_mask = norm_statuses.isin({"completed", "complete", "closed", "done"})
                    if completed_mask.any():
                        complete_ids = set(df_ca.loc[completed_mask, ca_case_col].dropna().astype(str))
                    n_total_cases = max(n_total_cases, int(df_ca[ca_case_col].dropna().nunique()))

            n_complete_cases = len(complete_ids)
            df_complete = df_work[df_work[case_col].astype(str).isin(complete_ids)].copy()

            sort_cols = [case_col, "_ts"]
            if step_col and step_col in df_complete.columns:
                sort_cols.append(step_col)
            if ev_id_col and ev_id_col in df_complete.columns:
                sort_cols.append(ev_id_col)
            sort_cols.append("_row")
            df_complete = df_complete.sort_values(sort_cols, kind="mergesort")

            case_paths: list[tuple[str, ...]] = [
                tuple(str(a) for a in grp[act_col].tolist())
                for _, grp in df_complete.groupby(case_col, sort=False)
            ]

            if sources.get("standard_paths") == "missing" and case_paths:
                counts = Counter(case_paths)
                winner_path, _ = min(counts.items(), key=lambda kv: (-kv[1], kv[0]))
                data["standard_paths"] = [
                    {
                        "route": "Provisional standard (inferred)",
                        "cell_ref": None,
                        "steps": [
                            {
                                "sequence": idx,
                                "activity": act_name,
                                "control": None,
                                "cell_ref": None,
                            }
                            for idx, act_name in enumerate(winner_path, start=1)
                        ],
                    }
                ]
                sources["standard_paths"] = "inferred"
                fields_inferred.append("standard_paths")

            if sources.get("terminal_activities") == "missing" and case_paths:
                last_acts = sorted({p[-1] for p in case_paths if p})
                if last_acts:
                    data["terminal_activities"] = last_acts
                    sources["terminal_activities"] = "inferred"
                    fields_inferred.append("terminal_activities")

    if sources.get("terminal_activities") == "missing" and data.get("standard_paths"):
        max_acts: set[str] = set()
        for route_obj in data["standard_paths"]:
            if route_obj["steps"]:
                max_seq = max(s["sequence"] for s in route_obj["steps"])
                for s in route_obj["steps"]:
                    if s["sequence"] == max_seq:
                        max_acts.add(s["activity"])
        if max_acts:
            data["terminal_activities"] = sorted(max_acts)
            sources["terminal_activities"] = "inferred"
            fields_inferred.append("terminal_activities")

    if (
        infer_processing
        and sources.get("processing_definition") == "missing"
        and profile.lifecycle_definition is not None
    ):
        lc = profile.lifecycle_definition
        unit = profile.time_convention.duration_unit if profile.time_convention else None
        data["processing_definition"] = {
            "rule_id": None,
            "raw_text": (
                f"Inferred from lifecycle markers: {lc.complete_marker} minus {lc.start_marker}"
                f" paired by {', '.join(lc.pairing_keys)}."
            ),
            "formula": f"activity_{lc.complete_marker.lower()} - activity_{lc.start_marker.lower()}",
            "pairing_keys": list(lc.pairing_keys),
            "unit": unit,
            "cell_ref": None,
        }
        sources["processing_definition"] = "inferred"
        fields_inferred.append("processing_definition")

    data["source_of_each_field"] = sources
    data["inference_metadata"] = {
        "method": "most_frequent_complete_variant_and_lifecycle_pairing",
        "n_total_cases": n_total_cases,
        "n_complete_cases": n_complete_cases,
        "tie_break_rule": tie_break_rule,
        "fields_inferred": sorted(set(fields_inferred)),
    }
    return DomainProfile.from_dict(data)


def main() -> None:
    """Load and print JSON profiles for all workbooks directly under ../data."""
    data_dir = Path(os.path.abspath(__file__)).parent.parent / "data"
    workbooks = sorted(p for p in data_dir.glob("*.xlsx") if p.is_file())
    output = [load_domain_profile(wb_path).to_dict() for wb_path in workbooks]
    print(json.dumps(output, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()

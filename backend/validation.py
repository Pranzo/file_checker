"""Validation engine — compares a sample file against a mapped master template.

Produces two artifacts:
  1. A structured `validation_report` with header + cell issues and human-readable
     suggestions. Used by the UI to paint RED headers and YELLOW cells.
  2. A `corrected_rows` matrix (headers reordered/renamed to template, dates
     reformatted where possible). Used by the download-corrected endpoint.

Header alignment logic (best-effort):
  - exact-match by name first
  - then fuzzy match (rapidfuzz.ratio >= 70) for any unclaimed template column
    against unclaimed sample columns
"""
from __future__ import annotations

import io
import re
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from rapidfuzz import fuzz

from parsing import (
    DATE_PATTERNS,
    EMAIL_REGEX,
    _classify_date_value,
    _is_boolean,
    _is_integer,
    _is_number,
)

FUZZY_HEADER_THRESHOLD = 70


# ---------------------- helpers ----------------------
def _format_from_token(token: str) -> Optional[str]:
    for tok, fmt, _rx in DATE_PATTERNS:
        if tok == token:
            return fmt
    return None


def _check_cell_value(
    value: str, expected_type: str, expected_date_format: Optional[str]
) -> Optional[str]:
    """Return a human-readable suggestion string if the value fails validation."""
    v = (value or "").strip()
    if not v:
        return None  # empty cells are allowed (no explicit "required" rule yet)
    if expected_type == "integer":
        if not _is_integer(v):
            return f"Expected integer, got \u201c{v}\u201d."
    elif expected_type in ("number", "float"):
        if not _is_number(v):
            return f"Expected number, got \u201c{v}\u201d."
    elif expected_type == "email":
        if not EMAIL_REGEX.match(v):
            return f"Expected email, got \u201c{v}\u201d."
    elif expected_type == "boolean":
        if not _is_boolean(v):
            return f"Expected true/false, got \u201c{v}\u201d."
    elif expected_type == "date":
        if expected_date_format:
            fmt = _format_from_token(expected_date_format)
            if fmt:
                try:
                    datetime.strptime(v, fmt)
                    return None
                except ValueError:
                    pass
            actual = _classify_date_value(v)
            if actual:
                return f"Wrong date format. Expected {expected_date_format}, got {actual[0]}. Reformat \u201c{v}\u201d."
            return f"Expected date in {expected_date_format}, got \u201c{v}\u201d."
        else:
            if not _classify_date_value(v):
                return f"Not a recognizable date: \u201c{v}\u201d."
    return None


def _reformat_date(value: str, target_token: str) -> str:
    """Try to parse `value` using any known date pattern and re-render in `target_token`."""
    target_fmt = _format_from_token(target_token)
    if not target_fmt:
        return value
    v = (value or "").strip()
    if not v:
        return value
    for _tok, fmt, rx in DATE_PATTERNS:
        if not rx.match(v):
            continue
        try:
            dt = datetime.strptime(v, fmt)
            return dt.strftime(target_fmt)
        except ValueError:
            continue
    return value  # give up — leave untouched


def _align_headers(
    template_headers: List[str], sample_headers: List[str]
) -> Dict[int, int]:
    """Return a mapping target_index -> sample_index.

    Exact-name matches take priority; leftover template columns then greedily
    fuzzy-match against leftover sample columns (score >= FUZZY_HEADER_THRESHOLD).
    """
    align: Dict[int, int] = {}
    used_sample: set = set()

    lower_sample = [h.lower() for h in sample_headers]
    # 1. Exact match
    for ti, th in enumerate(template_headers):
        for si, sh in enumerate(sample_headers):
            if si in used_sample:
                continue
            if sh == th:
                align[ti] = si
                used_sample.add(si)
                break
    # 2. Case-insensitive exact match
    for ti, th in enumerate(template_headers):
        if ti in align:
            continue
        lt = th.lower()
        for si, sh in enumerate(lower_sample):
            if si in used_sample:
                continue
            if sh == lt:
                align[ti] = si
                used_sample.add(si)
                break
    # 3. Fuzzy match
    for ti, th in enumerate(template_headers):
        if ti in align:
            continue
        best_si, best_score = None, 0
        for si, sh in enumerate(sample_headers):
            if si in used_sample:
                continue
            score = fuzz.ratio(th.lower(), sh.lower())
            if score > best_score:
                best_score = score
                best_si = si
        if best_si is not None and best_score >= FUZZY_HEADER_THRESHOLD:
            align[ti] = best_si
            used_sample.add(best_si)
    return align


# ---------------------- main API ----------------------
def validate_sample(sample: dict, template: dict) -> Dict[str, Any]:
    """Compare `sample` (a sample_files doc) against `template` (a templates doc).

    Returns the validation report — see this module's docstring.
    """
    tmpl_cols: List[Dict[str, Any]] = (template.get("schema") or {}).get("columns") or []
    template_headers = [c["name"] for c in tmpl_cols]
    sample_headers: List[str] = (sample.get("preview") or {}).get("headers") or []
    sample_rows: List[List[str]] = (sample.get("preview") or {}).get("rows") or []

    align = _align_headers(template_headers, sample_headers)
    inv_align = {si: ti for ti, si in align.items()}  # sample_idx -> template_idx

    # ---- Header issues ----
    header_issues: List[Dict[str, Any]] = []
    for ti, th in enumerate(template_headers):
        if ti not in align:
            header_issues.append(
                {
                    "kind": "missing",
                    "expected": th,
                    "suggestion": f"Add missing column \u201c{th}\u201d.",
                }
            )
    for ti, th in enumerate(template_headers):
        si = align.get(ti)
        if si is None:
            continue
        actual = sample_headers[si]
        if actual != th:
            score = int(fuzz.ratio(actual.lower(), th.lower()))
            header_issues.append(
                {
                    "kind": "rename",
                    "actual": actual,
                    "expected": th,
                    "sample_index": si,
                    "template_index": ti,
                    "similarity": score,
                    "suggestion": f"Rename \u201c{actual}\u201d \u2192 \u201c{th}\u201d (similarity {score}%).",
                }
            )
    for si, sh in enumerate(sample_headers):
        if si not in inv_align:
            header_issues.append(
                {
                    "kind": "extra",
                    "actual": sh,
                    "sample_index": si,
                    "suggestion": f"Remove or map extra column \u201c{sh}\u201d.",
                }
            )
    # Order check (only when every header is present)
    order_issue = None
    if len(align) == len(template_headers) and len(align) == len(sample_headers):
        expected_order = list(range(len(template_headers)))
        actual_order = [align[ti] for ti in expected_order]
        if actual_order != expected_order:
            order_issue = {
                "kind": "order",
                "suggestion": "Columns are in a different order than the template.",
                "expected_order": template_headers,
                "actual_order": sample_headers,
            }
            header_issues.append(order_issue)

    # ---- Cell issues ----
    cell_issues: List[Dict[str, Any]] = []
    for ri, row in enumerate(sample_rows):
        for si, cell in enumerate(row):
            ti = inv_align.get(si)
            if ti is None:
                continue
            col = tmpl_cols[ti]
            problem = _check_cell_value(cell, col["type"], col.get("date_format"))
            if problem:
                cell_issues.append(
                    {
                        "row": ri,
                        "sample_col": si,
                        "template_col": ti,
                        "column_name": col["name"],
                        "actual": cell,
                        "expected_type": col["type"],
                        "expected_format": col.get("date_format"),
                        "suggestion": problem,
                    }
                )

    total = len(header_issues) + len(cell_issues)
    return {
        "template_id": str(template["_id"]),
        "template_name": template.get("name"),
        "template_delimiter": template.get("delimiter", "comma"),
        "match_score": sample.get("mapping_score", 0),
        "headers": {
            "template": template_headers,
            "sample": sample_headers,
            "alignment": align,  # template_idx -> sample_idx
            "issues": header_issues,
        },
        "cells": {"issues": cell_issues},
        "total_issues": total,
        "resolved": total == 0,
        "checked_at": datetime.utcnow().isoformat() + "Z",
        "truncated": bool(sample.get("truncated")),
        "total_rows": int(sample.get("total_rows") or 0),
        "preview_rows": len(sample_rows),
    }


# ---------------------- corrected-file builder ----------------------
def _csv_escape(value: str, sep: str) -> str:
    v = "" if value is None else str(value)
    if any(ch in v for ch in (sep, "\n", "\r", '"')):
        v = v.replace('"', '""')
        return f'"{v}"'
    return v


def build_corrected_csv(sample: dict, template: dict) -> Tuple[bytes, Dict[str, Any]]:
    """Produce a CSV where:
      - Columns are reordered/renamed to match the template exactly
      - Missing columns become empty
      - Date values are reformatted to the template's expected format (best-effort)

    Returns (bytes, meta) where meta contains truncated + total_rows for the caller.
    """
    tmpl_cols = (template.get("schema") or {}).get("columns") or []
    template_headers = [c["name"] for c in tmpl_cols]
    sample_headers: List[str] = (sample.get("preview") or {}).get("headers") or []
    sample_rows: List[List[str]] = (sample.get("preview") or {}).get("rows") or []

    align = _align_headers(template_headers, sample_headers)  # ti -> si

    out_rows: List[List[str]] = []
    for row in sample_rows:
        out_row: List[str] = []
        for ti, col in enumerate(tmpl_cols):
            si = align.get(ti)
            val = row[si] if (si is not None and si < len(row)) else ""
            if col["type"] == "date" and col.get("date_format") and val:
                val = _reformat_date(val, col["date_format"])
            out_row.append(val)
        out_rows.append(out_row)

    sep = "|" if template.get("delimiter") == "pipe" else ","
    buf = io.StringIO()
    buf.write(sep.join(_csv_escape(h, sep) for h in template_headers))
    buf.write("\n")
    for row in out_rows:
        buf.write(sep.join(_csv_escape(v, sep) for v in row))
        buf.write("\n")

    meta = {
        "truncated": bool(sample.get("truncated")),
        "total_rows": int(sample.get("total_rows") or 0),
        "written_rows": len(out_rows),
        "delimiter": sep,
    }
    return buf.getvalue().encode("utf-8"), meta

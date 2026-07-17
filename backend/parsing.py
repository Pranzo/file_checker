"""File Parsing Engine (CSV/XLSX).

Given a raw uploaded file, this module extracts:
  - Column headers (in order)
  - Detected data type per column (string / integer / number / date / boolean)
  - For date columns: the detected date format token (dd/MM/yyyy, MM/dd/yyyy, yyyy-MM-dd, ...)
  - Row count

The engine is deterministic and does NOT depend on any config outside the file itself.
"""
from __future__ import annotations

import io
import re
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

# Ordered list of the date patterns we recognize. Order matters: more specific
# patterns come first. Each entry: (token, strptime_format, regex).
DATE_PATTERNS: List[Tuple[str, str, re.Pattern]] = [
    ("yyyy-MM-dd HH:mm:ss", "%Y-%m-%d %H:%M:%S", re.compile(r"^\d{4}-\d{1,2}-\d{1,2}[ T]\d{1,2}:\d{2}:\d{2}$")),
    ("yyyy-MM-dd", "%Y-%m-%d", re.compile(r"^\d{4}-\d{1,2}-\d{1,2}$")),
    ("dd/MM/yyyy", "%d/%m/%Y", re.compile(r"^\d{1,2}/\d{1,2}/\d{4}$")),
    ("MM/dd/yyyy", "%m/%d/%Y", re.compile(r"^\d{1,2}/\d{1,2}/\d{4}$")),
    ("dd-MM-yyyy", "%d-%m-%Y", re.compile(r"^\d{1,2}-\d{1,2}-\d{4}$")),
    ("MM-dd-yyyy", "%m-%d-%Y", re.compile(r"^\d{1,2}-\d{1,2}-\d{4}$")),
    ("dd.MM.yyyy", "%d.%m.%Y", re.compile(r"^\d{1,2}\.\d{1,2}\.\d{4}$")),
]

# All primary date formats the user can pick from in the UI (label = strptime).
DATE_FORMAT_CHOICES = [p[0] for p in DATE_PATTERNS]

# Supported column types (must stay in sync with UI dropdown).
COLUMN_TYPES = ["string", "integer", "float", "number", "date", "email", "boolean"]

EMAIL_REGEX = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")

BOOLEAN_TOKENS = {"true", "false", "yes", "no", "y", "n", "0", "1"}
MAX_TYPE_SAMPLES = 25  # examine up to N non-null values per column

DELIMITER_MAP = {"comma": ",", "pipe": "|"}


def resolve_delimiter(delimiter: Optional[str]) -> str:
    """Return the pandas `sep` character for our supported delimiter tokens."""
    if not delimiter:
        return ","
    return DELIMITER_MAP.get(delimiter.lower(), ",")


class ParseError(Exception):
    """Raised when a file cannot be read as CSV/XLSX."""


def _read_dataframe(
    filename: str,
    content: bytes,
    max_rows: Optional[int] = None,
    delimiter: Optional[str] = None,
) -> pd.DataFrame:
    lower = filename.lower()
    sep = resolve_delimiter(delimiter)
    try:
        if lower.endswith((".xlsx", ".xls", ".xlsm")):
            df = pd.read_excel(io.BytesIO(content), dtype=str, keep_default_na=False, na_values=[""], nrows=max_rows)
        elif lower.endswith(".csv") or lower.endswith(".txt"):
            df = pd.read_csv(
                io.BytesIO(content),
                dtype=str,
                keep_default_na=False,
                na_values=[""],
                nrows=max_rows,
                sep=sep,
                engine="python",
            )
        else:
            raise ParseError(f"Unsupported file type: {filename}. Only CSV and XLSX are supported.")
    except ParseError:
        raise
    except Exception as e:
        raise ParseError(f"Failed to parse {filename}: {e}") from e

    # normalize headers to strings, strip whitespace
    df.columns = [str(c).strip() for c in df.columns]
    return df


def _classify_date_value(value: str) -> Optional[Tuple[str, str]]:
    """Return (token, strptime_fmt) if the value matches a known date pattern."""
    v = value.strip()
    if not v:
        return None
    for token, fmt, rx in DATE_PATTERNS:
        if rx.match(v):
            try:
                datetime.strptime(v, fmt)
                return token, fmt
            except ValueError:
                continue
    return None


def _is_integer(value: str) -> bool:
    v = value.strip().replace(",", "")
    if not v:
        return False
    if v.startswith(("+", "-")):
        v = v[1:]
    return v.isdigit()


def _is_number(value: str) -> bool:
    v = value.strip().replace(",", "")
    if not v:
        return False
    try:
        float(v)
        return True
    except ValueError:
        return False


def _is_boolean(value: str) -> bool:
    return value.strip().lower() in BOOLEAN_TOKENS


def _is_email(value: str) -> bool:
    return bool(EMAIL_REGEX.match(value.strip()))


def _is_float(value: str) -> bool:
    v = value.strip().replace(",", "")
    if not v:
        return False
    return not _is_integer(value) and _is_number(value)


def _infer_column_type(samples: List[str]) -> Dict[str, Any]:
    """Given up to N non-empty string samples from a column, infer the type.

    Returns a dict: { "type": str, "date_format": Optional[str] }.
    Priority: date > email > integer > float > boolean > string.
    Uses majority vote across samples (>=80% match).
    """
    if not samples:
        return {"type": "string", "date_format": None}

    total = len(samples)
    # detect dates
    date_hits: Dict[str, int] = {}
    for s in samples:
        m = _classify_date_value(s)
        if m:
            date_hits[m[0]] = date_hits.get(m[0], 0) + 1
    if date_hits:
        best_fmt, best_count = max(date_hits.items(), key=lambda kv: kv[1])
        if best_count / total >= 0.8:
            return {"type": "date", "date_format": best_fmt}

    if all(_is_email(s) for s in samples):
        return {"type": "email", "date_format": None}
    if all(_is_integer(s) for s in samples):
        return {"type": "integer", "date_format": None}
    if all(_is_number(s) for s in samples):
        # every value parses as number, but not all as integer → float
        if any(not _is_integer(s) for s in samples):
            return {"type": "float", "date_format": None}
        return {"type": "integer", "date_format": None}
    if all(_is_boolean(s) for s in samples):
        return {"type": "boolean", "date_format": None}
    return {"type": "string", "date_format": None}


def parse_file_schema(
    filename: str,
    content: bytes,
    delimiter: Optional[str] = None,
    learned_hints: Optional[Dict[str, Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Parse a template file to lock-in its schema.

    Args:
        filename: original filename (drives .csv vs .xlsx branching)
        content: raw bytes
        delimiter: "comma" | "pipe" (CSV only; XLSX ignores)
        learned_hints: optional { normalized_header: {"type": str, "date_format": Optional[str]} }
            When a header matches, we override the auto-detected type with the learned one.

    Returns:
        {
            "columns": [ {"name", "order", "type", "date_format", "sample_values", "learned"} ],
            "row_count": int,
            "headers": [str, ...],
            "delimiter": "comma" | "pipe"
        }
    """
    df = _read_dataframe(filename, content, delimiter=delimiter)
    row_count = int(len(df))
    hints = learned_hints or {}

    columns: List[Dict[str, Any]] = []
    for idx, col in enumerate(df.columns):
        # up to MAX_TYPE_SAMPLES non-empty values
        series = df[col].astype(str)
        samples = [
            v.strip()
            for v in series.tolist()
            if isinstance(v, str) and v.strip() and v.strip().lower() not in ("nan", "none")
        ][:MAX_TYPE_SAMPLES]
        inferred = _infer_column_type(samples)
        # Apply learned hint override (user-corrected type wins over inference)
        norm = normalize_header(col)
        learned = hints.get(norm)
        if learned:
            inferred = {
                "type": learned.get("type", inferred["type"]),
                "date_format": learned.get("date_format", inferred["date_format"]),
            }
        columns.append(
            {
                "name": col,
                "order": idx,
                "type": inferred["type"],
                "date_format": inferred["date_format"],
                "sample_values": samples[:5],
                "learned": bool(learned),
            }
        )

    return {
        "columns": columns,
        "row_count": row_count,
        "headers": [c["name"] for c in columns],
        "delimiter": (delimiter or "comma").lower(),
    }


def normalize_header(name: str) -> str:
    """Normalize a header name for learned-type lookup: lowercase, collapse separators."""
    s = re.sub(r"[^a-zA-Z0-9]+", "_", str(name)).strip("_").lower()
    return s


# ---- Sample file preview (used later by the validation engine) ----
def read_sample_preview(
    filename: str,
    content: bytes,
    row_limit: int = 50,
    delimiter: Optional[str] = None,
) -> Dict[str, Any]:
    """Read a sample data file and return the first `row_limit` rows plus a truncation flag.

    Returns:
        {
            "headers": [str],
            "rows": [[str, ...], ...],   # each row is list of cell strings (aligned to headers)
            "total_rows": int,           # rows in the original file
            "truncated": bool,           # True if rows past row_limit were discarded
        }
    """
    df_full = _read_dataframe(filename, content, delimiter=delimiter)
    total = int(len(df_full))
    truncated = total > row_limit
    df = df_full.head(row_limit)

    df = df.fillna("")
    headers = [str(c) for c in df.columns]
    rows: List[List[str]] = [[str(v) for v in row] for row in df.values.tolist()]

    return {
        "headers": headers,
        "rows": rows,
        "total_rows": total,
        "truncated": truncated,
    }

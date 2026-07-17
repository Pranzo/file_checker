"""Domain file catalog & fuzzy filename mapping.

The system is pre-configured with 21 core domain files. When a user uploads
sample files, we try to auto-map filenames to templates using fuzzy string
matching (rapidfuzz). Match confidence < 85% falls back to manual mapping.
"""
from __future__ import annotations

import re
from typing import List, Optional, Tuple

from rapidfuzz import fuzz

DOMAIN_FILES: List[str] = [
    "Candidate Master",
    "Requisition Master",
    "Position Master",
    "User Master",
    "Job Application Details",
    "Offer Details",
    "Onboarding Status",
    "Employee Profile",
    "Organization Structure",
    "Salary Structure",
    "Payroll Inputs",
    "Leave Balances",
    "Attendance Logs",
    "Performance Ratings",
    "Training Records",
    "Expense Claims",
    "Separation Requests",
    "Timesheet Approvals",
    "Benefits Enrollment",
    "Audit Trail Logs",
    "System Configuration Matrix",
]

MATCH_THRESHOLD = 85  # rapidfuzz score out of 100


def _normalize(name: str) -> str:
    name = re.sub(r"\.[^.]+$", "", name)  # drop extension
    name = re.sub(r"[_\-]+", " ", name)
    name = re.sub(r"\s+", " ", name).strip().lower()
    return name


def best_match(filename: str, candidates: List[str]) -> Tuple[Optional[str], float]:
    """Return (best_candidate, score) or (None, best_score) if none clear the threshold."""
    if not candidates:
        return None, 0.0
    norm = _normalize(filename)
    best: Tuple[Optional[str], float] = (None, 0.0)
    for c in candidates:
        score = fuzz.token_set_ratio(norm, _normalize(c))
        if score > best[1]:
            best = (c, score)
    return best


def match_filename_to_template(filename: str, template_names: List[str]) -> dict:
    """Try to fuzzy-match a filename to one of the given template names.

    Falls back to the domain-file catalog when no user-defined templates match.
    Returns:
        {
            "matched": Optional[str],   # template name if >=85% confidence, else None
            "score": float,
            "domain_hint": Optional[str],  # nearest domain catalog entry (informational)
            "domain_score": float,
        }
    """
    matched, score = best_match(filename, template_names)
    domain_hint, domain_score = best_match(filename, DOMAIN_FILES)
    return {
        "matched": matched if score >= MATCH_THRESHOLD else None,
        "score": round(score, 2),
        "domain_hint": domain_hint if domain_score >= MATCH_THRESHOLD else None,
        "domain_score": round(domain_score, 2),
    }

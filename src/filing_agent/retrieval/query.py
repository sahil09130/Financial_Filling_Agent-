"""What a question says about year and basis, used to filter the search."""

import re

from qdrant_client import models

YEAR_PATTERNS = [
    r"(?<!\d)20\d{2}\s*[-–‑/]\s*(\d{2}|20\d{2})(?!\d)",  # 2024-25
    r"\bFY\s*'?(\d{4}|\d{2})(?![\d\-–‑/])",  # FY25, FY2025
    r"\b31(?:st)?\s+March,?\s+(20\d{2})",
    r"\bMarch\s+31,?\s+(20\d{2})",
]


def years_in(question: str) -> set[int]:
    """Calendar years in which the mentioned financial years end."""
    found: set[int] = set()
    for pattern in YEAR_PATTERNS:
        for match in re.finditer(pattern, question, flags=re.IGNORECASE):
            end = int(match[1])
            found.add(end if end > 100 else 2000 + end)
    return found


def label(end: int) -> str:
    return f"FY{end - 1}-{end % 100:02d}"


def report_year(question: str, indexed: set[str]) -> str | None:
    """Which report to search. A comparison uses the later year's report."""
    years = years_in(question)
    if not years:
        return None
    # A year without its own report appears as the comparative in the next one.
    for end in (max(years), max(years) + 1):
        if label(end) in indexed:
            return label(end)
    return None


def bases(question: str) -> list[str] | None:
    """Consolidated unless the question says otherwise. Unlabelled chunks always pass."""
    lowered = question.lower()
    standalone = "standalone" in lowered
    if standalone and "consolidated" in lowered:
        return None
    return ["standalone" if standalone else "consolidated", "unknown"]


def metadata_filter(question: str, indexed: set[str]) -> models.Filter:
    conditions: list[models.Condition] = []
    if year := report_year(question, indexed):
        conditions.append(models.FieldCondition(key="year", match=models.MatchValue(value=year)))
    if allowed := bases(question):
        conditions.append(models.FieldCondition(key="basis", match=models.MatchAny(any=allowed)))
    return models.Filter(must=conditions)

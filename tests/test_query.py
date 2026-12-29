import pytest

from filing_agent.retrieval.query import bases, report_year, years_in

INDEXED = {"FY2023-24", "FY2024-25", "FY2025-26"}


@pytest.mark.parametrize(
    ("question", "years"),
    [
        ("revenue in FY2024-25", {2025}),
        ("revenue in FY25 against FY2023-24", {2025, 2024}),
        ("cash on 31 March 2026", {2026}),
        ("headcount as of March 31, 2025", {2025}),
        ("why did revenue rise?", set()),
    ],
)
def test_years_in(question: str, years: set[int]) -> None:
    assert years_in(question) == years


def test_report_year() -> None:
    assert report_year("growth from FY2023-24 to FY2025-26", INDEXED) == "FY2025-26"
    assert report_year("revenue in FY2022-23", INDEXED) == "FY2023-24"  # comparative column
    assert report_year("revenue in FY2018-19", INDEXED) is None


def test_bases() -> None:
    assert bases("revenue") == ["consolidated", "unknown"]
    assert bases("Standalone profit") == ["standalone", "unknown"]
    assert bases("standalone and consolidated profit") is None

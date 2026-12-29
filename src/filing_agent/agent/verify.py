"""Checks in code, not by the model, that an extraction is supported by its sources."""

import re

from filing_agent.agent.calculator import CalculationError, calculate
from filing_agent.agent.schemas import Extraction, Figure
from filing_agent.ingest.units import UNIT
from filing_agent.models import Chunk
from filing_agent.retrieval.query import YEAR_PATTERNS, bases, years_in

# Size of each money unit in crore.
IN_CRORE = {"crore": 1.0, "lakh": 0.01, "million": 0.1, "billion": 100.0}
NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")


def source_of(source_id: str, chunks: list[Chunk]) -> Chunk | None:
    by_id = {f"S{i}": c for i, c in enumerate(chunks, start=1)}
    return by_id.get(source_id.strip("[] "))


def numbers_in(text: str) -> set[float]:
    """Numbers in a text, leaving out years and dates."""
    for pattern in [*YEAR_PATTERNS, r"\b31(?:st)?\s+March", r"\bMarch\s+31(?:st)?"]:
        text = re.sub(pattern, " ", text, flags=re.IGNORECASE)
    found = set()
    for token in NUMBER.findall(text):
        value = float(token.replace(",", ""))
        is_year = "," not in token and "." not in token and 1990 <= value <= 2100
        if not is_year:
            found.add(value)
    return found


def column_years(chunk: Chunk, value: float) -> set[int]:
    """For a table, the years heading the columns in which the value appears."""
    rows = [
        [cell.strip() for cell in line.strip().strip("|").split("|")]
        for line in chunk.text.splitlines()
        if line.startswith("|")
    ]
    if not rows:
        return set()
    header, years = rows[0], set()
    for row in rows[1:]:
        for column, cell in enumerate(row[: len(header)]):
            if numbers_in_cell(cell) == value:
                years |= years_in(header[column])
    return years


def numbers_in_cell(cell: str) -> float | None:
    match = NUMBER.fullmatch(cell.strip("() -"))
    return float(match[0].replace(",", "")) if match else None


def check_figure(figure: Figure, chunks: list[Chunk], question: str) -> list[str]:
    chunk = source_of(figure.source_id, chunks)
    if chunk is None:
        return [f"{figure.name}: there is no source {figure.source_id!r}"]
    # Not filtered like numbers_in: a figure may itself look like a year.
    printed = {float(t.replace(",", "")) for t in NUMBER.findall(chunk.text)}
    if abs(figure.value) not in printed:
        return [f"{figure.name}: {figure.value:g} is not in {figure.source_id}"]
    problems = []
    allowed = bases(question)
    if allowed and chunk.basis not in allowed:
        problems.append(f"{figure.name}: {figure.source_id} is {chunk.basis}, not {allowed[0]}")
    wanted, columns = years_in(figure.year), column_years(chunk, abs(figure.value))
    if wanted and columns and not wanted & columns:
        problems.append(f"{figure.name}: that value is in another year's column, not {figure.year}")
    units = {u.lower() for u in UNIT.findall(chunk.text)}
    if figure.unit in IN_CRORE and units and figure.unit not in units:
        problems.append(f"{figure.name}: {figure.source_id} states {', '.join(units)}")
    return problems


def compute(extraction: Extraction) -> float:
    """Run the calculator, converting money figures to one unit first."""
    money = [f for f in extraction.figures if f.unit in IN_CRORE]
    target = money[0].unit if money else None
    if extraction.result_unit in IN_CRORE:
        target = extraction.result_unit
    values = {
        f.name: f.value * IN_CRORE[f.unit] / IN_CRORE[target]
        if target and f.unit in IN_CRORE
        else f.value
        for f in extraction.figures
    }
    return calculate(extraction.expression, values)


def verify(
    extraction: Extraction, chunks: list[Chunk], question: str
) -> tuple[list[str], float | None]:
    """Problems found (none means it passed) and the computed result, if any."""
    problems = [p for f in extraction.figures for p in check_figure(f, chunks, question)]
    if len({f.name for f in extraction.figures}) != len(extraction.figures):
        problems.append("Figure names must be different from each other")

    result = None
    if extraction.expression.strip():
        if extraction.result_unit is None:
            problems.append("A computed result needs result_unit")
        try:
            result = compute(extraction)
        except CalculationError as error:
            problems.append(str(error))

    cited = [source_of(i, chunks) for i in extraction.source_ids]
    cited += [source_of(f.source_id, chunks) for f in extraction.figures]
    cited = [c for c in cited if c]
    if not cited:
        problems.append("No valid source is cited")

    # Any other number in the answer was invented, or calculated by the model.
    allowed = numbers_in(question) | {100.0} | {f.value for f in extraction.figures}
    for chunk in cited:
        allowed |= numbers_in(chunk.text)
    if extra := numbers_in(extraction.answer.replace("{result}", " ")) - allowed:
        shown = ", ".join(f"{n:g}" for n in sorted(extra))
        problems.append(
            f"The answer contains {shown}, which no cited source states. "
            "Put arithmetic in expression and write {result}."
        )
    return problems, result

"""Question file format and the scores that need no LLM judge."""

import csv
import math
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, field_validator, model_validator

from filing_agent.models import Answer, Chunk, Unit

Category = Literal["lookup", "calculation", "comparison", "explanation", "unanswerable"]
DEFAULT_TOLERANCE = 0.01  # absolute, in the row's unit


class Question(BaseModel):
    id: str
    question: str
    category: Category
    split: Literal["dev", "test"]
    status: Literal["UNVERIFIED", "VERIFIED"]
    answer: str
    value: float | None = None
    unit: Unit | None = None
    tolerance: float | None = None
    basis: Literal["consolidated", "standalone"] | None = None
    document: str | None = None
    pages: list[int] = []  # any of these PDF pages counts as a correct source

    @field_validator("value", "unit", "tolerance", "basis", "document", mode="before")
    @classmethod
    def blank_is_none(cls, value: object) -> object:
        return None if value == "" else value

    @field_validator("pages", mode="before")
    @classmethod
    def split_pages(cls, value: object) -> object:
        return [p for p in value.split(";") if p] if isinstance(value, str) else value

    @model_validator(mode="after")
    def check_consistency(self) -> "Question":
        answerable = self.category != "unanswerable"
        if answerable != bool(self.document and self.pages):
            raise ValueError(f"{self.id}: only answerable rows have a document and pages")
        if self.value is not None and self.unit is None:
            raise ValueError(f"{self.id}: a value needs a unit")
        return self


def load_questions(path: Path) -> list[Question]:
    with path.open(newline="", encoding="utf-8") as handle:
        questions = [Question.model_validate(row) for row in csv.DictReader(handle)]
    if len({q.id for q in questions}) != len(questions):
        raise ValueError(f"Duplicate question ids in {path}")
    return questions


def is_source(question: Question, document: str, page: int) -> bool:
    return document == question.document and page in question.pages


def first_rank(question: Question, chunks: list[Chunk]) -> int | None:
    """1-based rank of the first retrieved chunk from an expected page."""
    for rank, chunk in enumerate(chunks, start=1):
        if is_source(question, chunk.document, chunk.page):
            return rank
    return None


def number_matches(question: Question, answer: Answer) -> bool:
    if question.value is None or answer.value is None or not answer.found:
        return False
    tolerance = DEFAULT_TOLERANCE if question.tolerance is None else question.tolerance
    # The tiny margin stops float rounding from rejecting an exact boundary.
    close = math.isclose(answer.value, question.value, rel_tol=0, abs_tol=tolerance + 1e-9)
    return close and answer.unit == question.unit


def mean(values: list[float]) -> float | None:
    return sum(values) / len(values) if values else None


class Result(BaseModel):
    """One question's outcome. `answer` is None if the LLM was not run or failed."""

    question: Question
    rank: int | None = None
    answer: Answer | None = None
    error: str | None = None
    pending: bool = False  # not attempted, so not scored
    ragas: dict[str, float] = {}


def summarise(results: list[Result], top_k: int) -> dict[str, float | int | None]:
    """Each score is a mean over the rows it applies to; None means no such rows."""
    answerable = [r for r in results if r.question.category != "unanswerable"]
    scores: dict[str, float | int | None] = {
        "questions": len(results),
        "pending": sum(r.pending for r in results),
        "errors": sum(r.error is not None for r in results),
    }
    for k in sorted({1, 3, top_k}):
        scores[f"hit@{k}"] = mean([float(r.rank is not None and r.rank <= k) for r in answerable])
    scores["mrr"] = mean([1 / r.rank if r.rank else 0.0 for r in answerable])

    # Answer scores only cover rows that were attempted; a failed row counts as wrong.
    attempted = [r for r in results if r.answer is not None or r.error is not None]
    scores["number_exact_match"] = mean(
        [
            float(r.answer is not None and number_matches(r.question, r.answer))
            for r in attempted
            if r.question.value is not None
        ]
    )
    scores["clarification_rate"] = mean(
        [float(r.answer is not None and r.answer.clarification) for r in attempted]
    )
    # Asking the user something back is not a refusal.
    scores["refusal_accuracy"] = mean(
        [
            float(r.answer is not None and not r.answer.found and not r.answer.clarification)
            for r in attempted
            if r.question.category == "unanswerable"
        ]
    )
    # Without this, refusing every question would score full marks above.
    scores["false_refusal_rate"] = mean(
        [
            float(r.answer is not None and not r.answer.found)
            for r in attempted
            if r.question.category != "unanswerable"
        ]
    )
    scores["citation_accuracy"] = mean(
        [
            float(any(is_source(r.question, c.document, c.page) for c in r.answer.citations))
            for r in attempted
            if r.answer is not None and r.answer.found and r.question.document
        ]
    )
    for name in sorted({name for r in results for name in r.ragas}):
        scores[name] = mean([r.ragas[name] for r in results if name in r.ragas])
    return scores

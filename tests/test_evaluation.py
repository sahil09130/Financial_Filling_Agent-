from pathlib import Path

import pytest
from test_answer import chunk

from filing_agent.config import ROOT
from filing_agent.evaluation import (
    Question,
    Result,
    first_rank,
    load_questions,
    number_matches,
    summarise,
)
from filing_agent.models import Answer, Citation


def question(**changes: object) -> Question:
    row = {
        "id": "q",
        "question": "?",
        "category": "lookup",
        "split": "dev",
        "status": "VERIFIED",
        "answer": "made up",
        "value": "15.0",
        "unit": "percent",
        "tolerance": "0.05",
        "document": "infosys_fy2025.pdf",
        "pages": "3;5",
    }
    return Question.model_validate(row | changes)


def test_number_needs_value_within_tolerance_and_same_unit() -> None:
    def answer(value: float, unit: str) -> Answer:
        return Answer(found=True, text="", value=value, unit=unit)

    assert number_matches(question(), answer(15.05, "percent"))
    assert not number_matches(question(), answer(15.2, "percent"))
    assert not number_matches(question(), answer(15.0, "crore"))


def test_rank_is_the_first_expected_page() -> None:
    assert first_rank(question(), [chunk(1), chunk(5), chunk(3)]) == 2
    assert first_rank(question(), [chunk(1)]) is None


def test_summary_penalises_refusing_everything_and_skips_pending_rows() -> None:
    refused = Answer(found=False, text="")
    cited = Answer(
        found=True,
        text="",
        value=15,
        unit="percent",
        citations=[Citation(document="infosys_fy2025.pdf", page=3)],
    )
    unanswerable = question(
        id="u", category="unanswerable", value="", unit="", document="", pages=""
    )
    scores = summarise(
        [
            Result(question=question(), rank=1, answer=cited),
            Result(question=question(id="r"), rank=4, answer=refused),
            Result(question=question(id="p"), pending=True),
            Result(question=unanswerable, answer=refused),
        ],
        top_k=6,
    )

    assert scores["hit@3"] == pytest.approx(1 / 3)
    assert scores["mrr"] == pytest.approx((1 + 0.25) / 3)
    assert scores["number_exact_match"] == 0.5
    assert scores["refusal_accuracy"] == 1
    assert scores["false_refusal_rate"] == 0.5
    assert scores["citation_accuracy"] == 1
    assert scores["pending"] == 1


def test_answerable_row_must_name_its_source() -> None:
    with pytest.raises(ValueError):
        question(pages="")


@pytest.mark.parametrize("name", ["questions.csv", "demo_questions.csv"])
def test_question_files_are_valid(name: str) -> None:
    load_questions(Path(ROOT) / "eval" / name)

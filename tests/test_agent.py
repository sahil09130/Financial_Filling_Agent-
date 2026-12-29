"""The agent with a scripted model and searcher: no network."""

import pytest
from test_answer import chunk

from filing_agent.agent.calculator import CalculationError, calculate
from filing_agent.agent.graph import build_graph, run_agent
from filing_agent.agent.schemas import Extraction, Figure, Understanding
from filing_agent.agent.verify import verify
from filing_agent.answer import NOT_FOUND
from filing_agent.config import Settings

TABLE = """Made-up | amounts in INR crore
| Particulars (INR crore) | FY2024-25 | FY2023-24 |
|---|---|---|
| Revenue | 1,200 | 1,000 |"""


def table():
    return chunk(3).model_copy(update={"text": TABLE, "basis": "consolidated"})


def figure(name: str, value: float, year: str, unit: str = "crore") -> Figure:
    return Figure(name=name, value=value, unit=unit, year=year, source_id="S1")


def extraction(**changes) -> Extraction:
    base = {
        "found": True,
        "figures": [figure("new", 1200, "FY2024-25"), figure("old", 1000, "FY2023-24")],
        "expression": "(new - old) / old * 100",
        "result_unit": "percent",
        "answer_figure": "",
        "answer": "Revenue grew {result} percent, from INR 1,000 crore to INR 1,200 crore.",
        "source_ids": ["S1"],
        "search_again": "",
    }
    return Extraction(**(base | changes))


class Model:
    """Returns the given replies in order."""

    def __init__(self, *replies) -> None:
        self.replies, self.messages = list(replies), []

    def __call__(self, schema, messages):
        self.messages.append(messages)
        reply = self.replies.pop(0)
        assert isinstance(reply, schema)
        return reply


class Searcher:
    years = {"FY2024-25"}

    def search(self, question, query=None):
        return [table()]


PLAN = Understanding(needs_clarification=False, clarifying_question="", search_queries=["x"])
QUESTION = "By what percentage did revenue grow in FY2024-25?"


def run(*replies):
    model = Model(*replies)
    return run_agent(build_graph(model, Searcher(), Settings()), QUESTION), model


def test_calculator_does_the_arithmetic() -> None:
    state, _ = run(PLAN, extraction())
    answer = state["answer"]

    assert (answer.value, answer.unit) == (20, "percent")
    assert answer.text.startswith("Revenue grew 20 percent")
    assert answer.calculation == "(1,200 - 1,000) / 1,000 * 100 = 20"
    assert [c.page for c in answer.citations] == [3]


def test_model_arithmetic_is_rejected_then_corrected() -> None:
    wrong = extraction(expression="", answer="Revenue grew 20 percent.")
    state, model = run(PLAN, wrong, extraction())

    assert state["answer"].value == 20
    assert "rejected" in model.messages[-1][1][1]


def test_gives_up_after_the_retry_limit() -> None:
    wrong = extraction(expression="", answer="Revenue grew 20 percent.")
    state, model = run(PLAN, wrong, wrong, wrong)

    assert state["answer"].text == NOT_FOUND
    assert not model.replies


def test_missing_answer_is_not_retried_without_a_new_search() -> None:
    state, _ = run(PLAN, extraction(found=False, figures=[], expression="", answer=""))

    assert state["answer"].text == NOT_FOUND


def test_a_year_without_a_report_is_searched_not_asked_back() -> None:
    plan = Understanding(
        needs_clarification=True, clarifying_question="Which year?", search_queries=["x"]
    )
    model = Model(plan, extraction(found=False, figures=[], expression="", answer=""))
    graph = build_graph(model, Searcher(), Settings())

    assert run_agent(graph, "Revenue in FY2018-19?")["answer"].text == NOT_FOUND


def test_ambiguous_question_is_asked_back() -> None:
    plan = Understanding(
        needs_clarification=True, clarifying_question="Which year?", search_queries=[]
    )
    state, _ = run(plan)

    assert state["answer"].clarification
    assert state["answer"].text == "Which year?"


@pytest.mark.parametrize(
    ("changed", "problem"),
    [
        ({"figures": [figure("new", 1300, "FY2024-25")], "expression": "new"}, "not in S1"),
        (
            {"figures": [figure("new", 1000, "FY2024-25")], "expression": "new"},
            "another year",
        ),
        (
            {"figures": [figure("new", 1200, "FY2024-25", "lakh")], "expression": "new"},
            "states crore",
        ),
        ({"expression": "1200 / 1000"}, "Use only figure names"),
    ],
)
def test_verification_catches(changed: dict, problem: str) -> None:
    problems, _ = verify(extraction(**changed), [table()], QUESTION)

    assert any(problem in p for p in problems), problems


def test_standalone_source_is_rejected_for_a_consolidated_question() -> None:
    source = table().model_copy(update={"basis": "standalone"})
    problems, _ = verify(extraction(), [source], QUESTION)

    assert any("standalone" in p for p in problems)


@pytest.mark.parametrize("expression", ["__import__('os')", "a ** 99", "a / (a - a)", "100", "b"])
def test_calculator_rejects(expression: str) -> None:
    with pytest.raises(CalculationError):
        calculate(expression, {"a": 2.0})

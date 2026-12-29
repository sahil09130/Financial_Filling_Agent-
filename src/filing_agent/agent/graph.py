"""understand -> retrieve -> extract -> verify, retrying a limited number of times."""

from collections.abc import Callable
from itertools import zip_longest
from typing import Protocol, TypedDict

from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel

from filing_agent.agent.schemas import Extraction, Understanding
from filing_agent.agent.verify import source_of, verify
from filing_agent.answer import NOT_FOUND, format_sources
from filing_agent.config import Settings
from filing_agent.models import Answer, Chunk, Citation
from filing_agent.retrieval.query import report_year, years_in

# (schema, messages) -> an instance of schema
Call = Callable[[type[BaseModel], list[tuple[str, str]]], BaseModel]


class Searcher(Protocol):
    years: set[str]

    def search(self, question: str, query: str | None = None) -> list[Chunk]: ...


UNDERSTAND = """You plan a search of company annual reports. Reports available: {years}.
Ask for clarification only when the question cannot be answered as it stands, for example
a figure with no financial year, or no clear measure. Do not ask about consolidated or
standalone (consolidated is the default), or about a year that has no report.
Write search queries that name the measure and the year."""

EXTRACT = """You answer questions about company annual reports using only the sources given.
- Use consolidated figures unless the question asks for standalone, and say which you used.
- List every figure you rely on, with its value exactly as printed and the source it is from.
- For a comparison take both years from the same source where it shows both.
- Never calculate. If the answer is not printed in a source (a change, a percentage, a ratio,
  a total), put the arithmetic in expression using figure names, set result_unit, and write
  {result} in the answer where the number goes, followed by its unit.
- A percentage change is (new - old) / old * 100.
- State the financial year and unit of every figure.
- If the sources do not contain the answer, set found to false and suggest search_again."""


class State(TypedDict, total=False):
    question: str
    queries: list[str]
    chunks: list[Chunk]
    extraction: Extraction
    problems: list[str]
    result: float | None
    attempts: int
    answer: Answer


def merge(rankings: list[list[Chunk]], limit: int) -> list[Chunk]:
    """Take from each ranking in turn, without repeats."""
    merged: dict[str, Chunk] = {}
    for tier in zip_longest(*rankings):
        for chunk in tier:
            if chunk:
                merged.setdefault(chunk.id, chunk)
    return list(merged.values())[:limit]


def format_number(value: float) -> str:
    text = f"{value:,.2f}"
    return text.rstrip("0").rstrip(".")


def finish(state: State) -> Answer:
    extraction, result = state["extraction"], state.get("result")
    chunks = state["chunks"]
    ids = [*(f.source_id for f in extraction.figures), *extraction.source_ids]
    citations: dict[tuple[str, int], Citation] = {}
    for source_id in ids:
        if chunk := source_of(source_id, chunks):
            citations[(chunk.document, chunk.page)] = Citation(
                document=chunk.document, page=chunk.page, printed_page=chunk.printed_page
            )

    text, value, unit, calculation = extraction.answer, None, None, None
    if result is not None:
        value, unit = round(result, 2), extraction.result_unit
        shown = format_number(value)
        text = text.replace("{result}", shown)
        if shown not in text:
            text = f"{text} Result: {shown}."
        formula = extraction.expression
        # Longest first, so that one name inside another is not replaced early.
        for figure in sorted(extraction.figures, key=lambda f: len(f.name), reverse=True):
            formula = formula.replace(figure.name, format_number(figure.value))
        calculation = f"{formula} = {shown}"
    else:
        for figure in extraction.figures:
            if figure.name == extraction.answer_figure:
                value, unit = figure.value, figure.unit
    return Answer(
        found=True,
        text=text,
        citations=list(citations.values()),
        value=value,
        unit=unit,
        calculation=calculation,
    )


def build_graph(call: Call, searcher: Searcher, settings: Settings):
    def understand(state: State) -> State:
        system = UNDERSTAND.format(years=", ".join(sorted(searcher.years)))
        plan = call(Understanding, [("system", system), ("user", state["question"])])
        # A year with no report is for the search to fail on, not a reason to ask again.
        named_year = bool(years_in(state["question"]))
        unreported = named_year and report_year(state["question"], searcher.years) is None
        if plan.needs_clarification and plan.clarifying_question.strip() and not unreported:
            return {
                "answer": Answer(found=False, clarification=True, text=plan.clarifying_question)
            }
        return {"queries": plan.search_queries[:3] or [state["question"]], "attempts": 0}

    def retrieve(state: State) -> State:
        question = state["question"]
        queries = dict.fromkeys([*state["queries"], question])
        rankings = [searcher.search(question, query) for query in queries]
        return {"chunks": merge(rankings, settings.context_chunks)}

    def extract(state: State) -> State:
        user = f"{format_sources(state['chunks'])}\n\nQuestion: {state['question']}"
        if problems := state.get("problems"):
            user += "\n\nYour last answer was rejected:\n- " + "\n- ".join(problems)
        if not state["chunks"]:
            return {"answer": Answer(found=False, text=NOT_FOUND)}
        return {"extraction": call(Extraction, [("system", EXTRACT), ("user", user)])}

    def check(state: State) -> State:
        extraction, attempts = state["extraction"], state["attempts"]
        if extraction.found:
            problems, result = verify(extraction, state["chunks"], state["question"])
            if not problems:
                return {"answer": finish({**state, "result": result})}
        else:
            problems = []
        query = extraction.search_again.strip()
        new_search = bool(query) and query not in state["queries"]
        if attempts < settings.max_retries and (problems or new_search):
            queries = [query, *state["queries"]] if new_search else state["queries"]
            return {"attempts": attempts + 1, "problems": problems, "queries": queries}
        return {"problems": problems, "answer": Answer(found=False, text=NOT_FOUND)}

    graph = StateGraph(State)
    graph.add_node("understand", understand)
    graph.add_node("retrieve", retrieve)
    graph.add_node("extract", extract)
    graph.add_node("verify", check)
    graph.add_edge(START, "understand")
    graph.add_conditional_edges(
        "understand", lambda s: END if "answer" in s else "retrieve", ["retrieve", END]
    )
    graph.add_edge("retrieve", "extract")
    graph.add_conditional_edges(
        "extract", lambda s: END if "answer" in s else "verify", ["verify", END]
    )
    graph.add_conditional_edges(
        "verify", lambda s: END if "answer" in s else "retrieve", ["retrieve", END]
    )
    return graph.compile()


def llm_call(llm) -> Call:
    def call(schema: type[BaseModel], messages: list[tuple[str, str]]) -> BaseModel:
        structured = llm.with_structured_output(schema, method="json_schema")
        return schema.model_validate(structured.invoke(messages))

    return call


def run_agent(graph, question: str) -> State:
    return graph.invoke({"question": question})

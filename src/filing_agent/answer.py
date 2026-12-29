"""Baseline answering: one LLM call over the retrieved chunks, with checked citations."""

from langchain_core.language_models import BaseChatModel
from pydantic import BaseModel, Field

from filing_agent.models import Answer, Chunk, Citation, Unit

NOT_FOUND = "Not found in the filings."

SYSTEM = """You answer questions about company annual reports using only the sources given.
- Use consolidated figures unless the question asks for standalone, and say which you used.
- State the financial year, currency and unit (crore, lakh, million) of every figure.
- Always write answer as a complete sentence, even when you also fill value.
- Do not calculate. If the answer needs arithmetic, quote the figures and say so.
- If the question asks for one number that a source states, put it in value with its unit.
  Otherwise leave value and unit empty.
- List the ids of the sources that support the answer.
- If the sources do not contain the answer, set found to false."""


class Draft(BaseModel):
    """What the model returns. It names source ids, never page numbers."""

    found: bool = Field(description="Whether the sources answer the question")
    answer: str = Field(description="A complete sentence, or an empty string if not found")
    source_ids: list[str] = Field(description="Ids such as S1 of the supporting sources")
    value: float | None = Field(default=None, description="The number asked for, without commas")
    unit: Unit | None = Field(default=None, description="Unit of value")


def format_sources(chunks: list[Chunk]) -> str:
    return "\n\n".join(
        f"[S{i}] {c.company} {c.year}, basis: {c.basis}, "
        f"section: {c.section or 'unknown'}\n{c.text}"
        for i, c in enumerate(chunks, start=1)
    )


def resolve(draft: Draft, chunks: list[Chunk]) -> Answer:
    """Turn source ids into document and page. An answer with no valid source is rejected."""
    if not draft.found:
        return Answer(found=False, text=NOT_FOUND)
    by_id = {f"S{i}": c for i, c in enumerate(chunks, start=1)}
    citations: dict[tuple[str, int], Citation] = {}
    for source_id in draft.source_ids:
        if chunk := by_id.get(source_id.strip("[] ")):
            citations[(chunk.document, chunk.page)] = Citation(
                document=chunk.document, page=chunk.page, printed_page=chunk.printed_page
            )
    if not citations:
        return Answer(found=False, text=NOT_FOUND)
    return Answer(
        found=True,
        text=draft.answer,
        citations=list(citations.values()),
        value=draft.value,
        unit=draft.unit,
    )


def answer_question(llm: BaseChatModel, question: str, chunks: list[Chunk]) -> Answer:
    if not chunks:
        return Answer(found=False, text=NOT_FOUND)
    structured = llm.with_structured_output(Draft, method="json_schema")
    draft = structured.invoke(
        [("system", SYSTEM), ("user", f"{format_sources(chunks)}\n\nQuestion: {question}")]
    )
    return resolve(Draft.model_validate(draft), chunks)

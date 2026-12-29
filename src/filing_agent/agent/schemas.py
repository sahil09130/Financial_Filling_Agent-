"""What the model is asked to return at each step."""

from pydantic import BaseModel, Field

from filing_agent.models import Unit


class Understanding(BaseModel):
    needs_clarification: bool = Field(description="True only if it cannot be answered as asked")
    clarifying_question: str = Field(description="What to ask the user, or empty")
    search_queries: list[str] = Field(description="1 to 3 short searches, one per figure or topic")


class Figure(BaseModel):
    name: str = Field(description="A short identifier such as revenue_2025")
    value: float = Field(description="Exactly as printed, without commas")
    unit: Unit
    year: str = Field(description="Financial year of the figure, such as FY2024-25")
    source_id: str = Field(description="The source it was read from, such as S1")


class Extraction(BaseModel):
    found: bool = Field(description="Whether the sources answer the question")
    figures: list[Figure] = Field(description="Every figure the answer relies on")
    expression: str = Field(
        description="Arithmetic over figure names if the answer must be computed, else empty"
    )
    result_unit: Unit | None = Field(default=None, description="Unit of the computed result")
    answer_figure: str = Field(
        description="Name of the figure that answers the question, if one does, else empty"
    )
    answer: str = Field(description="Complete sentences. Write {result} for the computed number")
    source_ids: list[str] = Field(description="Ids of all sources that support the answer")
    search_again: str = Field(description="If not found, a different search to try, else empty")

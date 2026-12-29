"""Data types shared across ingestion, retrieval and answering."""

from typing import Literal

from pydantic import BaseModel

Basis = Literal["consolidated", "standalone", "unknown"]
Unit = Literal["crore", "lakh", "million", "billion", "rupees", "percent", "count", "other"]


class Chunk(BaseModel):
    id: str
    company: str
    year: str
    document: str
    page: int  # position in the PDF, 1-based: what a citation link opens
    printed_page: str | None = None  # number printed on the page, if readable
    section: str
    type: Literal["table", "text"]
    basis: Basis
    text: str


class Citation(BaseModel):
    document: str
    page: int
    printed_page: str | None = None


class Answer(BaseModel):
    found: bool
    text: str
    citations: list[Citation] = []
    value: float | None = None  # the single number asked for, if there is one
    unit: Unit | None = None
    calculation: str | None = None  # the arithmetic the calculator did
    clarification: bool = False  # `text` is a question back to the user

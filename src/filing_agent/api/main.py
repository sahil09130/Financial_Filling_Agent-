"""A small local web app: ask a question, then open the cited page. No streaming yet."""

from collections.abc import Callable
from pathlib import Path

import groq
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from filing_agent.models import Answer

PAGE = Path(__file__).with_name("index.html")


class Ask(BaseModel):
    question: str = Field(min_length=1, max_length=500)


def create_app(ask: Callable[[str], Answer], raw_dir: Path) -> FastAPI:
    app = FastAPI(title="Financial Filing Agent")

    @app.get("/")
    def home() -> FileResponse:
        return FileResponse(PAGE)

    @app.get("/info")
    def info() -> dict[str, list[str]]:
        return {"documents": sorted(p.name for p in raw_dir.glob("*.pdf"))}

    @app.post("/ask")
    def ask_question(body: Ask) -> Answer:
        try:
            return ask(body.question)
        except groq.RateLimitError:
            raise HTTPException(429, "Groq rate limit reached. Wait a moment and retry.") from None

    @app.get("/documents/{name}")
    def document(name: str) -> FileResponse:
        # Only names listed from the folder are served, so a path cannot escape it.
        allowed = {p.name: p for p in raw_dir.glob("*.pdf")}
        if name not in allowed:
            raise HTTPException(404, "No such document")
        return FileResponse(
            allowed[name], media_type="application/pdf", content_disposition_type="inline"
        )

    return app

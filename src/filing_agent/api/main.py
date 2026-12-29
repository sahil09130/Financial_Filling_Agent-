"""HTTP API for the web app in `web/`. No streaming yet."""

import io
import threading
from collections.abc import Callable
from pathlib import Path

import groq
import pypdfium2
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field

from filing_agent.api.limit import RateLimiter
from filing_agent.models import Answer

PDFIUM_LOCK = threading.Lock()  # PDFium is not thread-safe


class Ask(BaseModel):
    question: str = Field(min_length=1, max_length=500)


def create_app(
    ask: Callable[[str], Answer],
    raw_dir: Path,
    limiter: RateLimiter | None = None,
    trust_proxy: bool = False,
) -> FastAPI:
    app = FastAPI(title="Financial Filing Agent")

    @app.get("/info")
    def info() -> dict[str, list[str]]:
        return {"documents": sorted(p.name for p in raw_dir.glob("*.pdf"))}

    @app.post("/ask")
    def ask_question(body: Ask, request: Request) -> Answer:
        if limiter:
            client = request.client.host if request.client else "unknown"
            if trust_proxy:  # the header is only reliable behind the host's own proxy
                client = request.headers.get("x-vercel-forwarded-for", client)
            if refusal := limiter.check(client):
                raise HTTPException(429, refusal)
        try:
            return ask(body.question)
        except groq.RateLimitError:
            raise HTTPException(
                429,
                "Groq rate limit reached. The per-minute limit clears quickly; "
                "the daily one takes hours.",
            ) from None

    def find_pdf(name: str) -> Path:
        # Only names listed from the folder are served, so a path cannot escape it.
        allowed = {p.name: p for p in raw_dir.glob("*.pdf")}
        if name not in allowed:
            raise HTTPException(404, "No such document")
        return allowed[name]

    @app.get("/documents/{name}")
    def document(name: str) -> FileResponse:
        return FileResponse(
            find_pdf(name), media_type="application/pdf", content_disposition_type="inline"
        )

    @app.get("/documents/{name}/pages/{number}")
    def page_image(name: str, number: int) -> Response:
        path = find_pdf(name)
        with PDFIUM_LOCK:
            pdf = pypdfium2.PdfDocument(path)
            try:
                if not 1 <= number <= len(pdf):
                    raise HTTPException(404, "No such page")
                image = pdf[number - 1].render(scale=2).to_pil()
            finally:
                pdf.close()
        buffer = io.BytesIO()
        image.save(buffer, format="PNG")
        return Response(buffer.getvalue(), media_type="image/png")

    return app

"""The public demo backend: synthetic data only, indexed in memory at startup."""

import json
import os
import tempfile
import threading
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastembed import SparseTextEmbedding, TextEmbedding
from fastembed.rerank.cross_encoder import TextCrossEncoder
from qdrant_client import QdrantClient

from filing_agent.agent.graph import build_graph, llm_call, run_agent
from filing_agent.api.limit import RateLimiter
from filing_agent.api.main import create_app
from filing_agent.config import Settings
from filing_agent.ingest.index import index_chunks
from filing_agent.llm import make_llm
from filing_agent.models import Answer, Chunk
from filing_agent.retrieval.search import Retriever


def model_cache(root: Path) -> str:
    """Models fetched at build time if they were bundled, else a writable temp folder."""
    bundled = root / "model_cache"
    return str(bundled if bundled.exists() else Path(tempfile.gettempdir()) / "models")


def load_models(
    settings: Settings, cache: str
) -> tuple[TextEmbedding, SparseTextEmbedding, TextCrossEncoder | None]:
    return (
        TextEmbedding(settings.embedding_model, cache_dir=cache),
        SparseTextEmbedding(settings.sparse_model, cache_dir=cache),
        TextCrossEncoder(settings.reranker_model, cache_dir=cache) if settings.rerank else None,
    )


def create_deployed_app(root: Path) -> FastAPI:
    data = root / "deploy" / "demo"
    settings = Settings(raw_dir=data)
    dense, sparse, reranker = load_models(settings, model_cache(root))
    rows = json.loads((data / "chunks.json").read_text(encoding="utf-8"))
    client = QdrantClient(":memory:")
    index_chunks(
        client, dense, sparse, settings.collection, [Chunk.model_validate(r) for r in rows]
    )
    retriever = Retriever(client, settings, dense, sparse, reranker)

    answered: dict[str, Answer] = {}  # repeated questions cost no Groq requests
    lock = threading.Lock()

    def respond(question: str) -> Answer:
        key = " ".join(question.lower().split())
        with lock:
            if key in answered:
                return answered[key]
        try:
            llm = make_llm(settings)
        except RuntimeError as error:
            raise HTTPException(503, str(error)) from None
        answer = run_agent(build_graph(llm_call(llm), retriever, settings), question)["answer"]
        with lock:
            if len(answered) >= 200:
                answered.clear()
            answered[key] = answer
        return answer

    limiter = RateLimiter(per_client=5, window_seconds=600, per_day=40)
    return create_app(respond, data, limiter, trust_proxy="VERCEL" in os.environ)

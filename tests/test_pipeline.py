"""Index and search with real Qdrant (in memory) and a stand-in embedder: no downloads."""

import numpy as np
import pytest
from fastembed import SparseEmbedding
from qdrant_client import QdrantClient
from test_answer import chunk

from filing_agent.config import Settings
from filing_agent.ingest.index import index_chunks
from filing_agent.ingest.parse import batches
from filing_agent.retrieval.search import Retriever


class FakeDense:
    def passage_embed(self, texts, **_):
        return [np.array([1.0, 0.0] if "revenue" in t else [0.0, 1.0]) for t in texts]

    def query_embed(self, question):
        return self.passage_embed([question])


class FakeSparse:
    def passage_embed(self, texts, **_):
        words = ["revenue", "cash"]
        return [
            SparseEmbedding(
                values=np.ones(sum(w in t for w in words)),
                indices=np.array([i for i, w in enumerate(words) if w in t]),
            )
            for t in texts
        ]

    def query_embed(self, question):
        return self.passage_embed([question])


class ReverseReranker:
    def rerank(self, question, documents):
        return list(range(len(documents)))


def make(client: QdrantClient, reranker=None, **flags: bool) -> Retriever:
    settings = Settings(collection="t", top_k=5, **flags)
    return Retriever(client, settings, FakeDense(), FakeSparse(), reranker)


def index(client: QdrantClient, chunks: list) -> None:
    index_chunks(client, FakeDense(), FakeSparse(), "t", chunks)


def test_reindexing_replaces_a_documents_chunks() -> None:
    client = QdrantClient(":memory:")
    index(client, [chunk(1).model_copy(update={"text": "revenue old"}), chunk(2)])
    index(client, [chunk(3).model_copy(update={"text": "revenue new"})])

    assert [c.text for c in make(client).search("revenue")] == ["revenue new"]


@pytest.mark.parametrize("hybrid", [False, True])
def test_filters_keep_the_asked_year_and_basis(hybrid: bool) -> None:
    client = QdrantClient(":memory:")
    rows = [(1, "FY2024-25", "consolidated"), (2, "FY2024-25", "standalone")]
    rows += [(3, "FY2023-24", "consolidated"), (4, "FY2024-25", "unknown")]
    index(
        client,
        [
            chunk(p).model_copy(update={"year": y, "basis": b, "text": "revenue"})
            for p, y, b in rows
        ],
    )
    retriever = make(client, hybrid=hybrid)

    assert {c.page for c in retriever.search("revenue in FY2024-25")} == {1, 4}
    assert {c.page for c in retriever.search("standalone revenue in FY2024-25")} == {2, 4}


def test_reranker_sets_the_final_order() -> None:
    client = QdrantClient(":memory:")
    index(client, [chunk(1).model_copy(update={"text": "revenue"}), chunk(2)])
    plain = [c.page for c in make(client).search("revenue")]
    reranked = [c.page for c in make(client, ReverseReranker()).search("revenue")]

    assert reranked == plain[::-1]


def test_batches_cover_the_range() -> None:
    assert batches(1, 25, 10) == [(1, 10), (11, 20), (21, 25)]

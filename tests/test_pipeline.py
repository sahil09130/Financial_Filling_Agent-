"""Index and search with real Qdrant (in memory) and a stand-in embedder: no downloads."""

import numpy as np
from qdrant_client import QdrantClient
from test_answer import chunk

from filing_agent.ingest.index import index_chunks
from filing_agent.ingest.parse import batches
from filing_agent.retrieval.search import search


class FakeEmbedder:
    def passage_embed(self, texts, **_):
        return [np.array([1.0, 0.0] if "revenue" in t else [0.0, 1.0]) for t in texts]

    def query_embed(self, question):
        return self.passage_embed([question])


def test_reindexing_replaces_a_documents_chunks() -> None:
    client, embedder = QdrantClient(":memory:"), FakeEmbedder()
    old = [chunk(1).model_copy(update={"text": "revenue old"}), chunk(2)]
    index_chunks(client, embedder, "t", old)
    new = [chunk(3).model_copy(update={"text": "revenue new"})]
    index_chunks(client, embedder, "t", new)

    found = search(client, embedder, "t", "revenue", limit=5)

    assert [c.text for c in found] == ["revenue new"]


def test_batches_cover_the_range() -> None:
    assert batches(1, 25, 10) == [(1, 10), (11, 20), (21, 25)]

"""Dense search, with optional metadata filters, BM25 fusion and reranking."""

from fastembed import SparseTextEmbedding, TextEmbedding
from fastembed.rerank.cross_encoder import TextCrossEncoder
from qdrant_client import QdrantClient, models

from filing_agent.config import Settings
from filing_agent.models import Chunk
from filing_agent.retrieval.query import metadata_filter


class Retriever:
    def __init__(
        self,
        client: QdrantClient,
        settings: Settings,
        dense: TextEmbedding,
        sparse: SparseTextEmbedding,
        reranker: TextCrossEncoder | None = None,
    ) -> None:
        self.client, self.settings = client, settings
        self.dense, self.sparse, self.reranker = dense, sparse, reranker
        points = client.scroll(
            settings.collection, limit=100_000, with_payload=["year", "document"]
        )[0]
        self.years = {p.payload["year"] for p in points}
        self.documents = {p.payload["document"] for p in points}

    def search(self, question: str, query: str | None = None) -> list[Chunk]:
        """`question` sets the filters; `query` is what is matched, if it differs."""
        settings = self.settings
        query = query or question
        limit = settings.candidates if self.reranker else settings.top_k
        where = metadata_filter(question, self.years) if settings.metadata_filters else None
        dense = next(iter(self.dense.query_embed(query))).tolist()

        if settings.hybrid:
            sparse = next(iter(self.sparse.query_embed(query)))
            response = self.client.query_points(
                settings.collection,
                prefetch=[
                    models.Prefetch(
                        query=dense, using="dense", filter=where, limit=settings.candidates
                    ),
                    models.Prefetch(
                        query=models.SparseVector(**sparse.as_object()),
                        using="sparse",
                        filter=where,
                        limit=settings.candidates,
                    ),
                ],
                query=models.FusionQuery(fusion=models.Fusion.RRF),
                limit=limit,
            )
        else:
            response = self.client.query_points(
                settings.collection, query=dense, using="dense", query_filter=where, limit=limit
            )
        chunks = [Chunk.model_validate(p.payload) for p in response.points]
        return self.rerank(query, chunks)[: settings.top_k]

    def rerank(self, question: str, chunks: list[Chunk]) -> list[Chunk]:
        if not self.reranker or not chunks:
            return chunks
        scores = self.reranker.rerank(question, [c.text for c in chunks])
        ranked = sorted(zip(scores, chunks, strict=True), key=lambda pair: pair[0], reverse=True)
        return [chunk for _, chunk in ranked]


def open_retriever(client: QdrantClient, settings: Settings) -> Retriever:
    """Load the models the settings ask for."""
    if not client.collection_exists(settings.collection):
        raise RuntimeError("Nothing is indexed yet. Run `filing-agent ingest` first.")
    return Retriever(
        client,
        settings,
        TextEmbedding(settings.embedding_model),
        SparseTextEmbedding(settings.sparse_model),
        TextCrossEncoder(settings.reranker_model) if settings.rerank else None,
    )

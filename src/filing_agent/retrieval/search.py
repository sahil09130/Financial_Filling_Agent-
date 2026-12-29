"""Dense-only search: the baseline that later phases are measured against."""

from fastembed import TextEmbedding
from qdrant_client import QdrantClient

from filing_agent.models import Chunk


def search(
    client: QdrantClient, embedder: TextEmbedding, collection: str, question: str, limit: int
) -> list[Chunk]:
    vector = next(iter(embedder.query_embed(question))).tolist()
    points = client.query_points(collection, query=vector, limit=limit).points
    return [Chunk.model_validate(p.payload) for p in points]

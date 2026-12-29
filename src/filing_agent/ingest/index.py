"""Embed chunks and store them in Qdrant (dense only in the baseline)."""

import uuid

from fastembed import TextEmbedding
from qdrant_client import QdrantClient, models

from filing_agent.models import Chunk


def index_chunks(
    client: QdrantClient, embedder: TextEmbedding, collection: str, chunks: list[Chunk]
) -> None:
    """Replace everything stored for the documents these chunks come from."""
    if not chunks:
        raise ValueError("No chunks to index")
    vectors = list(embedder.passage_embed([c.text for c in chunks], batch_size=16))
    if not client.collection_exists(collection):
        client.create_collection(
            collection,
            vectors_config=models.VectorParams(
                size=len(vectors[0]), distance=models.Distance.COSINE
            ),
        )
    documents = sorted({c.document for c in chunks})
    client.delete(
        collection,
        points_selector=models.Filter(
            must=[models.FieldCondition(key="document", match=models.MatchAny(any=documents))]
        ),
    )
    client.upload_points(
        collection,
        [
            models.PointStruct(
                id=str(uuid.uuid5(uuid.NAMESPACE_URL, chunk.id)),
                vector=vector.tolist(),
                payload=chunk.model_dump(),
            )
            for chunk, vector in zip(chunks, vectors, strict=True)
        ],
    )

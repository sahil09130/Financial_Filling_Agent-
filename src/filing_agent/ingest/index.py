"""Embed chunks and store dense and BM25 vectors in Qdrant."""

import uuid

from fastembed import SparseTextEmbedding, TextEmbedding
from qdrant_client import QdrantClient, models

from filing_agent.models import Chunk


def index_chunks(
    client: QdrantClient,
    dense: TextEmbedding,
    sparse: SparseTextEmbedding,
    collection: str,
    chunks: list[Chunk],
) -> None:
    """Replace everything stored for the documents these chunks come from."""
    if not chunks:
        raise ValueError("No chunks to index")
    texts = [c.text for c in chunks]
    vectors = list(dense.passage_embed(texts, batch_size=16))
    keywords = list(sparse.passage_embed(texts))
    if not client.collection_exists(collection):
        client.create_collection(
            collection,
            vectors_config={
                "dense": models.VectorParams(size=len(vectors[0]), distance=models.Distance.COSINE)
            },
            sparse_vectors_config={
                "sparse": models.SparseVectorParams(modifier=models.Modifier.IDF)
            },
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
                vector={
                    "dense": vector.tolist(),
                    "sparse": models.SparseVector(**words.as_object()),
                },
                payload=chunk.model_dump(),
            )
            for chunk, vector, words in zip(chunks, vectors, keywords, strict=True)
        ],
    )

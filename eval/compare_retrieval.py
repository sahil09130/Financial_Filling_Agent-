"""Retrieval scores as each improvement is added, one at a time. No LLM calls.

    uv run python eval/compare_retrieval.py

Each variant is indexed in memory from the cached parse, so the real index is untouched.
"""

import argparse
import json
import sys
from pathlib import Path

from fastembed import SparseTextEmbedding, TextEmbedding
from fastembed.rerank.cross_encoder import TextCrossEncoder
from qdrant_client import QdrantClient

from filing_agent.config import ROOT, Settings
from filing_agent.evaluation import Question, Result, first_rank, load_questions, summarise
from filing_agent.ingest.chunk import chunk_documents
from filing_agent.ingest.index import index_chunks
from filing_agent.ingest.parse import page_count, parse_pdf
from filing_agent.models import Chunk
from filing_agent.retrieval.search import Retriever

OFF = {"table_chunks": False, "metadata_filters": False, "hybrid": False, "rerank": False}
STEPS = [
    ("baseline", None),
    ("+ table chunks", "table_chunks"),
    ("+ metadata filters", "metadata_filters"),
    ("+ hybrid search", "hybrid"),
    ("+ reranker", "rerank"),
]
METRICS = ["hit@1", "hit@3", "hit@6", "mrr"]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--questions", type=Path, default=ROOT / "eval" / "questions.csv")
    parser.add_argument("--include-unverified", action="store_true", help="not real scores")
    args = parser.parse_args()

    base = Settings(top_k=6)
    questions = [
        q
        for q in load_questions(args.questions)
        if q.category != "unanswerable" and (args.include_unverified or q.status == "VERIFIED")
    ]
    if not questions:
        sys.exit(f"No VERIFIED answerable questions in {args.questions}.")

    dense = TextEmbedding(base.embedding_model)
    sparse = SparseTextEmbedding(base.sparse_model)
    reranker = TextCrossEncoder(base.reranker_model)
    parsed = {
        pdf.stem: list(parse_pdf(pdf, base.processed_dir, 1, page_count(pdf), base.page_batch))
        for pdf in sorted(base.raw_dir.glob("*.pdf"))
    }

    flags = dict(OFF)
    report: dict[str, dict] = {}
    for name, flag in STEPS:
        if flag:
            flags[flag] = True
        settings = base.model_copy(update=flags)
        chunks: list[Chunk] = []
        for stem, docs in parsed.items():
            chunks += chunk_documents(docs, stem, settings.chunk_chars, settings.table_chunks)
        client = QdrantClient(":memory:")
        index_chunks(client, dense, sparse, settings.collection, chunks)
        retriever = Retriever(
            client, settings, dense, sparse, reranker if settings.rerank else None
        )
        if missing := {q.document for q in questions} - retriever.documents:
            sys.exit(f"Not in {base.raw_dir}: {sorted(missing)}")
        report[name] = score(questions, retriever)

    unverified = any(q.status != "VERIFIED" for q in questions)
    if unverified:
        print("NOT A SCORE: unverified rows are included.")
    for split in ("dev", "test"):
        rows = sum(q.split == split for q in questions)
        print(f"\n{split} ({rows} questions)".ljust(22) + "".join(f"{m:>8}" for m in METRICS))
        for name, scores in report.items():
            values = "".join(f"{scores[split].get(m) or 0:8.3f}" for m in METRICS)
            print(f"{name:21}{values}")
    print("\nRank of the first correct chunk (- means not retrieved)")
    print(" " * 6 + "".join(f"{i:>6}" for i in range(len(STEPS))) + "   columns: steps above")
    for q in questions:
        ranks = "".join(f"{report[name]['ranks'][q.id] or '-':>6}" for name, _ in STEPS)
        print(f"{q.id:6}{ranks}")

    out = base.processed_dir / "eval" if unverified else ROOT / "eval" / "results"
    out.mkdir(parents=True, exist_ok=True)
    (out / "retrieval-comparison.json").write_text(json.dumps(report, indent=2))


def score(questions: list[Question], retriever: Retriever) -> dict:
    results = [
        Result(question=q, rank=first_rank(q, retriever.search(q.question))) for q in questions
    ]
    by_split = {
        split: summarise([r for r in results if r.question.split == split], top_k=6)
        for split in ("dev", "test")
    }
    return by_split | {"ranks": {r.question.id: r.rank for r in results}}


if __name__ == "__main__":
    main()

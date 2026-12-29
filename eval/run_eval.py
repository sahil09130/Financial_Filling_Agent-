"""Run the evaluation set. LLM replies are cached, so a stopped run resumes for free.

uv run python eval/run_eval.py --retrieval-only
uv run python eval/run_eval.py --label baseline
uv run --group eval python eval/run_eval.py --label baseline --ragas
"""

import argparse
import asyncio
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import groq
import openai
from fastembed import TextEmbedding
from qdrant_client import QdrantClient

from filing_agent.answer import SYSTEM, Draft, answer_question, format_sources
from filing_agent.config import ROOT, Settings
from filing_agent.evaluation import Question, Result, first_rank, load_questions, summarise
from filing_agent.llm import make_llm
from filing_agent.models import Answer, Chunk
from filing_agent.retrieval.search import search

RATE_LIMITS = (groq.RateLimitError, openai.RateLimitError)


def cache_file(settings: Settings, *parts: str) -> Path:
    key = hashlib.sha256(json.dumps(parts).encode()).hexdigest()[:24]
    return settings.processed_dir / "llm_cache" / f"{key}.json"


def save(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


class Judge:
    """RAGAS metrics on the judge model, one cached score at a time."""

    def __init__(self, settings: Settings) -> None:
        from openai import AsyncOpenAI
        from ragas.llms import llm_factory
        from ragas.metrics import collections as metrics

        assert settings.groq_api_key is not None
        client = AsyncOpenAI(
            api_key=settings.groq_api_key.get_secret_value(),
            base_url="https://api.groq.com/openai/v1",
            max_retries=3,
        )
        llm = llm_factory(settings.judge_model, client=client, temperature=0, max_tokens=3000)
        self.settings = settings
        self.faithfulness = metrics.Faithfulness(llm=llm)
        self.precision = metrics.ContextPrecisionWithReference(llm=llm)
        self.recall = metrics.ContextRecall(llm=llm)
        self.loop = asyncio.new_event_loop()

    def score(self, result: Result, chunks: list[Chunk]) -> None:
        question, answer = result.question, result.answer
        if question.category == "unanswerable" or answer is None:
            return
        contexts = [c.text for c in chunks]
        jobs = {
            "context_precision": (self.precision, {"reference": question.answer}),
            "context_recall": (self.recall, {"reference": question.answer}),
        }
        if answer.found:
            jobs["faithfulness"] = (self.faithfulness, {"response": answer.text})
        for name, (metric, extra) in jobs.items():
            inputs = {"user_input": question.question, "retrieved_contexts": contexts, **extra}
            path = cache_file(self.settings, "ragas", self.settings.judge_model, name, str(inputs))
            if not path.exists():
                value = self.loop.run_until_complete(metric.ascore(**inputs)).value
                save(path, json.dumps(value))
            result.ragas[name] = float(json.loads(path.read_text()))


def cached_answer(settings: Settings, llm, question: str, chunks: list[Chunk]) -> Answer:
    path = cache_file(
        settings,
        "answer",
        settings.llm_provider,
        settings.llm_model,
        SYSTEM,
        json.dumps(Draft.model_json_schema()),
        question,
        format_sources(chunks),
    )
    if path.exists():
        return Answer.model_validate_json(path.read_text(encoding="utf-8"))
    answer = answer_question(llm, question, chunks)
    save(path, answer.model_dump_json())
    return answer


def run(
    settings: Settings, questions: list[Question], retrieval_only: bool, use_ragas: bool
) -> list[Result]:
    client = QdrantClient(path=str(settings.processed_dir / "qdrant"))
    try:
        if not client.collection_exists(settings.collection):
            sys.exit("Nothing is indexed yet. Run `filing-agent ingest` first.")
        indexed = {
            p.payload["document"]
            for p in client.scroll(settings.collection, limit=100_000, with_vectors=False)[0]
        }
        if missing := {q.document for q in questions if q.document} - indexed:
            sys.exit(f"Not indexed, so these scores would be meaningless: {sorted(missing)}")
        embedder = TextEmbedding(settings.embedding_model)
        retrieved = [
            search(client, embedder, settings.collection, q.question, settings.top_k)
            for q in questions
        ]
    finally:
        client.close()

    results = [
        Result(question=q, rank=first_rank(q, c)) for q, c in zip(questions, retrieved, strict=True)
    ]
    if retrieval_only:
        return results

    llm = make_llm(settings)
    judge = Judge(settings) if use_ragas else None
    for number, (result, chunks) in enumerate(zip(results, retrieved, strict=True)):
        try:
            result.answer = cached_answer(settings, llm, result.question.question, chunks)
            if judge:
                judge.score(result, chunks)
        except RATE_LIMITS as error:
            print(f"Rate limit reached, stopping. Run again later to resume.\n{error}")
            for rest in results[number:]:
                rest.pending = rest.answer is None
            break
        except Exception as error:  # one bad reply must not lose the whole run
            result.error = f"{type(error).__name__}: {error}"
        print(f"  {result.question.id} done", flush=True)
    return results


def git_commit() -> str:
    command = ["git", "describe", "--always", "--dirty"]
    done = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
    return done.stdout.strip() or "unknown"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--questions", type=Path, default=ROOT / "eval" / "questions.csv")
    parser.add_argument("--split", choices=["dev", "test", "all"], default="dev")
    parser.add_argument("--label", default="run", help="name of the results file")
    parser.add_argument("--retrieval-only", action="store_true", help="no LLM calls")
    parser.add_argument("--ragas", action="store_true", help="also run the LLM-judged metrics")
    parser.add_argument(
        "--include-unverified",
        action="store_true",
        help="for testing the runner only; the numbers are not scores",
    )
    args = parser.parse_args()

    settings = Settings()
    questions = load_questions(args.questions)
    if args.split != "all":
        questions = [q for q in questions if q.split == args.split]
    if not args.include_unverified:
        questions = [q for q in questions if q.status == "VERIFIED"]
    if not questions:
        sys.exit(f"No VERIFIED questions for split {args.split!r} in {args.questions}.")

    results = run(settings, questions, args.retrieval_only, args.ragas)
    scores = summarise(results, settings.top_k)
    unverified = any(q.status != "VERIFIED" for q in questions)
    # Unverified runs go to the ignored data folder so they cannot pass as results.
    out = settings.processed_dir / "eval" if unverified else ROOT / "eval" / "results"
    report = {
        "commit": git_commit(),
        "split": args.split,
        "unverified_rows_included": unverified,
        "llm_model": None if args.retrieval_only else settings.llm_model,
        "judge_model": settings.judge_model if args.ragas else None,
        "embedding_model": settings.embedding_model,
        "top_k": settings.top_k,
        "scores": scores,
        "results": [r.model_dump(mode="json") for r in results],
    }
    path = out / f"{args.label}-{args.split}.json"
    save(path, json.dumps(report, indent=2))

    if unverified:
        print("\nNOT A SCORE: unverified rows are included.")
    for name, value in scores.items():
        shown = "n/a" if value is None else f"{value:.3f}" if isinstance(value, float) else value
        print(f"{name:20} {shown}")
    print(f"Saved {path}")


if __name__ == "__main__":
    main()

"""`filing-agent ingest`, `filing-agent ask "..."` and `filing-agent serve`."""

import argparse
import sys
import time

from filing_agent.config import Settings


def parse_range(value: str) -> tuple[int, int]:
    try:
        first, last = (int(part) for part in value.split("-"))
    except ValueError:
        raise argparse.ArgumentTypeError(f"expected FIRST-LAST, got {value!r}") from None
    if not 1 <= first <= last:
        raise argparse.ArgumentTypeError(f"invalid page range {value!r}")
    return first, last


def ingest(settings: Settings, pages: tuple[int, int] | None, only: str | None) -> None:
    # Imported here so that `ask` does not need the heavy `ingest` dependencies.
    from fastembed import TextEmbedding
    from qdrant_client import QdrantClient

    from filing_agent.ingest.chunk import chunk_documents, fiscal_year
    from filing_agent.ingest.index import index_chunks
    from filing_agent.ingest.parse import page_count, parse_pdf

    pdfs = sorted(settings.raw_dir.glob("*.pdf"))
    if only:
        pdfs = [p for p in pdfs if p.name == only]
    if not pdfs:
        sys.exit(f"No matching PDF in {settings.raw_dir}")
    for pdf in pdfs:
        fiscal_year(pdf.stem)  # reject a badly named file before the slow parse

    embedder = TextEmbedding(settings.embedding_model)
    client = QdrantClient(path=str(settings.processed_dir / "qdrant"))
    try:
        for pdf in pdfs:
            total = page_count(pdf)
            first, last = pages or (1, total)
            if first > total:
                sys.exit(f"{pdf.name} has only {total} pages")
            last = min(last, total)
            print(f"{pdf.name}: pages {first}-{last} of {total}")
            began = time.perf_counter()
            docs = parse_pdf(pdf, settings.processed_dir, first, last, settings.page_batch)
            chunks = chunk_documents(docs, pdf.stem, settings.chunk_chars)
            index_chunks(client, embedder, settings.collection, chunks)
            tables = sum(c.type == "table" for c in chunks)
            print(
                f"  indexed {len(chunks)} chunks ({tables} table) "
                f"in {time.perf_counter() - began:.0f}s"
            )
    finally:
        client.close()


def ask(settings: Settings, question: str) -> None:
    from fastembed import TextEmbedding
    from qdrant_client import QdrantClient

    from filing_agent.answer import answer_question
    from filing_agent.llm import make_llm
    from filing_agent.retrieval.search import search

    try:
        llm = make_llm(settings)  # fail early if the key is missing
    except RuntimeError as error:
        sys.exit(str(error))
    client = QdrantClient(path=str(settings.processed_dir / "qdrant"))
    try:
        if not client.collection_exists(settings.collection):
            sys.exit("Nothing is indexed yet. Run `filing-agent ingest` first.")
        embedder = TextEmbedding(settings.embedding_model)
        chunks = search(client, embedder, settings.collection, question, settings.top_k)
    finally:
        client.close()
    answer = answer_question(llm, question, chunks)
    print(answer.text)
    for c in answer.citations:
        printed = f" (printed page {c.printed_page})" if c.printed_page else ""
        print(f"  - {c.document}, PDF page {c.page}{printed}")


def serve(settings: Settings, port: int) -> None:
    import uvicorn
    from fastembed import TextEmbedding
    from qdrant_client import QdrantClient

    from filing_agent.answer import answer_question
    from filing_agent.api.main import create_app
    from filing_agent.llm import make_llm
    from filing_agent.models import Answer
    from filing_agent.retrieval.search import search

    try:
        llm = make_llm(settings)
    except RuntimeError as error:
        sys.exit(str(error))
    client = QdrantClient(path=str(settings.processed_dir / "qdrant"))
    try:
        if not client.collection_exists(settings.collection):
            sys.exit("Nothing is indexed yet. Run `filing-agent ingest` first.")
        embedder = TextEmbedding(settings.embedding_model)

        def respond(question: str) -> Answer:
            chunks = search(client, embedder, settings.collection, question, settings.top_k)
            return answer_question(llm, question, chunks)

        # Local machine only: there is no login.
        uvicorn.run(create_app(respond, settings.raw_dir), host="127.0.0.1", port=port)
    finally:
        client.close()


def main() -> None:
    parser = argparse.ArgumentParser(prog="filing-agent")
    commands = parser.add_subparsers(dest="command", required=True)
    ingest_parser = commands.add_parser("ingest", help="parse, chunk and index the PDFs")
    ingest_parser.add_argument("--pages", type=parse_range, help="page range such as 1-20")
    ingest_parser.add_argument("--file", help="only this PDF in data/raw")
    ask_parser = commands.add_parser("ask", help="answer a question")
    ask_parser.add_argument("question")
    serve_parser = commands.add_parser("serve", help="API for the web app")
    serve_parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()

    settings = Settings()
    if args.command == "ingest":
        ingest(settings, args.pages, args.file)
    elif args.command == "ask":
        ask(settings, args.question)
    else:
        serve(settings, args.port)


if __name__ == "__main__":
    main()

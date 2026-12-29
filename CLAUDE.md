# Financial Filing Agent

A production-style agent that answers questions about Infosys annual reports, does the calculations, and cites the source page for every figure. A portfolio project: recruiters will read it and the owner must be able to explain it in interviews. Act as a senior ML engineer.

The approved architecture, phases and constraints are in `docs/PLAN.md`.

## Status
Phases 1-4 are built but measured only on SYNTHETIC demo reports; demo numbers are never reported as project results. All four retrieval switches are on, provisionally: re-run `eval/compare_retrieval.py` on the real reports and keep only what helps. `eval/questions.csv` is empty until the Infosys PDFs are in `data/raw/`. The agent (`src/filing_agent/agent/`) is the default for `ask` and `serve`; `run_eval.py --pipeline simple` gives the comparison. Pending: demo question d15 (stopped by the daily limit), and RAGAS has not been run on the agent. A Next.js chat in `web/` talks to a minimal FastAPI app; streaming, tracing and deployment are not built. A hosted demo backend for Vercel (`app.py`, `deploy/demo/`, synthetic data only, best-effort in-memory rate limit) was prepared at the owner's request; the owner does the deployment. Next: confirm the deploy, then phase 5. Measured Groq limits: 100 requests/day, 8K tokens/min.

## How to work
- Build one phase at a time. At the end of each: run the tests, show the real output, explain the key design choices in simple language, commit, and stop until the owner says continue.
- Check current library documentation before using an API. Do not rely on memory for versions.
- Never fake data, answers or evaluation scores. If something fails or cannot be done, say so.
- Keep the code simple and typed. No abstraction that is not needed yet.
- Secrets go in `.env` (git-ignored) with a `.env.example`. The owner adds keys.

## Constraints
- No Docker on this machine; nothing may require it locally. The Dockerfile is built and checked in GitHub Actions only.
- Do not scrape exchange websites. The owner places the PDFs in `data/raw/`.
- Do not deploy or create accounts without approval. Check current free-tier limits and present options and costs before choosing a host.
- Free tiers only.

## Stack
Python 3.11+ with `uv`; Docling (tables intact, with page numbers); Qdrant (local mode for development, Qdrant Cloud for deployment); dense + sparse hybrid search, metadata filters, cross-encoder reranker; LangGraph; Groq by default with provider and model set in config; FastAPI with streaming; Next.js chat with clickable citations that show the source page; RAGAS plus exact-match number checks; Langfuse; pytest, ruff, GitHub Actions.

## Agent behaviour
1. Work out the company, financial years and metrics the question needs. Ask if ambiguous.
2. Retrieve from tables and from management discussion.
3. Do all arithmetic with a Python calculator tool, never in the LLM.
4. Verify year, unit (crore, lakh, million), currency, and standalone vs consolidated. Default to consolidated and say so.
5. Retry retrieval a limited number of times, then answer "not found in the filings".
6. Cite document and page for every figure.

## Phase notes
- Phase 2: the 50 evaluation questions (lookup, calculation, year comparison, explanation, unanswerable) go in a CSV with proposed answers and page numbers, marked UNVERIFIED. The owner checks each against the PDFs. Only verified rows count in scores.
- Phase 3: report before and after scores for each change.
- Phase 7 README: problem, architecture diagram, demo link, results table with measured numbers only, limitations, setup steps.

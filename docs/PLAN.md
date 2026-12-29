# Financial Filing Agent: Architecture and Phase Plan

## Context
A portfolio project that answers questions about Infosys annual reports, calculates in Python, and cites the source page for every figure. It must hold up to recruiter reading and interview questions, so it favours simple, typed code and measured results.

Current state: `/Users/sahil/Desktop/Finance_Agent ` is empty (the name has a trailing space) and is not a git repo. Apple M1, 8 GB RAM, 33 GB free. Python 3.11/3.12, Node and git are present. `uv` and `gh` are not. No Docker.

Your choices: rename the folder, free tiers only, small local embedding and reranker models, a public GitHub repo that you create.

## Architecture
```
OFFLINE (your Mac)
 PDFs -> Docling -> cached JSON -> chunker + metadata -> embed (dense + BM25) -> Qdrant

ONLINE
 Next.js chat -> FastAPI (streaming) -> LangGraph
    understand: years, metrics, basis (ask if ambiguous)
      -> retrieve: tables + MD&A, hybrid -> rerank
      -> extract figures (value, unit, year, basis, chunk id)
      -> calculator (Python)
      -> verify -> retry (max 2) -> "not found in the filings"
      -> answer with (document, page) citations
 Langfuse traces each step: tokens, cost, latency
```

## Key design choices
| Choice | Pick | Why |
|---|---|---|
| LLM | Groq `openai/gpt-oss-120b`, set in config via LangChain `init_chat_model` | Swapping provider is a config change. Tool support is checked in phase 1. |
| Embeddings | FastEmbed `BAAI/bge-small-en-v1.5` (dense), `Qdrant/bm25` (sparse) | Small, CPU-only, no torch needed at query time |
| Reranker | `Xenova/ms-marco-MiniLM-L-6-v2` (about 80 MB) | Fits a small host |
| Dependencies | Docling in a separate `ingest` group | The backend image does not carry the heavy parser |
| Citations | The LLM returns chunk ids; code looks up document and page | The model cannot invent a page number |
| Arithmetic | Small calculator that parses expressions safely (no `eval`) | Exact and testable |
| Number check | Every number in an answer must come from a cited chunk or the calculator | Catches invented figures |
| Page numbers | PDF page position (the printed number is stored too if readable) | A citation click opens the right page |

**Data rules**
- Reports: Integrated Annual Reports for FY2023-24, FY2024-25 and FY2025-26 (not the US 20-F).
- Default to consolidated, INR, crore, and say so in the answer.
- For year comparisons, take both years from the later report's comparative columns, so restatements do not mix. Single-year lookups use that year's own report.

## Folder structure
```
Finance_Agent/
  pyproject.toml  uv.lock  .env.example  .gitignore  README.md  Dockerfile
  .github/workflows/ci.yml
  docs/PLAN.md
  data/raw/        PDFs (git-ignored)
  data/processed/  parsed JSON, local Qdrant (git-ignored)
  eval/            questions.csv, run_eval.py, results/
  src/filing_agent/
    config.py  models.py  llm.py  cli.py
    ingest/     parse.py  chunk.py  index.py
    retrieval/  search.py  rerank.py
    agent/      graph.py  nodes.py  calculator.py  verify.py
    api/        main.py
  tests/
  web/             Next.js (phase 6)
```
Files are created only in the phase that needs them.

## Setup after approval (before phase 1)
1. Rename the folder to `Finance_Agent`, and save this plan as `docs/PLAN.md`.
2. You reopen Claude Code in the renamed folder and say "continue".
3. Install `uv` with `brew install uv`, then `git init`, `.gitignore`, `.env.example`.
4. You do: download the three reports into `data/raw/` (`infosys_fy2024.pdf`, `infosys_fy2025.pdf`, `infosys_fy2026.pdf`), add `GROQ_API_KEY` to `.env`, create an empty public GitHub repo and send me the URL.

## Phases
Each phase ends with: tests run, real output shown, design choices explained simply, commit, stop.

**1. Baseline.** Docling parse (OCR off, processed in page batches because of 8 GB RAM, results cached). Time a 20-page sample before the full run. Chunk with company, year, section, page, type (table or text) and basis. Dense-only search. `cli.py ask "..."` returns a cited answer.
Done when: a few real questions are answered and you confirm the cited pages in the PDF.

**2. Evaluation set.** 50 questions in `eval/questions.csv`: lookup, calculation, year comparison, explanation, unanswerable. Columns include proposed answer, document, page, unit, basis, split, and status `UNVERIFIED`. Split into about 35 dev (for tuning) and 15 test (held back). The runner scores only `VERIFIED` rows and reports:
- retrieval hit@k and MRR by page (no LLM calls)
- exact match on numbers, with a stated rounding tolerance
- refusal accuracy on unanswerable questions
- RAGAS faithfulness and context metrics

Done when: you have checked the rows and the baseline scores are recorded.

**3. Better retrieval.** One change at a time, with before and after scores for each:
1. table-aware chunks (title, unit and basis attached; header repeated when a table is split)
2. metadata filters
3. hybrid search (dense + BM25, rank fusion)
4. reranker

A change that does not help is reported as such.

**4. Agent.** The LangGraph flow above, with calculator, verification and limited retries. Compare with the improved non-agent pipeline and with the phase 1 baseline.

**5. Production.** FastAPI with streaming, Langfuse tracing (tokens, estimated cost, latency), error and 429 handling, rate limiting, tests with a fake LLM and a tiny fixture so CI needs no keys or PDFs. GitHub Actions runs ruff and pytest, then builds the Dockerfile and checks a health endpoint.

**6. UI and deployment.** Next.js chat with clickable citations that show the source page. Measure backend memory first, then show you current host options and costs. Nothing is deployed and no account is created without your approval.

**7. README.** Problem, diagram, demo link, measured results only, limitations, setup.

## Constraints found while checking (29 Dec 2026)
- **Groq free tier is tight:** 10 requests/min, 100 requests/day, 8K tokens/min and 200K tokens/day per model. The page's Free/Developer labelling was unclear, so confirm it on your console's Limits page.
  - An agent run over 50 questions needs more than one day's quota if it averages over 2 calls per question, and RAGAS adds more.
  - Response: cache LLM responses, make evaluation resumable, keep prompts small, and run RAGAS with a second model that has its own quota. A full evaluation may take several days.
- **Hugging Face Docker Spaces need PRO ($9/month),** so they are outside a free budget.
- **Render free has 512 MB RAM,** likely too small for local models. Cloud Run is the leading candidate, but needs a billing account. Decided in phase 6.
- **Qdrant Cloud free:** suspended after 1 week unused and deleted after 4 weeks. Its docs also say a credit card is required. A keep-alive or re-index script is needed.
- **Qdrant local mode:** the client source shows sparse vectors, IDF and fusion are supported; the README does not say. A test in phase 3 confirms it. It allows one process at a time.

Sources: [Groq limits](https://console.groq.com/docs/rate-limits), [Groq models](https://console.groq.com/docs/models), [HF Spaces](https://huggingface.co/docs/hub/spaces-overview), [Render free](https://render.com/docs/free), [Cloud Run pricing](https://cloud.google.com/run/pricing), [Qdrant Cloud](https://qdrant.tech/documentation/cloud/create-cluster/), [qdrant-client](https://github.com/qdrant/qdrant-client), [FastEmbed models](https://qdrant.github.io/fastembed/examples/Supported_Models/), [Langfuse pricing](https://langfuse.com/pricing)

## Versions (latest on PyPI/npm today; locked in `uv.lock`)
docling 2.159.2, qdrant-client 1.21.0, fastembed 0.10.0, langgraph 1.3.6, ragas 0.4.4, langfuse 5.4.0, fastapi 0.170.2, pytest 9.2.0, ruff 0.17.8, Next.js 16.5.3. Python 3.11. API docs are re-checked in the phase that uses each library.

## Verification
- Each phase: `uv run ruff check`, `uv run pytest`, and a real CLI or API run with output shown.
- Retrieval and answer changes: `uv run python eval/run_eval.py`, with results saved in `eval/results/`.
- Citations: spot-checked against the PDF pages.
- Docker: verified only in GitHub Actions.

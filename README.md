# Financial Filing Agent

Work in progress. See `docs/PLAN.md` for the architecture and phases.

The agent plans the search, retrieves, reads out figures, and then code checks them: each number
must appear in its cited source, arithmetic is done by a Python calculator, and it retries at most
twice before saying the answer was not found.

```
uv sync --group ingest
cp .env.example .env          # add GROQ_API_KEY
# put infosys_fy2024.pdf, infosys_fy2025.pdf, infosys_fy2026.pdf in data/raw/
uv run filing-agent ingest --file infosys_fy2025.pdf --pages 1-20   # timing sample
uv run filing-agent ingest
uv run filing-agent ask "What was consolidated revenue in FY2024-25?"
```

## Hosting the demo (Vercel, two projects from this repo)

The hosted backend (`app.py`) serves only the synthetic demo data in `deploy/demo/`, with a
best-effort rate limit.

1. **Backend project:** root directory = repository root. Environment variable `GROQ_API_KEY`.
2. **Web project:** root directory = `web`. Environment variable `API_URL` = the backend's URL,
   set before the build.

Regenerate the committed demo index with `uv run python scripts/export_demo.py`.

## Demo data

To try the pipeline without the real reports, generate three **synthetic** reports for a
fictional company. All figures are invented.

```
uv run python scripts/make_demo_pdfs.py
export RAW_DIR=data/demo PROCESSED_DIR=data/processed/demo
uv run filing-agent ingest
uv run filing-agent ask "What was consolidated revenue from operations in FY2024-25?"
```

Web app (two terminals, with the same `RAW_DIR` and `PROCESSED_DIR` as above):

```
uv run filing-agent serve --port 8010     # API
cd web && npm install && npm run dev      # http://127.0.0.1:3000
```

The local index can be opened by one process at a time, so stop `serve` before `ingest`,
`ask` or an evaluation run on the same data.

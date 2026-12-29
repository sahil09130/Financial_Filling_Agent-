# Financial Filing Agent

Work in progress. See `docs/PLAN.md` for the architecture and phases.

```
uv sync --group ingest
cp .env.example .env          # add GROQ_API_KEY
# put infosys_fy2024.pdf, infosys_fy2025.pdf, infosys_fy2026.pdf in data/raw/
uv run filing-agent ingest --file infosys_fy2025.pdf --pages 1-20   # timing sample
uv run filing-agent ingest
uv run filing-agent ask "What was consolidated revenue in FY2024-25?"
```

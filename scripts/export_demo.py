"""Copy the demo PDFs and their indexed chunks into deploy/demo/, which is committed.

Run after `filing-agent ingest` on the demo data (see README).
"""

import json
import shutil

from qdrant_client import QdrantClient

from filing_agent.config import ROOT, Settings


def main() -> None:
    settings = Settings()
    out = ROOT / "deploy" / "demo"
    out.mkdir(parents=True, exist_ok=True)
    client = QdrantClient(path=str(ROOT / "data" / "processed" / "demo" / "qdrant"))
    try:
        points = client.scroll(settings.collection, limit=10_000)[0]
    finally:
        client.close()
    chunks = sorted((p.payload for p in points), key=lambda c: c["id"])
    # Only synthetic documents may be published this way.
    if not chunks or any(not c["document"].startswith("zentara_") for c in chunks):
        raise SystemExit("Expected only the synthetic demo documents in the demo index")
    (out / "chunks.json").write_text(json.dumps(chunks, indent=1), encoding="utf-8")
    for name in sorted({c["document"] for c in chunks}):
        shutil.copy(ROOT / "data" / "demo" / name, out / name)
    print(f"{len(chunks)} chunks written to {out}")


if __name__ == "__main__":
    main()

"""Entry point for the hosted demo backend (Vercel). Local use: `filing-agent serve`."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from filing_agent.deploy import create_deployed_app  # noqa: E402

app = create_deployed_app(ROOT)

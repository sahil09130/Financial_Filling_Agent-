"""Build step: download the models so that a cold start does not have to."""

import os
import sys
from pathlib import Path

os.environ["HF_HUB_DISABLE_SYMLINKS"] = "1"  # plain files survive bundling
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from filing_agent.config import Settings  # noqa: E402
from filing_agent.deploy import load_models  # noqa: E402

load_models(Settings(), str(ROOT / "model_cache"))

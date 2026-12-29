"""Settings, read from the environment and `.env`."""

from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")

    groq_api_key: SecretStr | None = None
    llm_provider: str = "groq"
    llm_model: str = "openai/gpt-oss-120b"
    judge_model: str = "openai/gpt-oss-20b"  # RAGAS; has its own free-tier quota
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    collection: str = "filings"
    top_k: int = 6
    # bge-small reads at most 512 tokens, so chunks stay near that size.
    chunk_chars: int = 1500
    page_batch: int = 10
    raw_dir: Path = ROOT / "data" / "raw"
    processed_dir: Path = ROOT / "data" / "processed"

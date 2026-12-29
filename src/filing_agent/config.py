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
    sparse_model: str = "Qdrant/bm25"
    reranker_model: str = "Xenova/ms-marco-MiniLM-L-6-v2"
    collection: str = "filings_hybrid"
    # Retrieval improvements, each switchable so its effect can be measured.
    table_chunks: bool = True  # changing this needs a re-ingest
    metadata_filters: bool = True
    hybrid: bool = True
    rerank: bool = True
    candidates: int = 20  # fetched before fusion and reranking
    context_chunks: int = 8  # most chunks the agent shows the model
    max_retries: int = 2
    top_k: int = 6
    # bge-small reads at most 512 tokens, so chunks stay near that size.
    chunk_chars: int = 1500
    page_batch: int = 10
    raw_dir: Path = ROOT / "data" / "raw"
    processed_dir: Path = ROOT / "data" / "processed"

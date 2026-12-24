from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "CiteFlow"
    app_env: str = "development"
    data_dir: Path = Field(default_factory=lambda: Path(__file__).resolve().parents[1] / "data")

    embedding_backend: str = "hash"
    fastembed_model: str = "BAAI/bge-small-zh-v1.5"
    vector_dimension: int = 384

    llm_provider: str = "deterministic"
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "qwen2.5:3b"

    retrieval_k: int = 5
    retrieval_candidates: int = 12
    rrf_k: int = 60
    min_relevance: float = 0.22

    database_url: str | None = None
    redis_url: str | None = None
    cache_ttl_seconds: int = 300


@lru_cache
def get_settings() -> Settings:
    return Settings()


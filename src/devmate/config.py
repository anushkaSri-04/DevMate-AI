
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application configuration loaded from environment variables."""

    # GitHub configuration
    github_token: str
    github_api_base_url: str = "https://api.github.com"

    # Hierarchical retrieval configuration
    hierarchical_index_enabled: bool = False

    # Repository indexing limits
    max_python_files: int = 200
    max_file_size_bytes: int = 100_000

    # LLM provider
    llm_provider: Literal["gemini", "ollama"] = "gemini"

    # Gemini configuration
    gemini_api_key: str | None = None
    gemini_model: str = "gemini-2.5-flash"

    # Ollama configuration
    ollama_model: str = "qwen2.5-coder:7b"
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_num_ctx: int = 8192
    ollama_max_tokens: int = 512
    ollama_keep_alive: str = "15m"
    ollama_temperature: float = 0.1
    ollama_prompt_char_budget: int = 4500

    # Hierarchical retrieval configuration
    hierarchical_retrieval_enabled: bool = False
    hierarchical_top_modules: int = 2
    hierarchical_top_files: int = 4

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()

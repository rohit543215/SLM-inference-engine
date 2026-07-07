"""
Centralised configuration — reads from environment / .env file.
"""

from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ── Ollama model tags ─────────────────────────────────────────────────────
    # The project is organized around a single supported Ollama model.
    qwen_tag: str = Field(default="qwen2.5-coder:1.5b")

    # ── Groq settings ─────────────────────────────────────────────────────────
    groq_api_key: str | None = Field(default=None)
    groq_base_url: str = Field(default="https://api.groq.com/openai/v1")
    groq_model: str = Field(default="llama-3.1-8b-instant")
    groq_input_cost_per_million: float = Field(default=0.0)
    groq_output_cost_per_million: float = Field(default=0.0)

    # ── Optimizer / cache settings ────────────────────────────────────────────
    prompt_complexity_threshold: int = Field(default=500)
    prompt_keyword_threshold: int = Field(default=2)
    prompt_simple_length_threshold: int = Field(default=180)
    quality_escalation_threshold: int = Field(default=3)
    cache_db_path: str = Field(default="optimizer.sqlite3")
    dashboard_recent_limit: int = Field(default=50)

    # ── Inference knobs ───────────────────────────────────────────────────────
    n_ctx: int = Field(default=512)
    n_threads: int = Field(default=8)
    n_gpu_layers: int = Field(default=0)

    # ── API settings ──────────────────────────────────────────────────────────
    host: str = Field(default="0.0.0.0")
    port: int = Field(default=8000)
    reload: bool = Field(default=False)
    log_level: str = Field(default="info")

    # ── MLflow ────────────────────────────────────────────────────────────────
    mlflow_tracking_uri: str = Field(default="./mlruns")
    mlflow_experiment_name: str = Field(default="slm-inference-engine")

    # ── Streaming ─────────────────────────────────────────────────────────────
    stream_chunk_delay: float = Field(default=0.01)

    # ── HuggingFace ───────────────────────────────────────────────────────────
    huggingface_token: str | None = Field(default=None)

    @property
    def ollama_model_tags(self) -> dict[str, str]:
        """Maps the supported friendly name to its Ollama tag."""
        return {
            "qwen": self.qwen_tag,
        }


settings = Settings()

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "VideoMind Agent"
    environment: str = "development"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    gemini_embedding_model: str = "gemini-embedding-2"
    gemini_translation_max_output_tokens: int = 8192
    whisper_model: str = "small"
    whisper_device: str = "cpu"
    whisper_compute_type: str = "int8"
    max_upload_mb: int = 500
    max_video_duration_seconds: int = 10800
    data_dir: Path = Path("../data/jobs")
    frontend_origin: str = "http://localhost:5173"
    processing_workers: int = 1
    ffmpeg_timeout_seconds: int = 900
    chat_max_question_chars: int = 1000
    retrieval_top_k: int = 5
    retrieval_min_score: float = 0.08

    model_config = SettingsConfigDict(
        env_file=("../.env", ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    return Settings()

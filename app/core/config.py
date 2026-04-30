# app/core/config.py
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ── Application ─────────────────────────────────────────
    APP_ENV: str = "development"
    APP_DEBUG: bool = True
    APP_LOG_LEVEL: str = "INFO"

    # ── Database ────────────────────────────────────────────
    DATABASE_URL: str = "postgresql+psycopg2://court_user:court_pass@localhost:5432/court_spelling"
    DATABASE_POOL_SIZE: int = 5
    DATABASE_MAX_OVERFLOW: int = 10

    # ── Data paths ──────────────────────────────────────────
    DATA_ROOT: Path = Path("./data/court_spelling")
    RAW_DIR: Path = Path("./data/court_spelling/raw")
    TEXT_DIR: Path = Path("./data/court_spelling/text")
    STRUCTURED_DIR: Path = Path("./data/court_spelling/structured")
    RULES_CANDIDATE_DIR: Path = Path("./data/court_spelling/rules_candidate")
    RULES_REVIEWED_DIR: Path = Path("./data/court_spelling/rules_reviewed")
    EMBEDDINGS_DIR: Path = Path("./data/court_spelling/embeddings")
    REPORTS_DIR: Path = Path("./data/court_spelling/reports")

    # ── Embedding ────────────────────────────────────────────
    # BGE-M3: 한국어·영어·한자 혼용 법률 텍스트에 최적화된 다국어 임베딩 모델
    # 변경 금지 (변경 시 사유 및 벤치마크 결과를 README에 추가할 것)
    EMBEDDING_MODEL: str = "BAAI/bge-m3"
    EMBEDDING_DEVICE: str = "cpu"
    EMBEDDING_BATCH_SIZE: int = 32
    EMBEDDING_DIM: int = 1024

    # ── OCR ─────────────────────────────────────────────────
    OCR_ENABLED: bool = False
    TESSERACT_CMD: str = "/usr/bin/tesseract"
    OCR_LANG: str = "kor+eng"

    # ── FastAPI ──────────────────────────────────────────────
    API_HOST: str = "0.0.0.0"
    API_PORT: int = 8000
    API_WORKERS: int = 1

    @field_validator("DATA_ROOT", "RAW_DIR", "TEXT_DIR", "STRUCTURED_DIR",
                     "RULES_CANDIDATE_DIR", "RULES_REVIEWED_DIR",
                     "EMBEDDINGS_DIR", "REPORTS_DIR", mode="before")
    @classmethod
    def coerce_path(cls, v: str | Path) -> Path:
        return Path(v)

    def ensure_dirs(self) -> None:
        """파이프라인 실행 전 필요 디렉터리가 존재하는지 확인하고 생성한다."""
        for p in [
            self.RAW_DIR, self.TEXT_DIR, self.STRUCTURED_DIR,
            self.RULES_CANDIDATE_DIR, self.RULES_REVIEWED_DIR,
            self.EMBEDDINGS_DIR, self.REPORTS_DIR,
        ]:
            p.mkdir(parents=True, exist_ok=True)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()

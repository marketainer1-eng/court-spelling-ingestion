# app/main.py
from __future__ import annotations

from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import rule_chunks, rule_sets, rules
from app.core.config import get_settings
from app.core.logging import configure_logging, get_logger

settings = get_settings()
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    configure_logging(settings.APP_LOG_LEVEL)
    settings.ensure_dirs()
    logger.info("court_spelling_api_startup", env=settings.APP_ENV)
    yield
    logger.info("court_spelling_api_shutdown")


app = FastAPI(
    title="Court Spelling Ingestion API",
    description=(
        "법원 맞춤법 자료집 제2전정판 데이터 자산화 시스템 – 운영용 룰 조회 최소 API.\n\n"
        "실시간 교정 엔진, 사용자 인증, UI는 이 API 범위 밖입니다."
    ),
    version="0.1.0",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET"],
    allow_headers=["*"],
)

# ── 라우터 등록 ────────────────────────────────────────────────
app.include_router(rule_sets.router, prefix="/rule-sets", tags=["rule-sets"])
app.include_router(rules.router, prefix="/rules", tags=["rules"])
app.include_router(rule_chunks.router, prefix="/rule-chunks", tags=["rule-chunks"])


@app.get("/health", tags=["system"])
async def health_check() -> dict[str, str]:
    return {"status": "ok", "version": "0.1.0"}

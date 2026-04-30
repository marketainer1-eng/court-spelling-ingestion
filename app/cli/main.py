# app/cli/main.py
"""
Court Spelling Ingestion System – Typer CLI 진입점.

사용법:
    court-spelling --help
    court-spelling ingest add <pdf_path>
    court-spelling extract text <job_id>
    court-spelling structure parse <job_id>
    court-spelling rules extract <job_id>
    court-spelling rules validate <job_id>
    court-spelling review build <job_id>
    court-spelling review apply <job_id>
    court-spelling load db <job_id>
    court-spelling embed build <job_id>
    court-spelling quality run <job_id>
"""
from __future__ import annotations

import typer

from app.cli.commands import (
    embed_cmd,
    extract_cmd,
    ingest_cmd,
    load_cmd,
    quality_cmd,
    review_cmd,
    rules_cmd,
    structure_cmd,
)
from app.core.config import get_settings
from app.core.logging import configure_logging

settings = get_settings()

app = typer.Typer(
    name="court-spelling",
    help="법원 맞춤법 자료집 제2전정판 데이터 자산화 파이프라인 CLI",
    no_args_is_help=True,
    rich_markup_mode="rich",
)

# ── 서브커맨드 그룹 등록 ───────────────────────────────────────
app.add_typer(ingest_cmd.app, name="ingest")
app.add_typer(extract_cmd.app, name="extract")
app.add_typer(structure_cmd.app, name="structure")
app.add_typer(rules_cmd.app, name="rules")
app.add_typer(review_cmd.app, name="review")
app.add_typer(load_cmd.app, name="load")
app.add_typer(embed_cmd.app, name="embed")
app.add_typer(quality_cmd.app, name="quality")


@app.callback()
def main(
    log_level: str = typer.Option(
        settings.APP_LOG_LEVEL,
        "--log-level",
        help="로그 레벨: DEBUG | INFO | WARNING | ERROR",
    )
) -> None:
    """법원 맞춤법 자료집 데이터 자산화 파이프라인."""
    configure_logging(log_level)


if __name__ == "__main__":
    app()

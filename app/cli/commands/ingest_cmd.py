# app/cli/commands/ingest_cmd.py
"""
ingest add : 원본 PDF 보존 및 메타데이터 등록

함수명  : add_pdf
인자    : pdf_path (Path) – 등록할 PDF 파일 경로
옵션    : 없음
service : IngestService.add()
실행 예시:
    court-spelling ingest add ./data/court_spelling/raw/법원-맞춤법-자료집-제2전정판.pdf
"""
from __future__ import annotations

from pathlib import Path

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

app = typer.Typer(help="PDF 원본 보존 및 메타데이터 등록", no_args_is_help=True)
console = Console()


@app.command("add")
def add_pdf(
    pdf_path: Path = typer.Argument(
        ...,
        help="등록할 PDF 파일 경로",
        exists=True,
        file_okay=True,
        dir_okay=False,
        resolve_path=True,
    ),
) -> None:
    """
    원본 PDF를 raw/ 디렉터리에 보존하고 메타데이터를 DB에 등록한다.

    - SHA-256 해시 계산 및 중복 등록 방지 (idempotent)
    - metadata.json 생성 (title, edition, publisher, registration_number, sha256 등)
    - DB에 RuleIngestJob 레코드 생성

    실행 예시:
        court-spelling ingest add ./법원-맞춤법-자료집-제2전정판.pdf
    """
    from app.db.base import SessionLocal
    from app.services.ingest_service import IngestService

    console.print(f"[bold blue]► ingest add[/bold blue] {pdf_path}")

    with SessionLocal() as db:
        svc = IngestService(db)
        try:
            job = svc.add(pdf_path)
            table = Table(title="Ingest Job 등록 결과", show_header=True)
            table.add_column("항목", style="cyan")
            table.add_column("값", style="white")
            table.add_row("job_id", str(job.id))
            table.add_row("status", job.status.value)
            table.add_row("sha256", job.sha256[:16] + "...")
            table.add_row("source_path", job.source_path)
            table.add_row("title", job.title)
            table.add_row("edition", job.edition)
            console.print(table)
            console.print(f"\n[bold green]✓ job_id: {job.id}[/bold green]")
            console.print("[dim]다음 단계: court-spelling extract text " + str(job.id) + "[/dim]")
        except FileNotFoundError as exc:
            console.print(f"[bold red]✗ 파일 없음:[/bold red] {exc}")
            raise typer.Exit(code=1)
        except Exception as exc:
            console.print(f"[bold red]✗ 오류:[/bold red] {exc}")
            raise typer.Exit(code=1)

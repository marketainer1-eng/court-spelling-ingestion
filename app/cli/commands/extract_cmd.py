# app/cli/commands/extract_cmd.py
"""
extract text : 페이지 단위 텍스트 추출 (OCR 보강 옵션)

함수명  : extract_text
인자    : job_id (UUID) – 대상 IngestJob ID
옵션    : --ocr / --no-ocr (기본 --no-ocr)
          --ocr-min-len INT (기본 50)
service : ExtractionService.extract_text()
실행 예시:
    court-spelling extract text <job_id>
    court-spelling extract text <job_id> --ocr
    court-spelling extract text <job_id> --ocr --ocr-min-len 30
"""
from __future__ import annotations

import uuid

import typer
from rich.console import Console
from rich.table import Table

app = typer.Typer(help="페이지 단위 텍스트 추출", no_args_is_help=True)
console = Console()


@app.command("text")
def extract_text(
    job_id: uuid.UUID = typer.Argument(..., help="IngestJob UUID"),
    ocr: bool = typer.Option(False, "--ocr/--no-ocr", help="OCR 보강 활성화"),
    ocr_min_len: int = typer.Option(
        50, "--ocr-min-len", help="OCR 보강 기준 최소 텍스트 길이"
    ),
) -> None:
    """
    PDF에서 페이지 단위 텍스트를 추출하고 text/<job_id>/ 에 저장한다.

    OCR 옵션 활성화 시 텍스트가 ocr_min_len 미만인 페이지에만 Tesseract OCR을 적용한다.

    실행 예시:
        court-spelling extract text 550e8400-e29b-41d4-a716-446655440000
        court-spelling extract text 550e8400-e29b-41d4-a716-446655440000 --ocr
    """
    from app.db.base import SessionLocal
    from app.services.extraction_service import ExtractionService

    console.print(f"[bold blue]► extract text[/bold blue] job_id={job_id} ocr={ocr}")

    with SessionLocal() as db:
        svc = ExtractionService(db)
        try:
            result = svc.extract_text(
                job_id=job_id,
                use_ocr=ocr,
                ocr_min_text_len=ocr_min_len,
            )
            table = Table(title="텍스트 추출 결과")
            table.add_column("항목", style="cyan")
            table.add_column("값", style="white")
            table.add_row("job_id", str(job_id))
            table.add_row("total_pages", str(result["total_pages"]))
            table.add_row("ocr_applied", str(ocr))
            table.add_row("output_dir", result["output_dir"])
            console.print(table)
            console.print(f"\n[bold green]✓ {result['total_pages']} 페이지 추출 완료[/bold green]")
            console.print(f"[dim]다음 단계: court-spelling structure parse {job_id}[/dim]")
        except (ValueError, FileNotFoundError) as exc:
            console.print(f"[bold red]✗ 오류:[/bold red] {exc}")
            raise typer.Exit(code=1)
        except Exception as exc:
            console.print(f"[bold red]✗ 예상치 못한 오류:[/bold red] {exc}")
            raise typer.Exit(code=1)

# app/cli/commands/extract_cmd.py
"""
extract text : PDF 페이지 단위 텍스트 추출

사용법:
    court-spelling extract text --input <pdf>                # DB 없이 직접 실행
    court-spelling extract text --job-id <uuid>              # DB IngestJob 기준
    court-spelling extract text --input <pdf> --min-chars 50 # OCR 후보 임계치
    court-spelling extract text --input <pdf> --overwrite    # 기존 결과 덮어쓰기
"""
from __future__ import annotations

import uuid as _uuid
from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table

app = typer.Typer(help="페이지 단위 텍스트 추출", no_args_is_help=True)
console = Console()


@app.command("text")
def extract_text(
    job_id: str = typer.Option(
        None,
        "--job-id",
        help="IngestJob UUID (DB 연동 시 사용)",
        metavar="UUID",
    ),
    input_pdf: Path = typer.Option(
        None,
        "--input",
        "-i",
        help="PDF 파일 경로 (기본값: job의 source_path 또는 metadata.json source_pdf)",
        metavar="PATH",
    ),
    output_dir: Path = typer.Option(
        None,
        "--output",
        "-o",
        help="출력 디렉터리 (기본값: data/court_spelling/text/<job_id>/)",
        metavar="PATH",
    ),
    min_chars: int = typer.Option(
        30,
        "--min-chars",
        help="OCR 보강 후보 판정 임계치 (텍스트 길이 < min_chars)",
    ),
    overwrite: bool = typer.Option(
        False,
        "--overwrite/--no-overwrite",
        help="기존 추출 결과 덮어쓰기",
    ),
    # 하위 호환 옵션 (기존 코드에서 사용하던 --ocr/--no-ocr)
    ocr: bool = typer.Option(
        False,
        "--ocr/--no-ocr",
        help="[미사용] OCR은 다음 단계에서 진행합니다. 이 플래그는 무시됩니다.",
        hidden=True,
    ),
) -> None:
    """
    PDF에서 페이지 단위 텍스트를 추출하고 text/<job_id>/ 에 저장한다.

    \\b
    출력 파일:
      page_NNNN.txt          텍스트 레이어 있는 페이지
      page_NNNN_meta.json    페이지별 메타데이터 (모든 페이지)
      _summary.json          전체 추출 요약
      (reports/)extraction_report.md  마크다운 리포트

    \\b
    예시:
      court-spelling extract text --input data/raw/book.pdf
      court-spelling extract text --job-id 550e8400-... --min-chars 50
      court-spelling extract text --input book.pdf --output /tmp/out --overwrite
    """
    from app.db.base import SessionLocal
    from app.services.extraction_service import ExtractionService

    # ── 입력 검증 ────────────────────────────────────────────────
    parsed_job_id: _uuid.UUID | None = None
    if job_id is not None:
        try:
            parsed_job_id = _uuid.UUID(job_id)
        except ValueError:
            console.print(f"[bold red]✗ 잘못된 UUID:[/bold red] {job_id}")
            raise typer.Exit(code=1)

    if parsed_job_id is None and input_pdf is None:
        console.print(
            "[bold red]✗ --job-id 또는 --input 중 하나는 반드시 지정해야 합니다.[/bold red]"
        )
        raise typer.Exit(code=1)

    if input_pdf is not None and not input_pdf.exists():
        console.print(f"[bold red]✗ PDF 파일 없음:[/bold red] {input_pdf}")
        raise typer.Exit(code=1)

    # ── 실행 헤더 ────────────────────────────────────────────────
    console.print()
    console.print("[bold blue]━━━ Court Spelling › extract text ━━━[/bold blue]")
    if parsed_job_id:
        console.print(f"  job_id    : [cyan]{parsed_job_id}[/cyan]")
    if input_pdf:
        console.print(f"  input     : [cyan]{input_pdf}[/cyan]")
    console.print(f"  min_chars : [cyan]{min_chars}[/cyan]")
    console.print(f"  overwrite : [cyan]{overwrite}[/cyan]")
    console.print()

    with SessionLocal() as db:
        svc = ExtractionService(db)
        try:
            result = svc.run(
                pdf_path=input_pdf,
                job_id=parsed_job_id,
                output_dir=output_dir,
                min_chars=min_chars,
                overwrite=overwrite,
            )
        except (ValueError, FileNotFoundError) as exc:
            console.print(f"[bold red]✗ 오류:[/bold red] {exc}")
            raise typer.Exit(code=1)
        except RuntimeError as exc:
            console.print(f"[bold red]✗ PDF 처리 오류:[/bold red] {exc}")
            raise typer.Exit(code=1)
        except Exception as exc:
            console.print(f"[bold red]✗ 예상치 못한 오류:[/bold red] {exc}")
            raise typer.Exit(code=1)

    # ── 결과 테이블 ──────────────────────────────────────────────
    table = Table(title="텍스트 추출 결과", show_header=True, header_style="bold magenta")
    table.add_column("항목", style="cyan", min_width=20)
    table.add_column("값", style="white")

    table.add_row("job_id", result["job_id"])
    table.add_row("PDF 경로", result["pdf_path"])
    table.add_row("총 페이지", str(result["total_pages"]))
    table.add_row("추출 성공", f"[green]{result['success_pages']}[/green]")
    table.add_row("빈 페이지", str(result["empty_pages"]))
    table.add_row("오류 페이지", f"[red]{result['error_pages']}[/red]" if result["error_pages"] else "0")
    table.add_row(
        "OCR 보강 후보",
        f"[yellow]{result['ocr_candidate_count']}[/yellow]"
        if result["ocr_candidate_count"] else "0",
    )
    table.add_row("출력 디렉터리", result["output_dir"])
    table.add_row("리포트", result["report_path"])

    console.print(table)

    # ── OCR 후보 목록 (있을 경우) ────────────────────────────────
    if result["ocr_candidates"]:
        console.print()
        console.print(
            f"[yellow]! OCR 보강 후보 페이지 ({result['ocr_candidate_count']}개):[/yellow] "
            + ", ".join(str(p) for p in result["ocr_candidates"][:20])
            + ("…" if len(result["ocr_candidates"]) > 20 else "")
        )

    # ── 완료 메시지 ──────────────────────────────────────────────
    console.print()
    if result["error_pages"] == 0:
        console.print(
            f"[bold green]✓ {result['total_pages']} 페이지 추출 완료[/bold green]  "
            f"(성공 {result['success_pages']}, 빈 {result['empty_pages']})"
        )
    else:
        console.print(
            f"[bold yellow]⚠ {result['total_pages']} 페이지 처리 "
            f"(성공 {result['success_pages']}, 빈 {result['empty_pages']}, "
            f"오류 {result['error_pages']})[/bold yellow]"
        )

    console.print(
        f"[dim]다음 단계: court-spelling structure parse {result['job_id']}[/dim]"
    )
    console.print()

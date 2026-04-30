# app/cli/commands/review_cmd.py
"""
review build : 감수용 시트 생성
review apply : 감수 결과 반영

함수명  : build_review_sheet, apply_review
인자    : job_id (UUID)
옵션    : review apply --sheet-path PATH (선택)
service : ReviewService.build_review_sheet(), ReviewService.apply_review()
실행 예시:
    court-spelling review build <job_id>
    court-spelling review apply <job_id>
    court-spelling review apply <job_id> --sheet-path ./custom_review.xlsx
"""
from __future__ import annotations

import uuid
from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table

app = typer.Typer(help="감수용 시트 생성 및 감수 결과 반영", no_args_is_help=True)
console = Console()


@app.command("build")
def build_review_sheet(
    job_id: uuid.UUID = typer.Argument(..., help="IngestJob UUID"),
) -> None:
    """
    rules_candidate/<job_id>/validated.json 을 읽어 감수용 Excel 시트를 생성한다.
    출력 경로: rules_reviewed/<job_id>/review_sheet.xlsx

    시트 컬럼:
    - wrong_pattern, right_pattern, rule_type, category, description, rationale
    - source_page, confidence, hanja_preserved
    - reviewer_approved (감수자 입력: TRUE/FALSE)
    - reviewer_comment, reviewer_right_pattern, reviewer_description

    실행 예시:
        court-spelling review build 550e8400-e29b-41d4-a716-446655440000
    """
    from app.services.review_service import ReviewService

    console.print(f"[bold blue]► review build[/bold blue] job_id={job_id}")

    svc = ReviewService()
    try:
        result = svc.build_review_sheet(job_id)
        table = Table(title="감수 시트 생성 결과")
        table.add_column("항목", style="cyan")
        table.add_column("값", style="white")
        table.add_row("job_id", str(job_id))
        table.add_row("total_rules", str(result["total_rules"]))
        table.add_row("output_path", result["output_path"])
        table.add_row("generated_at", result["generated_at"])
        console.print(table)
        console.print(f"\n[bold green]✓ 감수 시트 생성 완료[/bold green]")
        console.print(f"[dim]감수자가 reviewer_approved 컬럼을 TRUE/FALSE로 작성 후:[/dim]")
        console.print(f"[dim]court-spelling review apply {job_id}[/dim]")
    except FileNotFoundError as exc:
        console.print(f"[bold red]✗ 오류:[/bold red] {exc}")
        raise typer.Exit(code=1)
    except Exception as exc:
        console.print(f"[bold red]✗ 예상치 못한 오류:[/bold red] {exc}")
        raise typer.Exit(code=1)


@app.command("apply")
def apply_review(
    job_id: uuid.UUID = typer.Argument(..., help="IngestJob UUID"),
    sheet_path: Path = typer.Option(
        None,
        "--sheet-path",
        help="감수 완료 Excel 파일 경로 (기본: rules_reviewed/<job_id>/review_sheet.xlsx)",
        exists=False,
        file_okay=True,
        dir_okay=False,
        resolve_path=True,
    ),
) -> None:
    """
    감수자가 작성 완료한 Excel 시트를 읽어 rules_reviewed/<job_id>/reviewed.json 으로 저장.

    - reviewer_approved=TRUE 인 룰만 포함
    - reviewer_right_pattern / reviewer_description 이 있으면 해당 값으로 덮어씀
    - needs_review=False 로 업데이트 (auto_apply는 여전히 false 유지)

    실행 예시:
        court-spelling review apply 550e8400-e29b-41d4-a716-446655440000
        court-spelling review apply 550e8400-e29b-41d4-a716-446655440000 --sheet-path ./my_review.xlsx
    """
    from app.services.review_service import ReviewService

    console.print(f"[bold blue]► review apply[/bold blue] job_id={job_id}")

    svc = ReviewService()
    try:
        result = svc.apply_review(job_id, sheet_path=sheet_path)
        table = Table(title="감수 결과 반영")
        table.add_column("항목", style="cyan")
        table.add_column("값", style="white")
        table.add_row("job_id", str(job_id))
        table.add_row("approved", str(result["approved"]))
        table.add_row("rejected", str(result["rejected"]))
        table.add_row("output_path", result["output_path"])
        console.print(table)
        console.print(f"\n[bold green]✓ 감수 결과 반영 완료 (승인: {result['approved']}, 기각: {result['rejected']})[/bold green]")
        console.print(f"[dim]다음 단계: court-spelling load db {job_id}[/dim]")
    except FileNotFoundError as exc:
        console.print(f"[bold red]✗ 오류:[/bold red] {exc}")
        raise typer.Exit(code=1)
    except Exception as exc:
        console.print(f"[bold red]✗ 예상치 못한 오류:[/bold red] {exc}")
        raise typer.Exit(code=1)

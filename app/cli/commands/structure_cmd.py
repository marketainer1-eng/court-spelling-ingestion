# app/cli/commands/structure_cmd.py
"""
structure parse : 4부 구조 인식 및 섹션 분리

함수명  : parse_structure
인자    : job_id (UUID)
옵션    : 없음
service : StructuringService.parse_structure()
실행 예시:
    court-spelling structure parse <job_id>
"""
from __future__ import annotations

import uuid

import typer
from rich.console import Console
from rich.table import Table

app = typer.Typer(help="4부 구조 인식 및 섹션 분리", no_args_is_help=True)
console = Console()


@app.command("parse")
def parse_structure(
    job_id: uuid.UUID = typer.Argument(..., help="IngestJob UUID"),
) -> None:
    """
    텍스트 추출 결과에서 자료집 4부 구조를 인식하고 섹션을 분리한다.
    결과는 structured/<job_id>/part_XX.json 으로 저장된다.

    실행 예시:
        court-spelling structure parse 550e8400-e29b-41d4-a716-446655440000
    """
    from app.services.structuring_service import StructuringService

    console.print(f"[bold blue]► structure parse[/bold blue] job_id={job_id}")

    svc = StructuringService()
    try:
        result = svc.parse_structure(job_id)
        table = Table(title="구조 인식 결과")
        table.add_column("항목", style="cyan")
        table.add_column("값", style="white")
        table.add_row("job_id", str(job_id))
        table.add_row("total_parts", str(result["total_parts"]))
        table.add_row("output_dir", result["output_dir"])
        console.print(table)

        part_table = Table(title="부별 섹션 수")
        part_table.add_column("부", style="cyan")
        part_table.add_column("카테고리", style="white")
        part_table.add_column("섹션 수", style="yellow")
        for p in result["parts"]:
            part_table.add_row(
                str(p["part_number"]),
                p["category"],
                str(p["section_count"]),
            )
        console.print(part_table)
        console.print(f"\n[bold green]✓ {result['total_parts']}부 구조 인식 완료[/bold green]")
        console.print(f"[dim]다음 단계: court-spelling rules extract {job_id}[/dim]")
    except FileNotFoundError as exc:
        console.print(f"[bold red]✗ 오류:[/bold red] {exc}")
        raise typer.Exit(code=1)
    except Exception as exc:
        console.print(f"[bold red]✗ 예상치 못한 오류:[/bold red] {exc}")
        raise typer.Exit(code=1)

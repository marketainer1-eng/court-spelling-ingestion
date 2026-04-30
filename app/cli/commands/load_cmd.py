# app/cli/commands/load_cmd.py
"""
load db : PostgreSQL 적재 (idempotent)

함수명  : load_db
인자    : job_id (UUID)
옵션    : 없음
service : RuleService.load_to_db()
실행 예시:
    court-spelling load db <job_id>
"""
from __future__ import annotations

import uuid

import typer
from rich.console import Console
from rich.table import Table

app = typer.Typer(help="PostgreSQL 적재 (idempotent)", no_args_is_help=True)
console = Console()


@app.command("db")
def load_db(
    job_id: uuid.UUID = typer.Argument(..., help="IngestJob UUID"),
) -> None:
    """
    rules_reviewed/<job_id>/reviewed.json 또는
    rules_candidate/<job_id>/validated.json 을 PostgreSQL에 idempotent하게 적재한다.

    적재 원칙:
    - wrong_pattern + rule_set_id 중복 시 SKIP (덮어쓰기 금지)
    - auto_apply=false, needs_review=true 강제
    - priority=100 고정 (추출 단계 기본값)
    - 모든 적재 이력은 rule_audit_logs에 기록

    실행 예시:
        court-spelling load db 550e8400-e29b-41d4-a716-446655440000
    """
    from app.db.base import SessionLocal
    from app.services.rule_service import RuleService

    console.print(f"[bold blue]► load db[/bold blue] job_id={job_id}")

    with SessionLocal() as db:
        svc = RuleService(db)
        try:
            result = svc.load_to_db(job_id)
            table = Table(title="DB 적재 결과")
            table.add_column("항목", style="cyan")
            table.add_column("값", style="white")
            table.add_row("job_id", str(job_id))
            table.add_row("created", str(result["created"]))
            table.add_row("skipped (중복)", str(result["skipped"]))
            table.add_row("failed", str(result["failed"]))
            console.print(table)

            if result["failed"] > 0:
                console.print(
                    f"[bold yellow]⚠ {result['failed']}개 적재 실패 – 로그를 확인하세요.[/bold yellow]"
                )
            console.print(
                f"\n[bold green]✓ {result['created']}개 룰 적재 완료[/bold green]"
            )
            console.print(f"[dim]다음 단계: court-spelling embed build {job_id}[/dim]")
        except (ValueError, FileNotFoundError) as exc:
            console.print(f"[bold red]✗ 오류:[/bold red] {exc}")
            raise typer.Exit(code=1)
        except Exception as exc:
            console.print(f"[bold red]✗ 예상치 못한 오류:[/bold red] {exc}")
            raise typer.Exit(code=1)

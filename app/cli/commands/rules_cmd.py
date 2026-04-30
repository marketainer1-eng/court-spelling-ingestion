# app/cli/commands/rules_cmd.py
"""
rules extract  : 룰 후보 추출
rules validate : Pydantic 검증

함수명  : extract_rules, validate_rules
인자    : job_id (UUID)
옵션    : 없음
service : RuleService.extract_candidates(), RuleService.validate_candidates()
실행 예시:
    court-spelling rules extract <job_id>
    court-spelling rules validate <job_id>
"""
from __future__ import annotations

import uuid

import typer
from rich.console import Console
from rich.table import Table

app = typer.Typer(help="룰 후보 추출 및 검증", no_args_is_help=True)
console = Console()


@app.command("extract")
def extract_rules(
    job_id: uuid.UUID = typer.Argument(..., help="IngestJob UUID"),
) -> None:
    """
    structured/<job_id>/ 에서 룰 후보를 추출하여 rules_candidate/<job_id>/candidates.json 에 저장.

    원칙:
    - LLM 사용 금지 (deterministic 패턴 매칭)
    - auto_apply=false, needs_review=true 강제
    - priority 기본값 100
    - 출처 페이지 없는 룰 생성 금지
    - 단일 항목에서 여러 룰 발생 시 분리 (합치기 금지)

    실행 예시:
        court-spelling rules extract 550e8400-e29b-41d4-a716-446655440000
    """
    from app.db.base import SessionLocal
    from app.services.rule_service import RuleService

    console.print(f"[bold blue]► rules extract[/bold blue] job_id={job_id}")

    with SessionLocal() as db:
        svc = RuleService(db)
        try:
            result = svc.extract_candidates(job_id)
            table = Table(title="룰 후보 추출 결과")
            table.add_column("항목", style="cyan")
            table.add_column("값", style="white")
            table.add_row("job_id", str(job_id))
            table.add_row("total_candidates", str(result["total_candidates"]))
            table.add_row("errors", str(result["error_count"]))
            table.add_row("output_dir", result["output_dir"])
            console.print(table)

            if result["error_count"] > 0:
                console.print(f"[bold yellow]⚠ {result['error_count']}개 추출 오류 발생[/bold yellow]")
                for err in result["errors"]:
                    console.print(f"  [red]• {err['file']}: {err['error']}[/red]")

            console.print(f"\n[bold green]✓ {result['total_candidates']}개 후보 추출 완료[/bold green]")
            console.print(f"[dim]다음 단계: court-spelling rules validate {job_id}[/dim]")
        except FileNotFoundError as exc:
            console.print(f"[bold red]✗ 오류:[/bold red] {exc}")
            raise typer.Exit(code=1)
        except Exception as exc:
            console.print(f"[bold red]✗ 예상치 못한 오류:[/bold red] {exc}")
            raise typer.Exit(code=1)


@app.command("validate")
def validate_rules(
    job_id: uuid.UUID = typer.Argument(..., help="IngestJob UUID"),
) -> None:
    """
    rules_candidate/<job_id>/candidates.json 을 Pydantic으로 검증.

    검증 규칙:
    - rule_type=replace 이면 right_pattern 필수
    - priority 0~10000
    - source_page > 0
    - auto_apply=false 강제, needs_review=true 강제

    결과:
    - rules_candidate/<job_id>/validated.json (통과)
    - rules_candidate/<job_id>/validation_errors.json (실패)

    실행 예시:
        court-spelling rules validate 550e8400-e29b-41d4-a716-446655440000
    """
    from app.db.base import SessionLocal
    from app.services.rule_service import RuleService

    console.print(f"[bold blue]► rules validate[/bold blue] job_id={job_id}")

    with SessionLocal() as db:
        svc = RuleService(db)
        try:
            result = svc.validate_candidates(job_id)
            table = Table(title="Pydantic 검증 결과")
            table.add_column("항목", style="cyan")
            table.add_column("값", style="white")
            table.add_row("total", str(result["total"]))
            table.add_row("valid", str(result["valid"]))
            table.add_row("invalid", str(result["invalid"]))
            console.print(table)

            if result["invalid"] > 0:
                console.print(f"[bold yellow]⚠ {result['invalid']}개 검증 실패[/bold yellow]")
                for err in result["errors"][:5]:
                    console.print(f"  [red]• [{err['index']}] {err['error']}[/red]")
                if len(result["errors"]) > 5:
                    console.print(f"  [dim]... 및 {len(result['errors']) - 5}개 더[/dim]")

            console.print(f"\n[bold green]✓ {result['valid']}개 검증 완료[/bold green]")
            console.print(f"[dim]다음 단계: court-spelling review build {job_id}[/dim]")
        except FileNotFoundError as exc:
            console.print(f"[bold red]✗ 오류:[/bold red] {exc}")
            raise typer.Exit(code=1)
        except Exception as exc:
            console.print(f"[bold red]✗ 예상치 못한 오류:[/bold red] {exc}")
            raise typer.Exit(code=1)

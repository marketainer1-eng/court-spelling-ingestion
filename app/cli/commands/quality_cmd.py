# app/cli/commands/quality_cmd.py
"""
quality run : 샘플 문서 품질 검증

함수명  : run_quality
인자    : job_id (UUID)
옵션    : --sample-size INT (기본 50)
service : QualityService.run()
실행 예시:
    court-spelling quality run <job_id>
    court-spelling quality run <job_id> --sample-size 100
"""
from __future__ import annotations

import uuid

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

app = typer.Typer(help="파이프라인 출력 품질 검증", no_args_is_help=True)
console = Console()


@app.command("run")
def run_quality(
    job_id: uuid.UUID = typer.Argument(..., help="IngestJob UUID"),
    sample_size: int = typer.Option(50, "--sample-size", help="샘플 룰 수"),
) -> None:
    """
    파이프라인 출력 품질을 검증하고 보고서를 생성한다.

    검증 항목:
    - source_page 누락 룰 수 (critical)
    - right_pattern 누락 (rule_type=replace) (critical)
    - auto_apply=true 룰 수 (critical – 반드시 0이어야 함)
    - 빈 description 룰 수 (error)
    - 임베딩 미완료 청크 수

    결과는 reports/<job_id>/quality_report_<timestamp>.json 으로 저장된다.

    실행 예시:
        court-spelling quality run 550e8400-e29b-41d4-a716-446655440000
    """
    from app.db.base import SessionLocal
    from app.services.quality_service import QualityService

    console.print(f"[bold blue]► quality run[/bold blue] job_id={job_id}")

    with SessionLocal() as db:
        svc = QualityService(db)
        try:
            report = svc.run(job_id, sample_size=sample_size)

            table = Table(title="품질 검증 결과")
            table.add_column("항목", style="cyan")
            table.add_column("값", style="white")
            table.add_row("job_id", str(job_id))
            table.add_row("total_rule_sets", str(report["total_rule_sets"]))
            table.add_row("total_rules", str(report["total_rules"]))
            table.add_row("이슈 수", str(report["issue_count"]))
            table.add_row("Critical 이슈", str(report["critical_count"]))
            table.add_row("임베딩 미완료", str(report["missing_embeddings"]))
            console.print(table)

            if report["issues"]:
                issue_table = Table(title="발견된 이슈")
                issue_table.add_column("check", style="red")
                issue_table.add_column("severity", style="yellow")
                issue_table.add_column("count", style="white")
                for issue in report["issues"]:
                    issue_table.add_row(
                        issue["check"],
                        issue["severity"],
                        str(issue.get("count", "")),
                    )
                console.print(issue_table)

            cat_table = Table(title="카테고리별 룰 수")
            cat_table.add_column("카테고리", style="cyan")
            cat_table.add_column("룰 수", style="yellow")
            for cat, cnt in report["category_stats"].items():
                cat_table.add_row(cat, str(cnt))
            console.print(cat_table)

            if report["quality_passed"]:
                console.print(
                    Panel(
                        f"[bold green]✓ 품질 검증 통과[/bold green]\n"
                        f"총 {report['total_rules']}개 룰, Critical 이슈 없음",
                        border_style="green",
                    )
                )
            else:
                console.print(
                    Panel(
                        f"[bold red]✗ 품질 검증 실패[/bold red]\n"
                        f"Critical 이슈 {report['critical_count']}건 – 로그를 확인하고 수정하세요.",
                        border_style="red",
                    )
                )
                raise typer.Exit(code=1)

        except (ValueError, FileNotFoundError) as exc:
            console.print(f"[bold red]✗ 오류:[/bold red] {exc}")
            raise typer.Exit(code=1)
        except typer.Exit:
            raise
        except Exception as exc:
            console.print(f"[bold red]✗ 예상치 못한 오류:[/bold red] {exc}")
            raise typer.Exit(code=1)

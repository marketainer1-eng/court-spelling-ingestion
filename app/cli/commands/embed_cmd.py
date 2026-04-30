# app/cli/commands/embed_cmd.py
"""
embed build : 임베딩 생성 및 적재

함수명  : build_embeddings
인자    : job_id (UUID)
옵션    : --rule-set-id UUID (선택 – 특정 RuleSet만 처리)
          --chunk-size INT (기본 512)
          --chunk-overlap INT (기본 64)
service : EmbeddingPipelineService.build_embeddings()
실행 예시:
    court-spelling embed build <job_id>
    court-spelling embed build <job_id> --chunk-size 256
    court-spelling embed build <job_id> --rule-set-id <rule_set_id>
"""
from __future__ import annotations

import uuid
from typing import Optional

import typer
from rich.console import Console
from rich.table import Table

app = typer.Typer(help="BGE-M3 임베딩 생성 및 pgvector 적재", no_args_is_help=True)
console = Console()


@app.command("build")
def build_embeddings(
    job_id: uuid.UUID = typer.Argument(..., help="IngestJob UUID"),
    rule_set_id: Optional[uuid.UUID] = typer.Option(
        None, "--rule-set-id", help="특정 RuleSet UUID (미지정 시 전체)"
    ),
    chunk_size: int = typer.Option(512, "--chunk-size", help="청크 최대 문자 수"),
    chunk_overlap: int = typer.Option(64, "--chunk-overlap", help="청크 간 겹침 문자 수"),
) -> None:
    """
    DB에 적재된 룰 데이터를 청크로 분할하고 BGE-M3 임베딩을 생성하여
    rule_chunks 테이블에 저장한다.

    임베딩 모델: BAAI/bge-m3 (dim=1024, 코사인 유사도)
    인덱스: HNSW (m=16, ef_construction=64)

    처리 흐름:
      1. 룰 목록 조회
      2. 슬라이딩 윈도우 청크 분할
      3. BGE-M3 배치 임베딩
      4. rule_chunks 테이블 저장 (기존 청크 삭제 후 재생성 – idempotent)

    실행 예시:
        court-spelling embed build 550e8400-e29b-41d4-a716-446655440000
        court-spelling embed build 550e8400-e29b-41d4-a716-446655440000 --chunk-size 256 --chunk-overlap 32
    """
    from app.db.base import SessionLocal
    from app.services.embedding_service import EmbeddingPipelineService

    console.print(
        f"[bold blue]► embed build[/bold blue] job_id={job_id} "
        f"chunk_size={chunk_size} overlap={chunk_overlap}"
    )
    console.print("[dim]BGE-M3 모델 로딩 중 (최초 실행 시 시간이 걸립니다)...[/dim]")

    with SessionLocal() as db:
        svc = EmbeddingPipelineService(db)
        try:
            result = svc.build_embeddings(
                job_id=job_id,
                rule_set_id=rule_set_id,
                chunk_size=chunk_size,
                chunk_overlap=chunk_overlap,
            )
            table = Table(title="임베딩 생성 결과")
            table.add_column("항목", style="cyan")
            table.add_column("값", style="white")
            table.add_row("job_id", str(job_id))
            table.add_row("total_rules", str(result["total_rules"]))
            table.add_row("total_chunks", str(result["total_chunks"]))
            table.add_row("embedded_chunks", str(result["embedded_chunks"]))
            console.print(table)
            console.print(
                f"\n[bold green]✓ {result['embedded_chunks']}개 청크 임베딩 완료[/bold green]"
            )
            console.print(f"[dim]다음 단계: court-spelling quality run {job_id}[/dim]")
        except (ValueError, FileNotFoundError) as exc:
            console.print(f"[bold red]✗ 오류:[/bold red] {exc}")
            raise typer.Exit(code=1)
        except Exception as exc:
            console.print(f"[bold red]✗ 예상치 못한 오류:[/bold red] {exc}")
            raise typer.Exit(code=1)

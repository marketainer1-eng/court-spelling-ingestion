"""initial schema: enums + all tables

Revision ID: 0001
Revises:
Create Date: 2026-04-29 00:00:00.000000

"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects import postgresql

revision: str = "0001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # ── Extensions ────────────────────────────────────────────
    op.execute('CREATE EXTENSION IF NOT EXISTS "uuid-ossp"')
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    # ── ENUM types ────────────────────────────────────────────
    rule_category = postgresql.ENUM(
        "legal_writing_convention", "punctuation", "spelling_spacing", "term_purification",
        name="rule_category",
    )
    rule_scope = postgresql.ENUM("global", "document", "section", name="rule_scope")
    rule_pattern_kind = postgresql.ENUM(
        "exact", "prefix", "suffix", "regex", "contains", name="rule_pattern_kind"
    )
    rule_action_type = postgresql.ENUM(
        "replace", "flag", "suggest", name="rule_action_type"
    )
    rule_confidence = postgresql.ENUM("high", "medium", "low", name="rule_confidence")
    rule_example_kind = postgresql.ENUM(
        "wrong", "correct", "context", name="rule_example_kind"
    )
    rule_override_action = postgresql.ENUM(
        "disable", "replace", "adjust_priority", name="rule_override_action"
    )
    rule_audit_change_kind = postgresql.ENUM(
        "created", "updated", "deleted", "approved", "rejected",
        "override_applied", "override_removed",
        name="rule_audit_change_kind",
    )
    ingest_job_status = postgresql.ENUM(
        "pending", "running", "completed", "failed", "partial",
        name="ingest_job_status",
    )

    for enum_type in [
        rule_category, rule_scope, rule_pattern_kind, rule_action_type,
        rule_confidence, rule_example_kind, rule_override_action,
        rule_audit_change_kind, ingest_job_status,
    ]:
        enum_type.create(op.get_bind(), checkfirst=True)

    # ── rule_ingest_jobs ──────────────────────────────────────
    op.create_table(
        "rule_ingest_jobs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("uuid_generate_v4()")),
        sa.Column("source_path", sa.Text, nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False, unique=True),
        sa.Column("title", sa.Text, nullable=False),
        sa.Column("edition", sa.Text, nullable=False),
        sa.Column("publisher", sa.Text, nullable=False),
        sa.Column("registration_number", sa.Text, nullable=False),
        sa.Column("license_review_required", sa.Boolean, nullable=False, server_default="true"),
        sa.Column("status", sa.Enum(name="ingest_job_status", create_type=False),
                  nullable=False, server_default="pending"),
        sa.Column("total_pages", sa.Integer),
        sa.Column("processed_pages", sa.Integer, server_default="0"),
        sa.Column("error_message", sa.Text),
        sa.Column("metadata_json", postgresql.JSONB, nullable=False, server_default="{}"),
        sa.Column("ingested_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.text("NOW()")),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.text("NOW()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.text("NOW()")),
    )
    op.create_index("uq_ingest_jobs_sha256", "rule_ingest_jobs", ["sha256"], unique=True)
    op.create_index("idx_ingest_jobs_status", "rule_ingest_jobs", ["status"])

    # ── rule_sets ─────────────────────────────────────────────
    op.create_table(
        "rule_sets",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("uuid_generate_v4()")),
        sa.Column("ingest_job_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("rule_ingest_jobs.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("name", sa.Text, nullable=False),
        sa.Column("description", sa.Text),
        sa.Column("category", sa.Enum(name="rule_category", create_type=False), nullable=False),
        sa.Column("version", sa.Text, nullable=False, server_default="1.0.0"),
        sa.Column("is_active", sa.Boolean, nullable=False, server_default="false"),
        sa.Column("source_part", sa.SmallInteger, nullable=False),
        sa.Column("source_section", sa.Text),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.text("NOW()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.text("NOW()")),
        sa.CheckConstraint("source_part BETWEEN 1 AND 4", name="chk_source_part_range"),
    )
    op.create_index("idx_rule_sets_category", "rule_sets", ["category"])
    op.create_index("idx_rule_sets_ingest_job", "rule_sets", ["ingest_job_id"])
    op.create_index("idx_rule_sets_active", "rule_sets", ["is_active"])

    # ── rules ─────────────────────────────────────────────────
    op.create_table(
        "rules",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("uuid_generate_v4()")),
        sa.Column("rule_set_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("rule_sets.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("rule_type", sa.Enum(name="rule_action_type", create_type=False), nullable=False),
        sa.Column("scope", sa.Enum(name="rule_scope", create_type=False),
                  nullable=False, server_default="global"),
        sa.Column("category", sa.Enum(name="rule_category", create_type=False), nullable=False),
        sa.Column("pattern_kind", sa.Enum(name="rule_pattern_kind", create_type=False),
                  nullable=False, server_default="exact"),
        sa.Column("wrong_pattern", sa.Text, nullable=False),
        sa.Column("right_pattern", sa.Text),
        sa.Column("description", sa.Text, nullable=False),
        sa.Column("rationale", sa.Text),
        sa.Column("source_page", sa.Integer, nullable=False),
        sa.Column("source_section", sa.Text),
        sa.Column("source_item_id", sa.Text),
        sa.Column("priority", sa.Integer, nullable=False, server_default="100"),
        sa.Column("confidence", sa.Enum(name="rule_confidence", create_type=False),
                  nullable=False, server_default="medium"),
        sa.Column("auto_apply", sa.Boolean, nullable=False, server_default="false"),
        sa.Column("needs_review", sa.Boolean, nullable=False, server_default="true"),
        sa.Column("is_active", sa.Boolean, nullable=False, server_default="false"),
        sa.Column("hanja_preserved", sa.Boolean, nullable=False, server_default="false"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.text("NOW()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.text("NOW()")),
        sa.CheckConstraint("priority BETWEEN 0 AND 10000", name="chk_priority_range"),
        sa.CheckConstraint("source_page > 0", name="chk_source_page_positive"),
        sa.CheckConstraint(
            "rule_type != 'replace' OR right_pattern IS NOT NULL",
            name="chk_replace_needs_right_pattern",
        ),
    )
    op.create_index("idx_rules_rule_set", "rules", ["rule_set_id"])
    op.create_index("idx_rules_category", "rules", ["category"])
    op.create_index("idx_rules_wrong_pattern", "rules", ["wrong_pattern"])
    op.create_index("idx_rules_active", "rules", ["is_active"])
    op.create_index("idx_rules_needs_review", "rules", ["needs_review"])
    op.create_index("idx_rules_source_page", "rules", ["source_page"])

    # ── rule_examples ─────────────────────────────────────────
    op.create_table(
        "rule_examples",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("uuid_generate_v4()")),
        sa.Column("rule_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("rules.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.Enum(name="rule_example_kind", create_type=False), nullable=False),
        sa.Column("text", sa.Text, nullable=False),
        sa.Column("source_page", sa.Integer, nullable=False),
        sa.Column("display_order", sa.SmallInteger, nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.text("NOW()")),
        sa.CheckConstraint("source_page > 0", name="chk_example_source_page"),
    )
    op.create_index("idx_rule_examples_rule", "rule_examples", ["rule_id"])
    op.create_index("idx_rule_examples_kind", "rule_examples", ["kind"])

    # ── rule_exceptions ───────────────────────────────────────
    op.create_table(
        "rule_exceptions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("uuid_generate_v4()")),
        sa.Column("rule_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("rules.id", ondelete="CASCADE"), nullable=False),
        sa.Column("exception_pattern", sa.Text, nullable=False),
        sa.Column("description", sa.Text, nullable=False),
        sa.Column("source_page", sa.Integer, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.text("NOW()")),
        sa.CheckConstraint("source_page > 0", name="chk_exception_source_page"),
    )
    op.create_index("idx_rule_exceptions_rule", "rule_exceptions", ["rule_id"])

    # ── rule_synonyms ─────────────────────────────────────────
    op.create_table(
        "rule_synonyms",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("uuid_generate_v4()")),
        sa.Column("rule_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("rules.id", ondelete="CASCADE"), nullable=False),
        sa.Column("synonym", sa.Text, nullable=False),
        sa.Column("source_page", sa.Integer, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.text("NOW()")),
        sa.CheckConstraint("source_page > 0", name="chk_synonym_source_page"),
        sa.UniqueConstraint("rule_id", "synonym", name="uq_rule_synonyms"),
    )
    op.create_index("idx_rule_synonyms_rule", "rule_synonyms", ["rule_id"])

    # ── rule_overrides ────────────────────────────────────────
    op.create_table(
        "rule_overrides",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("uuid_generate_v4()")),
        sa.Column("rule_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("rules.id", ondelete="CASCADE"), nullable=False),
        sa.Column("override_action",
                  sa.Enum(name="rule_override_action", create_type=False), nullable=False),
        sa.Column("override_value", sa.Text),
        sa.Column("reason", sa.Text, nullable=False),
        sa.Column("created_by", sa.Text, nullable=False, server_default="system"),
        sa.Column("is_active", sa.Boolean, nullable=False, server_default="true"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.text("NOW()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.text("NOW()")),
    )
    op.create_index("idx_rule_overrides_rule", "rule_overrides", ["rule_id"])
    op.create_index("idx_rule_overrides_active", "rule_overrides", ["is_active"])

    # ── rule_audit_logs ───────────────────────────────────────
    op.create_table(
        "rule_audit_logs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("uuid_generate_v4()")),
        sa.Column("rule_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("change_kind",
                  sa.Enum(name="rule_audit_change_kind", create_type=False), nullable=False),
        sa.Column("before_json", postgresql.JSONB),
        sa.Column("after_json", postgresql.JSONB),
        sa.Column("changed_by", sa.Text, nullable=False, server_default="system"),
        sa.Column("change_reason", sa.Text),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.text("NOW()")),
    )
    op.create_index("idx_audit_logs_rule", "rule_audit_logs", ["rule_id"])
    op.create_index("idx_audit_logs_created", "rule_audit_logs", ["created_at"])
    op.create_index("idx_audit_logs_change_kind", "rule_audit_logs", ["change_kind"])

    # ── rule_chunks (pgvector) ────────────────────────────────
    op.create_table(
        "rule_chunks",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("uuid_generate_v4()")),
        sa.Column("rule_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("rules.id", ondelete="CASCADE")),
        sa.Column("rule_set_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("rule_sets.id", ondelete="CASCADE")),
        sa.Column("chunk_text", sa.Text, nullable=False),
        sa.Column("chunk_index", sa.SmallInteger, nullable=False, server_default="0"),
        sa.Column("source_page", sa.Integer, nullable=False),
        sa.Column("embedding", Vector(1024)),
        sa.Column("embedding_model", sa.Text, nullable=False, server_default="BAAI/bge-m3"),
        sa.Column("embedding_at", sa.DateTime(timezone=True)),
        sa.Column("metadata_json", postgresql.JSONB, nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.text("NOW()")),
        sa.CheckConstraint("source_page > 0", name="chk_chunk_source_page"),
    )
    op.create_index("idx_rule_chunks_rule", "rule_chunks", ["rule_id"])
    op.create_index("idx_rule_chunks_rule_set", "rule_chunks", ["rule_set_id"])
    op.create_index("idx_rule_chunks_source_page", "rule_chunks", ["source_page"])

    # HNSW 인덱스는 embedding 컬럼이 채워진 후 별도 생성
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_rule_chunks_embedding
        ON rule_chunks
        USING hnsw (embedding vector_cosine_ops)
        WITH (m = 16, ef_construction = 64)
    """)


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS idx_rule_chunks_embedding")
    op.drop_table("rule_chunks")
    op.drop_table("rule_audit_logs")
    op.drop_table("rule_overrides")
    op.drop_table("rule_synonyms")
    op.drop_table("rule_exceptions")
    op.drop_table("rule_examples")
    op.drop_table("rules")
    op.drop_table("rule_sets")
    op.drop_table("rule_ingest_jobs")

    for enum_name in [
        "ingest_job_status", "rule_audit_change_kind", "rule_override_action",
        "rule_example_kind", "rule_confidence", "rule_action_type",
        "rule_pattern_kind", "rule_scope", "rule_category",
    ]:
        op.execute(f"DROP TYPE IF EXISTS {enum_name}")

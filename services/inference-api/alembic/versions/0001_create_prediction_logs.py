"""create prediction_logs table

Revision ID: 0001_create_prediction_logs
Revises:
Create Date: 2026-11-21 14:25:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001_create_prediction_logs"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "prediction_logs",
        sa.Column("request_id", sa.String(length=64), primary_key=True, nullable=False),
        sa.Column("timestamp", sa.TIMESTAMP(timezone=True), nullable=False),
        sa.Column("model_name", sa.String(length=128), nullable=False),
        sa.Column("model_version", sa.String(length=64), nullable=False),
        sa.Column("model_run_id", sa.String(length=64), nullable=False),
        sa.Column("raw_features", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("score", sa.Float(), nullable=False),
        sa.Column("decision", sa.String(length=32), nullable=False),
        sa.Column("threshold", sa.Float(), nullable=False),
        sa.Column("shadow_score", sa.Float(), nullable=True),
        sa.Column("shadow_decision", sa.String(length=32), nullable=True),
        sa.Column("label", sa.Integer(), nullable=True),
        sa.Column("labeled_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("latency_ms", sa.Float(), nullable=False),
    )
    op.create_index(
        "ix_prediction_logs_timestamp",
        "prediction_logs",
        ["timestamp"],
        unique=False,
    )
    op.create_index(
        "ix_prediction_logs_model_version",
        "prediction_logs",
        ["model_version"],
        unique=False,
    )
    op.create_index(
        "ix_prediction_logs_label",
        "prediction_logs",
        ["label"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_prediction_logs_label", table_name="prediction_logs")
    op.drop_index("ix_prediction_logs_model_version", table_name="prediction_logs")
    op.drop_index("ix_prediction_logs_timestamp", table_name="prediction_logs")
    op.drop_table("prediction_logs")

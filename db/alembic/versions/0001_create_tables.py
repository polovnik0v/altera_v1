"""create core tables

Revision ID: 0001_create_tables
Revises: 
Create Date: 2026-01-07 16:12:00.000000

"""
from alembic import op
import sqlalchemy as sa


revision = "0001_create_tables"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tg_id", sa.String(), nullable=False, unique=True),
        sa.Column("timezone", sa.String(), nullable=True),
        sa.Column("onboarding_done", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("preferences", sa.JSON(), nullable=True),
    )

    op.create_table(
        "tasks",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("text", sa.String(), nullable=False),
        sa.Column("category", sa.String(), nullable=True),
        sa.Column("estimate_min", sa.Integer(), nullable=True),
        sa.Column("priority", sa.Integer(), nullable=True),
        sa.Column("deadline", sa.Date(), nullable=True),
        sa.Column(
            "status",
            sa.Enum("backlog", "scheduled", "done", "cancelled", name="taskstatus"),
            server_default="backlog",
            nullable=False,
        ),
        sa.Column("source", sa.String(), server_default="manual", nullable=False),
    )

    op.create_table(
        "plans",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("plan_json", sa.JSON(), nullable=False),
        sa.Column("rationale", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.Text(), nullable=True),
    )

    op.create_table(
        "events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("ts", sa.DateTime(), nullable=False),
        sa.Column("type", sa.String(), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=True),
    )

    op.create_table(
        "patterns",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("last_summary", sa.Text(), nullable=True),
        sa.Column("heuristics", sa.JSON(), nullable=True),
    )


def downgrade() -> None:
    op.drop_table("patterns")
    op.drop_table("events")
    op.drop_table("plans")
    op.drop_table("tasks")
    op.drop_table("users")
    op.execute("DROP TYPE IF EXISTS taskstatus")

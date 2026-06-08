"""add profile goals and progress tracking

Revision ID: 0002_profile_goals_tracking
Revises: 0001_create_tables
Create Date: 2026-05-23 00:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


revision = "0002_profile_goals_tracking"
down_revision = "0001_create_tables"
branch_labels = None
depends_on = None


def _tables():
    bind = op.get_bind()
    return set(sa.inspect(bind).get_table_names())


def _indexes(table_name: str):
    bind = op.get_bind()
    if table_name not in _tables():
        return set()
    return {index["name"] for index in sa.inspect(bind).get_indexes(table_name)}


def _create_index_if_missing(name: str, table_name: str, columns: list[str]) -> None:
    if name not in _indexes(table_name):
        op.create_index(name, table_name, columns)


def upgrade() -> None:
    existing_tables = _tables()
    window_kind = sa.Enum("free", "busy", "focus", name="windowkind")
    goal_horizon = sa.Enum("current", "week", "month", "quarter", "year", "long_term", name="goalhorizon")
    goal_status = sa.Enum("active", "done", "paused", "cancelled", name="goalstatus")

    if "user_profiles" not in existing_tables:
        op.create_table(
            "user_profiles",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False, unique=True),
            sa.Column("display_name", sa.String(), nullable=True),
            sa.Column("about", sa.Text(), nullable=True),
            sa.Column("occupation", sa.String(), nullable=True),
            sa.Column("employment_type", sa.String(), nullable=True),
            sa.Column("timezone", sa.String(), nullable=True),
            sa.Column("wake_time", sa.String(), nullable=True),
            sa.Column("sleep_time", sa.String(), nullable=True),
            sa.Column("focus_capacity_min", sa.Integer(), nullable=True),
            sa.Column("constraints", sa.JSON(), nullable=True),
            sa.Column("raw_onboarding", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=True),
            sa.Column("updated_at", sa.DateTime(), nullable=True),
        )

    if "availability_windows" not in existing_tables:
        op.create_table(
            "availability_windows",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("day_of_week", sa.Integer(), nullable=True),
            sa.Column("start_time", sa.Time(), nullable=False),
            sa.Column("end_time", sa.Time(), nullable=False),
            sa.Column("kind", window_kind, server_default="free", nullable=False),
            sa.Column("label", sa.String(), nullable=True),
        )

    if "goals" not in existing_tables:
        op.create_table(
            "goals",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("title", sa.String(), nullable=False),
            sa.Column("description", sa.Text(), nullable=True),
            sa.Column("horizon", goal_horizon, server_default="long_term", nullable=False),
            sa.Column("status", goal_status, server_default="active", nullable=False),
            sa.Column("target_date", sa.Date(), nullable=True),
            sa.Column("priority", sa.Integer(), nullable=True),
            sa.Column("success_metric", sa.String(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=True),
            sa.Column("updated_at", sa.DateTime(), nullable=True),
        )

    if "goal_progress" not in existing_tables:
        op.create_table(
            "goal_progress",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("goal_id", sa.Integer(), sa.ForeignKey("goals.id"), nullable=False),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("ts", sa.DateTime(), nullable=False),
            sa.Column("value", sa.Integer(), nullable=True),
            sa.Column("note", sa.Text(), nullable=True),
            sa.Column("payload", sa.JSON(), nullable=True),
        )

    if "task_goals" not in existing_tables:
        op.create_table(
            "task_goals",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("task_id", sa.Integer(), sa.ForeignKey("tasks.id"), nullable=False),
            sa.Column("goal_id", sa.Integer(), sa.ForeignKey("goals.id"), nullable=False),
            sa.UniqueConstraint("task_id", "goal_id", name="uq_task_goal"),
        )

    _create_index_if_missing("ix_availability_windows_user_id", "availability_windows", ["user_id"])
    _create_index_if_missing("ix_goals_user_id", "goals", ["user_id"])
    _create_index_if_missing("ix_goal_progress_goal_id", "goal_progress", ["goal_id"])
    _create_index_if_missing("ix_goal_progress_user_id", "goal_progress", ["user_id"])
    _create_index_if_missing("ix_task_goals_task_id", "task_goals", ["task_id"])
    _create_index_if_missing("ix_task_goals_goal_id", "task_goals", ["goal_id"])


def downgrade() -> None:
    op.drop_index("ix_task_goals_goal_id", table_name="task_goals")
    op.drop_index("ix_task_goals_task_id", table_name="task_goals")
    op.drop_index("ix_goal_progress_user_id", table_name="goal_progress")
    op.drop_index("ix_goal_progress_goal_id", table_name="goal_progress")
    op.drop_index("ix_goals_user_id", table_name="goals")
    op.drop_index("ix_availability_windows_user_id", table_name="availability_windows")

    op.drop_table("task_goals")
    op.drop_table("goal_progress")
    op.drop_table("goals")
    op.drop_table("availability_windows")
    op.drop_table("user_profiles")

    op.execute("DROP TYPE IF EXISTS goalstatus")
    op.execute("DROP TYPE IF EXISTS goalhorizon")
    op.execute("DROP TYPE IF EXISTS windowkind")

"""add interrupted agent run status

Revision ID: f8693b9692d0
Revises: d98af881e896
Create Date: 2026-12-15 17:39:37.241421

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "f8693b9692d0"
down_revision: str | Sequence[str] | None = "d98af881e896"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Allow interrupted as a terminal AgentRun status."""
    op.drop_constraint(
        op.f("ck_agent_runs_status_valid"),
        "agent_runs",
        type_="check",
    )
    op.create_check_constraint(
        op.f("ck_agent_runs_status_valid"),
        "agent_runs",
        "status in ('running', 'completed', 'failed', 'cancelled', "
        "'max_steps_reached', 'interrupted')",
    )


def downgrade() -> None:
    """Restore the previous AgentRun status constraint."""
    op.execute(
        "UPDATE agent_runs "
        "SET status = 'failed', failure_code = 'interrupted' "
        "WHERE status = 'interrupted'"
    )
    op.drop_constraint(
        op.f("ck_agent_runs_status_valid"),
        "agent_runs",
        type_="check",
    )
    op.create_check_constraint(
        op.f("ck_agent_runs_status_valid"),
        "agent_runs",
        "status in ('running', 'completed', 'failed', 'cancelled', 'max_steps_reached')",
    )

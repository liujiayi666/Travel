"""add message generation status

Revision ID: 7b3d35a9c2e1
Revises: f8693b9692d0
Create Date: 2026-12-16 14:00:00
"""

import sqlalchemy as sa

from alembic import op

revision = "7b3d35a9c2e1"
down_revision = "f8693b9692d0"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "messages",
        sa.Column(
            "status",
            sa.String(length=16),
            server_default="completed",
            nullable=False,
        ),
    )
    op.create_check_constraint(
        "status_valid",
        "messages",
        "status in ('completed', 'cancelled')",
    )
    op.create_check_constraint(
        "role_status_valid",
        "messages",
        "(role = 'user' AND status = 'completed') OR role = 'assistant'",
    )


def downgrade() -> None:
    op.drop_constraint("role_status_valid", "messages", type_="check")
    op.drop_constraint("status_valid", "messages", type_="check")
    op.drop_column("messages", "status")

"""add message artifacts

Revision ID: a2c81e4d7f90
Revises: 7b3d35a9c2e1
Create Date: 2026-12-16 16:30:00
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "a2c81e4d7f90"
down_revision = "7b3d35a9c2e1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "messages",
        sa.Column("artifact", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.create_check_constraint(
        "artifact_object",
        "messages",
        "artifact IS NULL OR jsonb_typeof(artifact) = 'object'",
    )
    op.create_check_constraint(
        "user_artifact_null",
        "messages",
        "role = 'assistant' OR artifact IS NULL",
    )


def downgrade() -> None:
    op.drop_constraint("user_artifact_null", "messages", type_="check")
    op.drop_constraint("artifact_object", "messages", type_="check")
    op.drop_column("messages", "artifact")

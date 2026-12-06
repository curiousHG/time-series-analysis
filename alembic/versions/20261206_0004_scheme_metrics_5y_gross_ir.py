"""Add 5Y tracking error and gross information ratio to mf_scheme_metrics.

Revision ID: j2e7a0b3c4d6
Revises: i1d6f9a2b3c5
Create Date: 2026-12-06 12:00:00.000000
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "j2e7a0b3c4d6"
down_revision = "i1d6f9a2b3c5"
branch_labels = None
depends_on = None

_COLUMNS = ("te_5y", "gross_ir_5y")


def upgrade() -> None:
    for name in _COLUMNS:
        op.add_column("mf_scheme_metrics", sa.Column(name, sa.Float(), nullable=True), if_not_exists=True)


def downgrade() -> None:
    for name in reversed(_COLUMNS):
        op.drop_column("mf_scheme_metrics", name, if_exists=True)

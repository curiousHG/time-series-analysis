"""Add 3Y/5Y benchmark-relative evidence columns to mf_scheme_metrics.

Revision ID: i1d6f9a2b3c5
Revises: h9c5e8f1a2b4
Create Date: 2026-12-06 00:00:00.000000
"""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from alembic import op

revision = "i1d6f9a2b3c5"
down_revision = "h9c5e8f1a2b4"
branch_labels = None
depends_on = None

_FLOAT_COLUMNS = (
    "vol_3y",
    "sharpe_3y",
    "sortino_3y",
    "max_dd_3y",
    "psr_3y",
    "excess_3y",
    "excess_5y",
    "alpha_3y",
    "beta_3y",
    "te_3y",
    "ir_3y",
    "ir_5y",
    "gross_ir_3y",
    "up_capture_3y",
    "down_capture_3y",
    "beat_rate_1y_windows",
    "style_alpha_3y",
    "style_alpha_t_3y",
    "style_r2_3y",
)
_STRING_COLUMNS = ("benchmark_symbol", "benchmark_basis")


def upgrade() -> None:
    for name in _FLOAT_COLUMNS:
        op.add_column("mf_scheme_metrics", sa.Column(name, sa.Float(), nullable=True), if_not_exists=True)
    op.add_column("mf_scheme_metrics", sa.Column("style_weights_3y", JSONB(), nullable=True), if_not_exists=True)
    for name in _STRING_COLUMNS:
        op.add_column("mf_scheme_metrics", sa.Column(name, sa.String(), nullable=True), if_not_exists=True)


def downgrade() -> None:
    for name in (*_STRING_COLUMNS, "style_weights_3y", *reversed(_FLOAT_COLUMNS)):
        op.drop_column("mf_scheme_metrics", name, if_exists=True)

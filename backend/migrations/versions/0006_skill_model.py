"""Learner skill model: the skill map, per-skill beliefs with their evidence, recurring mistakes, and problem difficulty.

Revision ID: 0006
Revises: 0005
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("problems", sa.Column("skills", JSONB(), server_default="[]", nullable=False))
    op.add_column("problems", sa.Column("rating", sa.Float(), nullable=True))
    op.add_column("problems", sa.Column("rating_count", sa.Integer(), server_default="0", nullable=False))
    op.create_table(
        "skills",
        sa.Column("id", sa.String(96), primary_key=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("unit_id", sa.String(64), nullable=True),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("prerequisites", JSONB(), nullable=False, server_default="[]"),
        sa.Column("order_index", sa.Integer(), nullable=False, server_default="0"),
    )
    op.create_table(
        "learner_skill_state",
        sa.Column("user_id", sa.String(32), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("skill_id", sa.String(96), primary_key=True),
        sa.Column("mean", sa.Float(), nullable=False),
        sa.Column("sd", sa.Float(), nullable=False),
        sa.Column("evidence", sa.Float(), nullable=False, server_default="0"),
        sa.Column("observations", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("independent_solves", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("assisted_solves", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_practiced_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "skill_observations",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("user_id", sa.String(32), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("problem_id", sa.String(96), sa.ForeignKey("problems.id", ondelete="CASCADE"), nullable=True),
        sa.Column("run_id", sa.String(32), nullable=True),
        sa.Column("skill_id", sa.String(96), nullable=False),
        sa.Column("outcome", sa.Float(), nullable=False),
        sa.Column("weight", sa.Float(), nullable=False),
        sa.Column("predicted", sa.Float(), nullable=False),
        sa.Column("reason", sa.String(96), nullable=False),
        sa.Column("mean_before", sa.Float(), nullable=False),
        sa.Column("mean_after", sa.Float(), nullable=False),
        sa.Column("sd_after", sa.Float(), nullable=False),
        sa.Column("calibrated_item", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_skill_obs_user_skill", "skill_observations", ["user_id", "skill_id", "created_at"])
    op.create_table(
        "learner_misconceptions",
        sa.Column("user_id", sa.String(32), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("family", sa.String(96), primary_key=True),
        sa.Column("occurrences", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("problem_ids", JSONB(), nullable=False, server_default="[]"),
        sa.Column("last_problem_id", sa.String(96), nullable=True),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("learner_misconceptions")
    op.drop_index("ix_skill_obs_user_skill", table_name="skill_observations")
    op.drop_table("skill_observations")
    op.drop_table("learner_skill_state")
    op.drop_table("skills")
    op.drop_column("problems", "rating_count")
    op.drop_column("problems", "rating")
    op.drop_column("problems", "skills")

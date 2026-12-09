"""Create the unified geo challenge table

Revision ID: c1d0e0a11e01
Revises:
Create Date: 2026-12-10 00:40:00.000000

"""
from alembic import op
import sqlalchemy as sa

revision = "c1d0e0a11e01"
down_revision = None
branch_labels = None
depends_on = None


def upgrade(op=None):
    try:
        op.create_table(
            "geo_challenge",
            sa.Column("id", sa.Integer, sa.ForeignKey("challenges.id", ondelete="CASCADE"), primary_key=True),
            sa.Column("latitude", sa.Numeric(12, 10), server_default="0"),
            sa.Column("longitude", sa.Numeric(13, 10), server_default="0"),
            sa.Column("tolerance_radius", sa.Numeric(10, 2), server_default="10"),
            sa.Column("polygon", sa.Text, nullable=True),
            sa.Column("allow_manual_coords", sa.Boolean, nullable=False, server_default=sa.true()),
            sa.Column("scoring_mode", sa.String(16), nullable=False, server_default="static"),
            sa.Column("dynamic_initial", sa.Integer, nullable=True),
            sa.Column("dynamic_minimum", sa.Integer, nullable=True),
            sa.Column("dynamic_decay", sa.Integer, nullable=True),
            sa.Column("dynamic_function", sa.String(32), nullable=True),
        )
    except Exception as e:
        print(f"Table creation error (might already exist): {str(e)}")


def downgrade(op=None):
    try:
        op.drop_table("geo_challenge")
    except Exception as e:
        print(f"Table drop error: {str(e)}")

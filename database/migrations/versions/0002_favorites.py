"""保存用户收藏及其对应的日报位置。"""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"


def upgrade() -> None:
    op.create_table(
        "favorites",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("telegram_id", sa.BigInteger, nullable=False),
        sa.Column(
            "repository_id",
            sa.Integer,
            sa.ForeignKey("repositories.id"),
            nullable=False,
        ),
        sa.Column(
            "report_date",
            sa.Date,
            sa.ForeignKey("daily_reports.report_date"),
            nullable=False,
        ),
        sa.Column("slot", sa.Integer, nullable=False),
        sa.UniqueConstraint("telegram_id", "repository_id", name="uq_favorite"),
    )
    op.create_index("ix_favorite_list", "favorites", ["telegram_id", "id"])


def downgrade() -> None:
    op.drop_table("favorites")

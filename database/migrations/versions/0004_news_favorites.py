"""按 Telegram 用户收藏 AI 热点原帖。"""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"


def upgrade() -> None:
    op.create_table(
        "news_favorites",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("telegram_id", sa.BigInteger, nullable=False),
        sa.Column("url", sa.Text, nullable=False),
        sa.Column("title", sa.Text, nullable=False),
        sa.Column(
            "report_date", sa.Date, sa.ForeignKey("ai_news.report_date"), nullable=False
        ),
        sa.Column("slot", sa.Integer, nullable=False),
        sa.UniqueConstraint("telegram_id", "url", name="uq_news_favorite"),
    )
    op.create_index("ix_news_favorite_list", "news_favorites", ["telegram_id", "id"])


def downgrade() -> None:
    op.drop_table("news_favorites")

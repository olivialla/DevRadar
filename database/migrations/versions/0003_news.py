"""Store AI digests separately from repository snapshots."""
import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"


def upgrade():
    op.create_table(
        "ai_news",
        sa.Column("report_date", sa.Date, primary_key=True),
        sa.Column("items", sa.JSON, nullable=False),
    )


def downgrade():
    op.drop_table("ai_news")

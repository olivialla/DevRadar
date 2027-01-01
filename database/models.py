from datetime import UTC, date, datetime

from sqlalchemy import (
    JSON,
    BigInteger,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped
from sqlalchemy.orm import mapped_column as col


def utc() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


class Base(DeclarativeBase):
    __abstract__ = True
    id: Mapped[int] = col(primary_key=True)


class User(Base):
    __tablename__ = "users"
    __table_args__ = (Index("ix_active", "subscribed", "id"),)
    telegram_id: Mapped[int] = col(BigInteger, unique=True)
    chat_id: Mapped[int] = col(BigInteger)
    subscribed: Mapped[bool]
    created_at: Mapped[datetime] = col(default=utc)
    updated_at: Mapped[datetime] = col(default=utc, onupdate=utc)


class Repo(Base):
    __tablename__ = "repositories"
    full_name: Mapped[str] = col(String(150), unique=True)
    url: Mapped[str] = col(String(200))
    description: Mapped[str | None] = col(Text)
    language: Mapped[str | None] = col(String(128))
    stars: Mapped[int | None]
    forks: Mapped[int | None]
    updated_at: Mapped[datetime] = col(default=utc, onupdate=utc)


class Cache(Base):
    __tablename__ = "analysis_cache"
    __table_args__ = (UniqueConstraint("repository_id", "model", name="uq_model"),)
    repository_id: Mapped[int] = col(ForeignKey("repositories.id"))
    analysis_json: Mapped[dict] = col(JSON)
    model: Mapped[str] = col(String(200))
    created_at: Mapped[datetime] = col(default=utc)
    expires_at: Mapped[datetime] = col(index=True)


class Report(Base):
    __tablename__ = "daily_reports"
    report_date: Mapped[date] = col(unique=True)
    report_json: Mapped[list] = col(JSON)
    created_at: Mapped[datetime] = col(default=utc)


class Favorite(Base):
    """收藏指向已有日报，允许未订阅的用户收藏。"""

    __tablename__ = "favorites"
    __table_args__ = (
        UniqueConstraint("telegram_id", "repository_id", name="uq_favorite"),
        Index("ix_favorite_list", "telegram_id", "id"),
    )
    telegram_id: Mapped[int] = col(BigInteger)
    repository_id: Mapped[int] = col(ForeignKey("repositories.id"))
    report_date: Mapped[date] = col(ForeignKey("daily_reports.report_date"))
    slot: Mapped[int]


class History(Base):
    __tablename__ = "push_history"
    __table_args__ = (
        UniqueConstraint("user_id", "report_date", "repository_id", name="uq_sent"),
        Index("ix_history_date_repo", "report_date", "repository_id"),
    )
    user_id: Mapped[int] = col(ForeignKey("users.id"))
    repository_id: Mapped[int] = col(ForeignKey("repositories.id"))
    report_date: Mapped[date] = col(ForeignKey("daily_reports.report_date"))
    push_status: Mapped[str] = col(String(16), default="sent")
    pushed_at: Mapped[datetime] = col(default=utc)


class Delivery(Base):
    __tablename__ = "deliveries"
    __table_args__ = (
        UniqueConstraint("user_id", "report_date", "slot", name="uq_slot"),
    )
    user_id: Mapped[int] = col(ForeignKey("users.id"))
    report_date: Mapped[date] = col(ForeignKey("daily_reports.report_date"))
    slot: Mapped[int]
    status: Mapped[str] = col(String(32))
    updated_at: Mapped[datetime] = col(default=utc, onupdate=utc)


class News(Base):
    __tablename__ = "ai_news"
    id = None
    report_date: Mapped[date] = col(primary_key=True)
    items: Mapped[list] = col(JSON)


class NewsFavorite(Base):
    """同一用户对同一原帖只收藏一次，位置指向收藏时的日报。"""

    __tablename__ = "news_favorites"
    __table_args__ = (
        UniqueConstraint("telegram_id", "url", name="uq_news_favorite"),
        Index("ix_news_favorite_list", "telegram_id", "id"),
    )
    telegram_id: Mapped[int] = col(BigInteger)
    url: Mapped[str] = col(Text)
    title: Mapped[str] = col(Text)
    report_date: Mapped[date] = col(ForeignKey("ai_news.report_date"))
    slot: Mapped[int]

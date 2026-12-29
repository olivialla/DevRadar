"""SQLite 连接策略。主程序和 Alembic 共用同一路径及连接设置。"""

import asyncio
import sqlite3
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import URL, event, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from config import env

ROOT = Path(__file__).resolve().parents[1]


def database_path() -> Path:
    return (ROOT / (env("DB_PATH") or "data/devradar.db")).resolve()


def engine() -> AsyncEngine:
    if sqlite3.sqlite_version_info < (3, 35):
        raise RuntimeError("SQLite 版本过低，需要 3.35 或更新版本以支持 RETURNING")
    path = database_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    db = create_async_engine(
        URL.create("sqlite+aiosqlite", database=str(path)),
        pool_size=2,
        max_overflow=0,
        pool_timeout=15,
        hide_parameters=True,
    )

    @event.listens_for(db.sync_engine, "connect")
    def configure(connection, _record):
        # 外键检查和等待时间按连接生效，不能只在建表时设置。
        cursor = connection.cursor()
        try:
            cursor.execute("PRAGMA busy_timeout=5000")
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute("PRAGMA journal_mode=WAL")
            if cursor.fetchone()[0].lower() != "wal":
                raise RuntimeError("当前存储不支持 SQLite WAL")
            cursor.execute("PRAGMA synchronous=FULL")
        finally:
            cursor.close()

    return db


async def connect(db: AsyncEngine) -> None:
    """仅在建立连接时有限重试，避免重放已提交的写操作。"""
    for i in range(3):
        try:
            async with db.connect() as conn:
                await conn.execute(text("SELECT 1"))
            return
        except (OperationalError, OSError):
            if i == 2:
                raise
            await asyncio.sleep(2**i)


def initialize() -> None:
    """启动前在同步入口完成迁移，已经升级过的库会跳过已有版本。"""
    command.upgrade(Config(str(ROOT / "alembic.ini")), "head")

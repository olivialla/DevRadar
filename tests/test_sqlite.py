"""每个用例独占临时 SQLite 文件，不接触用户数据。"""

import asyncio
import sqlite3
from contextlib import closing
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from telegram.error import Forbidden

import config
from database.backup import backup
from database.connection import ROOT, connect, engine, initialize
from database.models import Cache, Delivery, History, User, utc
from database.repository import Store
from demo import DemoAI, DemoGitHub
from scheduler.tasks import Schedule
from services.daily_report import Radar


@pytest.fixture
def database(tmp_path, monkeypatch):
    path = tmp_path / "开发测试" / "sample.db"
    monkeypatch.setenv("DB_PATH", str(path))
    monkeypatch.setenv("BACKUP_KEEP", "3")
    initialize()
    return path


def test_integration(monkeypatch, database):
    monkeypatch.setattr(asyncio, "sleep", AsyncMock())
    monkeypatch.setattr(config, "PUSH", config.FETCH.replace(hour=0, minute=0))
    monkeypatch.setattr(config, "FETCH", config.PUSH)

    async def run():
        db = engine()
        try:
            await connect(db)
            store = Store(db)
            day = config.now().date()
            assert not await store.users(0), "需要新建的空测试库"
            for i in range(1, 4):
                await store.subscribe(i, i, True)
            await store.subscribe(3, 3, False)
            assert len(await store.users(0)) == 2
            radar = Radar(DemoGitHub(None), DemoAI(None), store)
            a, b = await asyncio.gather(radar.generate(day), radar.generate(day))
            assert a == b and len(a) == config.LIMIT
            rid = await store.repo(a[0])
            assert rid == a[0]["id"]
            assert await store.get(rid) == a[0]["analysis"]
            with pytest.raises(IntegrityError):
                await store.save(day, [])
            assert await store.report(day) == a

            async def deliver(**kw):
                if kw["chat_id"] == 1:
                    raise Forbidden("blocked")

            ctx = SimpleNamespace(bot=AsyncMock())
            ctx.bot.send_message.side_effect = deliver
            for _ in range(2):
                await Schedule(radar).tick(ctx)
            assert ctx.bot.send_message.call_count == 2
            assert len(await store.users(0)) == 1
            assert len(await store.recent(day + timedelta(days=1))) == len(a)
            assert not await store.recent(day + timedelta(days=8))
            async with store.session.begin() as s:
                history = await s.scalar(select(func.count()).select_from(History))
                deliveries = await s.scalar(select(func.count()).select_from(Delivery))
                assert history == len(a)
                # 两位订阅用户各占一个投递槽。
                assert deliveries == 2
                assert not (await s.get(User, 1)).subscribed
                await s.execute(
                    update(Cache).values(expires_at=utc() - timedelta(days=1))
                )
            await store.cleanup()
            assert await store.get(rid) is None
            async with store.session() as s:
                assert not await s.scalar(select(Cache.id))
        finally:
            await db.dispose()

    asyncio.run(run())


def test_atomic_claim_and_restart(database):
    async def run():
        day = config.now().date()
        db = engine()
        try:
            store = Store(db)
            await store.subscribe(99000000000, 99000000000, True)
            uid = (await store.users(0))[0].id
            await store.save(day, [{"summary": "测试📡"}])
            results = await asyncio.gather(
                *(store.claim(uid, day, 0) for _ in range(12))
            )
            assert sum(results) == 1
            await store.finish(uid, day, 0, None, "sent")
            await store.finish(uid, day, 0, None, "blocked")
            assert len(await store.users(0)) == 1
            await store.subscribe(99000000000, 99000000000, False)
            assert not await store.claim(uid, day, 1)
        finally:
            await db.dispose()
        db = engine()
        try:
            store = Store(db)
            assert await store.report(day) == [{"summary": "测试📡"}]
            await store.subscribe(99000000000, 99000000000, True)
            assert not await store.claim(uid, day, 0)
        finally:
            await db.dispose()

    asyncio.run(run())


def test_sqlite_connection(database):
    async def run():
        db = engine()
        try:
            async with db.connect() as first, db.connect() as second:
                for c in (first, second):
                    for key, expected in (
                        ("journal_mode", "wal"),
                        ("foreign_keys", 1),
                        ("busy_timeout", 5000),
                    ):
                        assert (
                            await c.exec_driver_sql("PRAGMA " + key)
                        ).scalar() == expected
            store = Store(db)
            with pytest.raises(IntegrityError):
                await store.cache(999, {"bad": "foreign key"})
            rid = await store.repo(
                {
                    "full_name": "test/demo",
                    "url": "https://github.com/test/demo",
                    "description": "📡 ' ",
                }
            )
            for i in range(2):
                await store.cache(rid, {"number": i})
                assert await store.get(rid) == {"number": i}
        finally:
            await db.dispose()

    asyncio.run(run())


def test_backup_and_restore(database, monkeypatch):
    day = config.now().date()
    with closing(sqlite3.connect(database)) as src:
        src.execute(
            "INSERT INTO daily_reports(report_date, report_json, created_at) VALUES (?, ?, CURRENT_TIMESTAMP)",
            (day.isoformat(), "[1]"),
        )
        src.commit()
        for i in range(4):
            path = backup(day + timedelta(days=i))
        assert len(list(path.parent.glob("*.db"))) == 3
        assert not (path.parent / f"{database.name}.{day}.db").exists()
        assert backup(day + timedelta(days=3)) == path
    with closing(sqlite3.connect(path)) as restored:
        assert restored.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        assert restored.execute("SELECT report_json FROM daily_reports").fetchone() == (
            "[1]",
        )
    monkeypatch.setenv("BACKUP_KEEP", "0")
    assert backup(day) is None


def test_migrations(database):
    cfg = Config(str(ROOT / "alembic.ini"))
    command.check(cfg)
    command.downgrade(cfg, "base")
    with closing(sqlite3.connect(database)) as conn:
        assert not conn.execute(
            "SELECT name FROM sqlite_master WHERE name='users'"
        ).fetchone()
    initialize()
    initialize()
    command.check(cfg)


def test_schema_sql(tmp_path, monkeypatch):
    path = tmp_path / "manual.db"
    monkeypatch.setenv("DB_PATH", str(path))
    with closing(sqlite3.connect(path)) as conn:
        conn.executescript((ROOT / "schema.sql").read_text(encoding="utf8"))
        assert not conn.execute("PRAGMA foreign_key_check").fetchall()
    initialize()
    command.check(Config(str(ROOT / "alembic.ini")))


def test_silent_repair(database, monkeypatch, tmp_path):
    day = config.now().date()
    monkeypatch.setattr("scheduler.tasks.ROOT", tmp_path)
    (tmp_path / f"no-push-{day}.flag").touch()
    monkeypatch.setattr(config, "PUSH", config.FETCH.replace(hour=0, minute=0))
    monkeypatch.setattr(config, "FETCH", config.PUSH)

    async def run():
        db = engine()
        try:
            store = Store(db)
            await store.subscribe(10, 10, True)
            rows = await Radar(DemoGitHub(None), DemoAI(None)).generate(day)
            for r in rows:
                r["id"] = await store.repo(r)
                r["analysis"] = None
                r["score"] = 3
            await store.save(day, rows)
            ai = DemoAI(None)
            ai.analyze = AsyncMock(return_value=None)
            radar = Radar(DemoGitHub(None), ai, store)
            await asyncio.gather(radar.generate(day), radar.generate(day))
            assert ai.analyze.await_count == len(rows)
            old = await store.report(day)
            assert old[0]["_repair"]["attempts"] == 1
            old[0]["_repair"]["after"] = 0
            await store.replace_report(day, old)
            ai.analyze.return_value = await DemoAI(None).analyze({})
            ctx = SimpleNamespace(bot=AsyncMock())
            await Schedule(radar).tick(ctx)
            await Schedule(radar).tick(ctx)
            fixed = await store.report(day)
            assert [r["id"] for r in rows] == [r["id"] for r in fixed]
            assert all(r["analysis"] and r["score"] > 3 for r in fixed)
            assert "_repair" not in fixed[0]
            assert ai.analyze.await_count == 2 * len(rows)
            ctx.bot.send_message.assert_not_awaited()
            assert len(await store.users(0)) == 1
            assert not await store.recent(day + timedelta(days=1))
        finally:
            await db.dispose()

    asyncio.run(run())


def test_favorites_and_history(database):
    async def run():
        db = engine()
        try:
            store = Store(db)
            day = config.now().date()
            radar = Radar(DemoGitHub(None), DemoAI(None), store)
            rows = await radar.generate(day)
            row = rows[-1]
            for _ in range(2):
                await store.set_favorite(1, row["id"], day, len(rows), True)
            assert await store.directory(1, True, 0, 8) == [
                (day, len(rows), row["full_name"])
            ]
            assert not await store.directory(2, True, 0, 8)
            assert await store.directory(2, False, 0, 8) == [(day, 1, None)]
            await store.set_favorite(2, row["id"], day, len(rows), False)
            assert await store.favorite(1, row["id"])
            await store.set_favorite(1, row["id"], day, len(rows), False)
            assert not await store.favorite(1, row["id"])
        finally:
            await db.dispose()

    asyncio.run(run())

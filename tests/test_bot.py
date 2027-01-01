import asyncio
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock, MagicMock

from telegram.ext import Application

from bot.handlers import install
from config import now
from demo import DemoAI, DemoGitHub
from scheduler.tasks import Schedule
from services.daily_report import Radar


def test_commands(monkeypatch):
    async def run():
        monkeypatch.setattr(asyncio, "sleep", AsyncMock())
        db = AsyncMock()
        radar = Radar(DemoGitHub(None), DemoAI(None))
        rows = await radar.generate(now().date())
        db.report.return_value = rows
        db.news.return_value = [
            {
                "kind": "news",
                "title": "AI test",
                "source": "Reddit",
                "date": "2026-12-30",
                "url": "https://www.reddit.com/",
                "summary": "",
            }
        ]
        radar = Obj(store=db, project=AsyncMock(return_value=rows[0]))
        app = MagicMock()
        install(app, radar)
        handle = app.add_handler.call_args_list[0].args[0].callback
        msg = AsyncMock()
        u = Obj(
            effective_user=Obj(id=1),
            effective_chat=Obj(type="private", id=2),
            effective_message=msg,
            callback_query=None,
        )
        ctx = Obj(bot=AsyncMock(), args=["example/demo1"])
        for text in [
            "/start",
            "/help",
            "/stop",
            "📰 今日精选",
            "🤖 AI 热点",
            "/analyze example/demo1",
            "https://github.com/example/demo1",
        ]:
            msg.text = text
            await handle(u, ctx)
        assert db.subscribe.await_count == 2
        db.subscribe.assert_awaited_with(1, 2, False)
        radar.project.assert_awaited_once_with({"full_name": "example/demo1"})
        db.news.assert_awaited_once()
        assert "AI test" in ctx.bot.send_photo.await_args.kwargs["caption"]
        assert ctx.bot.send_photo.await_args.kwargs["photo"].is_file()
        first = ctx.bot.send_photo.await_args_list[0].kwargs
        assert first["photo"].is_file() and first["photo"].name == "github-cover.jpg"
        assert rows[0]["full_name"] in first["caption"]
        assert "<blockquote>" in first["caption"] and "#Python" in first["caption"]
        assert rows[0]["url"] in first["caption"]
        assert (
            first["reply_markup"].inline_keyboard[2][0].callback_data
            == f"page:{now().date()}:{len(rows)}"
        )
        u.callback_query = AsyncMock()
        u.callback_query.message.photo = [True]
        u.callback_query.data = f"page:{now().date()}:{len(rows)}"
        await handle(u, ctx)
        assert (
            rows[-1]["full_name"]
            in u.callback_query.edit_message_caption.await_args.kwargs["caption"]
        )
        u.callback_query.data = f"detail:{now().date()}:{len(rows)}"
        await handle(u, ctx)
        assert db.report.await_count == 3
        assert ctx.bot.send_message.await_count == 2
        assert rows[-1]["full_name"] in ctx.bot.send_message.await_args.kwargs["text"]

    asyncio.run(run())


def test_application_build():
    # 只构建 Application，不初始化网络会话。
    app = Application.builder().token("123:offline").build()
    radar = Radar(DemoGitHub(None), DemoAI(None))
    install(app, radar)
    assert app.job_queue.run_repeating(Schedule(radar).tick, interval=60)


def test_project_card_bookmark_and_legacy_navigation():
    async def run():
        day = now().date()
        rows = await Radar(DemoGitHub(None), DemoAI(None)).generate(day)
        rows[0].update(id=1, analysis=None, description="<example> & " * 400)
        for photo in ([], [True]):
            app = MagicMock()
            db = AsyncMock()
            db.report.return_value = rows
            db.favorite.return_value = True
            install(app, Obj(store=db))
            handler = app.add_handler.call_args_list[-1].args[0]
            query = AsyncMock()
            query.data = f"save:{day}:1"
            query.message.photo = photo
            update = Obj(
                effective_user=Obj(id=1),
                effective_chat=Obj(type="private", id=1),
                effective_message=Obj(text=None),
                callback_query=query,
            )
            await handler.callback(update, None)
            db.set_favorite.assert_awaited_once_with(1, 1, day, 1, True)
            if photo:
                args = query.edit_message_caption.await_args
                text = args.kwargs["caption"]
            else:
                args = query.edit_message_text.await_args
                text = args.args[0]
            assert "&lt;example&gt;" in text and len(text) < 1024
            assert (
                args.kwargs["reply_markup"].inline_keyboard[1][0].callback_data
                == f"remove:{day}:1"
            )

    asyncio.run(run())

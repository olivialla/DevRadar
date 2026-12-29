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
            "/daily",
            "/analyze example/demo1",
            "https://github.com/example/demo1",
        ]:
            msg.text = text
            await handle(u, ctx)
        assert db.subscribe.await_count == 2
        db.subscribe.assert_awaited_with(1, 2, False)
        radar.project.assert_awaited_once_with({"full_name": "example/demo1"})
        u.callback_query = AsyncMock()
        u.callback_query.data = f"detail:{now().date()}:1"
        await handle(u, ctx)
        assert db.report.await_count == 2
        assert ctx.bot.send_message.await_count == 8

    asyncio.run(run())


def test_application_build():
    # 只构建 Application，不初始化网络会话。
    app = Application.builder().token("123:offline").build()
    radar = Radar(DemoGitHub(None), DemoAI(None))
    install(app, radar)
    assert app.job_queue.run_repeating(Schedule(radar).tick, interval=60)

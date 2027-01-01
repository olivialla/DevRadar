import argparse
import asyncio
import logging
import sys

import httpx
from telegram.ext import Application

from ai.analyzer import Analyzer
from bot.handlers import install
from config import LIMIT, env, now
from database.backup import backup
from database.connection import connect, database_path, engine, initialize
from database.repository import Store
from scheduler.crawler import install_crawler
from scheduler.tasks import Schedule
from scrapers.github import GitHub
from services.daily_report import Radar
from services.news import NewsRadar, news_text
from services.formatter import card, overview
from utils.logger import setup


def client() -> httpx.AsyncClient:
    return httpx.AsyncClient(
        timeout=15, limits=httpx.Limits(max_connections=6, max_keepalive_connections=3)
    )


async def preview(mock: bool) -> None:
    day = now().date()
    async with client() as http:
        if mock:
            from demo import DemoAI, DemoGitHub

            print("【离线模拟数据】")
            radar = Radar(DemoGitHub(http), DemoAI(http))
        else:
            radar = Radar(GitHub(http), Analyzer(http))
        if not mock:
            news = await NewsRadar(radar.github, radar.ai).generate(day)
            if news:
                print(news_text(day, news))
        rows = await radar.generate(day)
        if not rows:
            raise SystemExit("暂无可用 GitHub 项目")
        print(overview(day, rows))
        for i, row in enumerate(rows, 1):
            print(card(row, i))


def run() -> None:
    token = env("TELEGRAM_BOT_TOKEN")
    if not token:
        raise SystemExit("请填写 TELEGRAM_BOT_TOKEN 或使用 --mock")
    db = engine()
    http = client()
    radar = Radar(GitHub(http), Analyzer(http), Store(db))

    async def startup(app):
        await asyncio.to_thread(initialize)
        await connect(db)
        logging.getLogger(__name__).info("GitHub 日报与 AI 热点已就绪，项目上限 %d", LIMIT)

    async def shutdown(app):
        await http.aclose()
        await db.dispose()

    app = (
        Application.builder()
        .token(token)
        .concurrent_updates(6)
        .post_init(startup)
        .post_shutdown(shutdown)
        .build()
    )
    install(app, radar)
    from services.heartbeat import install_monitor

    install_monitor(app, radar)
    install_crawler(app, http)
    news = NewsRadar(radar.github, radar.ai, radar.store)
    app.job_queue.run_repeating(
        Schedule(news, news=True).tick,
        interval=60,
        first=2,
        job_kwargs={"max_instances": 1, "coalesce": True},
    )
    app.job_queue.run_repeating(
        Schedule(radar).tick,
        interval=60,
        first=1,
        job_kwargs={"max_instances": 1, "coalesce": True},
    )
    app.run_polling(allowed_updates=["message", "callback_query"])


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf8")
    parser = argparse.ArgumentParser()
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--init-db", action="store_true")
    modes.add_argument("--backup", action="store_true")
    modes.add_argument("--preview", action="store_true")
    modes.add_argument("--mock", action="store_true")
    args = parser.parse_args()
    setup()
    if args.init_db:
        initialize()
        print("数据库已就绪", database_path())
    elif args.backup:
        print("已备份到", backup(now().date(), force=True))
    elif args.preview or args.mock:
        asyncio.run(preview(args.mock))
    else:
        run()

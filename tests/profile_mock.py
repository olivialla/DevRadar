"""python -m tests.profile_mock，需要另装 psutil。"""

import asyncio
import gc

import psutil
from telegram.ext import Application

from bot.handlers import install
from config import now
from demo import DemoAI, DemoGitHub
from main import client
from services.daily_report import Radar
from services.formatter import card, details


async def measure() -> None:
    proc = psutil.Process()
    peak = 0
    async with client() as http:
        radar = Radar(DemoGitHub(http), DemoAI(http))
        app = Application.builder().token("123:offline").build()
        install(app, radar)
        for _ in range(50):
            rows = await radar.generate(now().date())
            for i, row in enumerate(rows, 1):
                card(row, i)
                details(row)
            peak = max(peak, proc.memory_info().rss)
        gc.collect()
        info = proc.memory_info()
        print(
            f"RSS {info.rss / 2**20:.1f} MiB, peak {getattr(info, 'peak_wset', peak) / 2**20:.1f} MiB"
        )


if __name__ == "__main__":
    asyncio.run(measure())

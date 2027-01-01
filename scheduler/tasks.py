import asyncio
import logging
from datetime import timedelta

import config
from bot.sender import digest
from database.backup import backup
from database.connection import ROOT

logger = logging.getLogger(__name__)


class Schedule:
    def __init__(self, radar, *, news=False):
        self.news = news
        self.radar = radar
        self.lock = asyncio.Lock()
        self.done = self.cleaned = self.retry = self.prepared = None
        self.recheck = None

    async def tick(self, context) -> None:
        """分钟级检查可在启动时补发，重启后由持久投递槽去重。"""
        if self.lock.locked():
            return
        async with self.lock:
            now = config.now()
            day = now.date()
            db = self.radar.store
            if not self.news and self.cleaned != day:
                await db.cleanup()
                self.cleaned = day
                try:
                    await asyncio.to_thread(backup, day)
                except Exception as exc:  # noqa: BLE001 - 隔离独立任务失败
                    logger.warning("本地备份失败 %s", type(exc).__name__)
            if self.done == day:
                # 修复只更新缓存，绝不重新进入投递循环。
                if self.recheck and now >= self.recheck:
                    rows = await self.radar.generate(day)
                    self.plan_recheck(rows, now)
                return
            if now.time() < config.FETCH or (self.retry and now < self.retry):
                return
            if self.prepared == day and now.time() < config.PUSH:
                return
            rows = await self.radar.generate(day)
            if not rows:
                self.retry = now + timedelta(minutes=30)
                logger.warning("暂无可推送动态，30分钟后重试")
                return
            self.prepared = day
            if (ROOT / f"no-push-{day}.flag").is_file():
                self.done = day
                self.plan_recheck(rows, now)
                logger.info(
                    "静默模式 %s 读回日报 AI %d/%d，跳过自动推送",
                    day,
                    sum(bool(r.get("analysis")) for r in rows),
                    len(rows),
                )
                return
            if config.now().time() < config.PUSH or config.now().date() != day:
                return
            after = 0
            failed = False
            while batch := await db.users(after):
                for user in batch:
                    if config.now().date() != day:
                        return
                    try:
                        await digest(context.bot, user.chat_id, day, rows, db, user.id)
                    except Exception as exc:  # noqa: BLE001 - 隔离独立任务失败
                        failed = True
                        logger.error("用户投递异常 %s", type(exc).__name__)
                    after = user.id
            if not failed:
                self.done = day
                self.plan_recheck(rows, now)

    def plan_recheck(self, rows: list, now) -> None:
        """失败后按快照中的冷却时间重试，重启不重置重试次数。"""
        self.recheck = None
        if rows and (meta := rows[0].get("_repair")) and meta.get("attempts", 0) < 2:
            self.recheck = now + timedelta(
                seconds=max(60, meta["after"] - now.timestamp())
            )

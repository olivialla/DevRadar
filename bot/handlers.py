import asyncio
import logging
import time
from datetime import date

from telegram.ext import CallbackQueryHandler, CommandHandler, MessageHandler, filters

from bot.sender import digest, send
from config import now
from services.formatter import details
from utils.helpers import repo_name

HELP = "📡 DevRadar\n/start 开启订阅\n/stop 取消订阅\n/daily 阅读今日日报\n/analyze owner/repo 分析公开仓库，也可直接发 GitHub 链接。"


def install(app, radar) -> None:
    db = radar.store
    limits = {}

    def allowed(uid: int, action: str, seconds: int) -> bool:
        t = time.monotonic()
        key = (uid, action)
        if limits.get(key, 0) > t:
            return False
        if len(limits) > 5000:
            for k in list(limits):
                if limits[k] <= t:
                    del limits[k]
            if len(limits) > 5000:
                return False
        limits[key] = t + seconds
        return True

    async def handle(update, ctx):
        uid = update.effective_user.id
        chat = update.effective_chat.id
        msg = update.effective_message
        q = update.callback_query
        if q:
            await q.answer()
        if update.effective_chat.type != "private":
            return
        cmd = (
            (msg.text or " ").strip().partition(" ")[0].partition("@")[0]
            if not q
            else "detail"
        )
        if cmd in ("/start", "/stop"):
            on = cmd == "/start"
            await db.subscribe(uid, chat, on)
            await msg.reply_text("已订阅每日精选\n" + HELP if on else "已取消订阅")
            return
        if cmd == "/help":
            await msg.reply_text(HELP)
            return
        action = cmd if cmd in ("/daily", "detail") else "analysis"
        if not allowed(
            uid, action, {"detail": 3, "/daily": 30, "analysis": 60}[action]
        ):
            await msg.reply_text("操作频繁，请稍后重试。")
            return
        if cmd == "/daily":
            day = now().date()
            rows = await db.report(day)
            if rows:
                await digest(ctx.bot, chat, day, rows)
            else:
                await msg.reply_text("今日日报还未生成。")
            return
        if q:
            _, day, slot = q.data.split(":")
            rows = await db.report(date.fromisoformat(day))
            record = (
                rows[int(slot) - 1] if rows and 1 <= int(slot) <= len(rows) else None
            )
        else:
            try:
                name = repo_name(" ".join(ctx.args) if cmd == "/analyze" else msg.text)
            except ValueError:
                await msg.reply_text(
                    "请发送 owner/repo 或 https://github.com/owner/repo"
                )
                return
            record = await radar.project({"full_name": name})
        if not record:
            await msg.reply_text("暂无可用资料，请检查仓库或稍后重试。")
            return
        for i, part in enumerate(details(record)):
            if i:
                await asyncio.sleep(1.1)
            if await send(ctx.bot, chat, part) != "sent":
                break

    async def error(update, ctx):
        logging.error("Bot 处理异常 %s", type(ctx.error).__name__)
        if update and update.effective_message:
            await update.effective_message.reply_text("服务暂时不可用。")

    app.add_handler(
        CommandHandler(["start", "stop", "help", "daily", "analyze"], handle)
    )
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle))
    app.add_handler(
        CallbackQueryHandler(handle, pattern=r"^detail:\d{4}-\d{2}-\d{2}:\d{1,2}$")
    )
    app.add_error_handler(error)

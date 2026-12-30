import asyncio
import logging
import time
from datetime import date

from telegram.error import BadRequest
from telegram.ext import CallbackQueryHandler, CommandHandler, MessageHandler, filters

from bot.keyboards import ACTIONS, MENU, directory_page, project_page
from bot.sender import digest, send
from config import now
from services.formatter import details
from utils.helpers import repo_name

HELP = "📡 DevRadar\n/start 开启订阅\n/stop 取消订阅\n/daily 阅读今日日报\n/history 历史日报\n/favorites 我的收藏\n/help 使用帮助\n/analyze owner/repo 分析公开仓库，也可直接发 GitHub 链接。"


def install(app, radar) -> None:
    db = radar.store
    limits = {}

    def allowed(uid: int, action: str, seconds: float) -> bool:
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

    async def edit(q, text, markup):
        try:
            await q.edit_message_text(
                text,
                parse_mode="HTML",
                reply_markup=markup,
                disable_web_page_preview=True,
            )
        except BadRequest as exc:
            if "message is not modified" not in str(exc).lower():
                raise

    async def callback(q, uid):
        kind, *args = q.data.split(":")
        if kind == "index":
            await q.answer("点击左右按钮切换项目")
            return None
        if not allowed(
            uid,
            "detail" if kind == "detail" else "navigation",
            3 if kind == "detail" else 0.35,
        ):
            await q.answer("请稍后再试")
            return None
        if kind in ("history", "favorites"):
            await q.answer()
            await edit(q, *await directory_page(db, uid, kind, int(args[0])))
            return None
        try:
            day, slot = (
                (now().date(), 1)
                if kind == "today"
                else (date.fromisoformat(args[0]), int(args[1]))
            )
        except ValueError:
            await q.answer("日期无效")
            return None
        rows = await db.report(day)
        if not rows or not 1 <= slot <= len(rows):
            await q.answer("该日报暂不可用")
            return None
        row = rows[slot - 1]
        if kind == "detail":
            await q.answer()
            return row
        if kind in ("save", "remove"):
            await db.set_favorite(uid, row["id"], day, slot, kind == "save")
            await q.answer("已收藏" if kind == "save" else "已取消收藏")
        else:
            await q.answer()
        saved = await db.favorite(uid, row["id"])
        await edit(q, *project_page(day, rows, slot, saved))
        return None

    async def handle(update, ctx):
        uid = update.effective_user.id
        chat = update.effective_chat.id
        msg = update.effective_message
        q = update.callback_query
        if update.effective_chat.type != "private":
            if q:
                await q.answer()
            return
        text = (msg.text or "").strip()
        cmd = ACTIONS.get(text, text.partition(" ")[0].partition("@")[0])
        if q:
            record = await callback(q, uid)
            if not record:
                return
        elif cmd in ("/start", "/stop"):
            on = cmd == "/start"
            await db.subscribe(uid, chat, on)
            await msg.reply_text(
                "已订阅每日精选\n" + HELP if on else "已取消订阅", reply_markup=MENU
            )
            return
        elif cmd == "/help":
            await msg.reply_text(HELP, reply_markup=MENU)
            return
        elif cmd in ("/history", "/favorites", "/daily"):
            if not allowed(uid, cmd, 30 if cmd == "/daily" else 2):
                await msg.reply_text("操作频繁，请稍后重试。")
                return
            if cmd == "/daily":
                day = now().date()
                rows = await db.report(day)
                if rows:
                    await digest(ctx.bot, chat, day, rows, db)
                else:
                    await msg.reply_text("今日日报还未生成。")
            else:
                title, markup = await directory_page(db, uid, cmd[1:], 0)
                await msg.reply_text(title, reply_markup=markup)
            return
        else:
            try:
                name = repo_name(
                    " ".join(ctx.args or [])
                    if cmd == "/analyze" and text not in ACTIONS
                    else text
                )
            except ValueError:
                await msg.reply_text(
                    "请发送 owner/repo 或 https://github.com/owner/repo"
                )
                return
            if not allowed(uid, "analysis", 60):
                await msg.reply_text("操作频繁，请稍后重试。")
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
        CommandHandler(
            ["start", "stop", "help", "daily", "analyze", "favorites", "history"],
            handle,
        )
    )
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle))
    app.add_handler(
        CallbackQueryHandler(
            handle,
            pattern=r"^(?:(?:history|favorites):[0-9]{1,7}|today|index|(?:detail|page|save|remove):\d{4}-\d{2}-\d{2}:\d{1,2})$",
        )
    )
    app.add_error_handler(error)

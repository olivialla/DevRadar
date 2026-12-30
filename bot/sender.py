import asyncio
import logging

from telegram.error import (
    BadRequest,
    Forbidden,
    NetworkError,
    RetryAfter,
    TelegramError,
)

from bot.keyboards import project_page


async def send(bot, chat: int, text: str, markup=None) -> str:
    for i in range(3):
        try:
            await bot.send_message(
                chat_id=chat,
                text=text,
                parse_mode="HTML",
                disable_web_page_preview=True,
                reply_markup=markup,
            )
            return "sent"
        except Forbidden:
            return "blocked"
        except BadRequest:
            return "invalid"
        except RetryAfter as exc:
            delay = exc.retry_after
            delay = delay.total_seconds() if hasattr(delay, "total_seconds") else delay
            if delay > 60:
                return "limited"
        except NetworkError:
            delay = 2**i
        except TelegramError:
            return "failed"
        if i < 2:
            await asyncio.sleep(delay + 0.2)
    return "failed"


async def digest(bot, chat: int, day, rows: list, store=None, uid=None) -> None:
    """整份日报共用槽 0，兼容旧版已投递的总览。"""
    if not rows:
        return
    saved = await store.favorite(chat, rows[0]["id"]) if store else False
    text, markup = project_page(day, rows, 1, saved)
    if uid is not None and not await store.claim(uid, day, 0):
        return
    state = await send(bot, chat, text, markup)
    if uid is not None:
        await store.finish(uid, day, 0, [row["id"] for row in rows], state)
    if state != "sent":
        logging.warning("投递失败 %s", state)

import asyncio
import logging

from telegram.error import (
    BadRequest,
    Forbidden,
    NetworkError,
    RetryAfter,
    TelegramError,
)

from bot.keyboards import keyboard
from services.formatter import card, overview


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
    """手动阅读不改自动投递历史。槽 0 是总览，其他槽对应快照排名。"""
    for i, row in enumerate([None, *rows]):
        if store and not await store.claim(uid, day, i):
            continue
        text = card(row, i) if row else overview(day, rows)
        state = await send(bot, chat, text, keyboard(row, day, i) if row else None)
        if store:
            await store.finish(uid, day, i, row["id"] if row else None, state)
        if state != "sent":
            logging.warning("投递失败 %s", state)
            break
        if i < len(rows):
            await asyncio.sleep(1.1)

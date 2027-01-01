import asyncio
import logging
from pathlib import Path

from telegram.error import (
    BadRequest,
    Forbidden,
    NetworkError,
    RetryAfter,
    TelegramError,
)

from bot.keyboards import news_page, project_page

logger = logging.getLogger(__name__)
NEWS_COVER = Path(__file__).with_name("ai-cover.jpg")
PROJECT_COVER = Path(__file__).with_name("github-cover.jpg")


async def send(
    bot, chat: int, text: str, markup=None, *, cover: Path | None = None
) -> str:
    for i in range(3):
        try:
            if cover and cover.is_file():
                try:
                    await bot.send_photo(
                        chat_id=chat,
                        photo=cover,
                        caption=text,
                        parse_mode="HTML",
                        reply_markup=markup,
                    )
                    return "sent"
                except BadRequest:
                    logger.warning("封面发送失败，改用文字卡片")
                    cover = None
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
    """项目日报使用槽 0，AI 热点使用独立槽 -1。"""
    if not rows:
        return
    news = rows[0].get("kind") == "news"
    slot = -1 if news else 0
    if news:
        saved = await store.news_favorite(chat, rows[0]["url"]) if store else False
        text, markup = news_page(day, rows, 1, saved)
    else:
        saved = await store.favorite(chat, rows[0]["id"]) if store else False
        text, markup = project_page(day, rows, 1, saved)
    if uid is not None and not await store.claim(uid, day, slot):
        return
    state = await send(
        bot, chat, text, markup, cover=NEWS_COVER if news else PROJECT_COVER
    )
    if uid is not None:
        await store.finish(
            uid, day, slot, [row["id"] for row in rows if "id" in row], state
        )
    if state != "sent":
        logger.warning("投递失败 %s", state)

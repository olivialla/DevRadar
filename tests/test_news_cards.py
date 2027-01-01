import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import config
from bot.handlers import install
from bot.keyboards import news_page
from services.news import select_news


def post(name):
    return {
        "kind": "news",
        "source": "Hacker News",
        "author": "A & B",
        "topic": "技术研究",
        "title": name,
        "date": config.now().isoformat(),
        "summary": "speed < 20 ms",
        "url": "https://news.ycombinator.com/item?id=" + str(len(name)),
        "engagement": 45,
    }


def test_filters_and_duplicates():
    first = post("AI benchmarks")
    duplicate = dict(first, title="Another AI headline")
    low = dict(post("Basic AI"), engagement=1)
    assert [
        r["title"]
        for r in select_news(
            [first, duplicate, low, post("AI giveaway")], [], config.now()
        )
    ] == [first["title"]]
    assert not select_news([duplicate], [first], config.now())


def test_ten_news():
    rows = [
        dict(post(f"AI benchmark {i}"), url=f"https://example.com/{i}")
        for i in range(12)
    ]
    duplicate = dict(
        rows[0], title="Show HN: AI Benchmark 0!", url="https://example.com/other"
    )
    selected = select_news([rows[0], duplicate, *rows[1:]], [], config.now())
    assert [r["url"] for r in selected] == [r["url"] for r in rows[:10]]
    day = config.now().date()
    _, first = news_page(day, selected, 1)
    _, last = news_page(day, selected, 10)
    assert first.inline_keyboard[-1][0].callback_data == f"news:{day}:10"
    assert last.inline_keyboard[-1][-1].callback_data == f"news:{day}:1"


def test_news_navigation_uses_saved_date():
    async def run():
        app = MagicMock()
        db = AsyncMock()
        install(app, SimpleNamespace(store=db))
        handler = app.add_handler.call_args_list[-1].args[0]
        day = config.now().date().replace(day=1)
        rows = [post("First"), post("Second")]
        db.news.return_value = rows
        _, buttons = news_page(day, rows, 1)
        query = AsyncMock()
        query.data = buttons.inline_keyboard[-1][-1].callback_data
        assert handler.pattern.fullmatch(query.data)
        query.message.photo = [True]
        update = SimpleNamespace(
            callback_query=query,
            effective_user=SimpleNamespace(id=5),
            effective_chat=SimpleNamespace(type="private", id=5),
            effective_message=SimpleNamespace(text=None),
        )
        await handler.callback(update, None)
        db.report.assert_not_called()
        db.news.assert_awaited_once_with(day)
        edit = query.edit_message_caption.await_args.kwargs
        assert "Second" in edit["caption"] and "A &amp; B" in edit["caption"]
        assert "<blockquote>speed &lt; 20 ms</blockquote>" in edit["caption"]
        assert (
            edit["reply_markup"].inline_keyboard[-1][-1].callback_data
            == f"news:{day}:1"
        )

    asyncio.run(run())


def test_news_favorite_buttons(monkeypatch):
    async def run():
        app = MagicMock()
        db = AsyncMock()
        day = config.now().date()
        rows = [post("First"), post("Second")]
        db.news.return_value = rows
        db.news_favorite.side_effect = [True, False]
        db.news_favorites.return_value = [(day, 2, "Second")]
        install(app, SimpleNamespace(store=db))
        handler = app.add_handler.call_args_list[-1].args[0]
        query = AsyncMock()
        query.message.photo = [True]
        update = SimpleNamespace(
            callback_query=query,
            effective_user=SimpleNamespace(id=5),
            effective_chat=SimpleNamespace(type="private", id=5),
            effective_message=SimpleNamespace(text=None),
        )

        async def click(button):
            query.data = button.callback_data
            assert handler.pattern.fullmatch(query.data)
            await handler.callback(update, None)
            return query.edit_message_caption.await_args.kwargs[
                "reply_markup"
            ].inline_keyboard

        _, buttons = news_page(day, rows, 2)
        saved = await click(buttons.inline_keyboard[1][0])
        db.set_news_favorite.assert_awaited_once_with(5, rows[1], day, 2, True)
        assert saved[1][0].text == "取消收藏"
        directory = await click(saved[1][1])
        assert directory[0][0].callback_data == f"news:{day}:2"
        assert directory[0][0].text == "Second"
        removed = await click(saved[1][0])
        db.set_news_favorite.assert_awaited_with(5, rows[1], day, 2, False)
        assert removed[1][0].text == "⭐ 收藏"
        db.set_favorite.assert_not_called()

    from bot import handlers

    counter = iter(range(10))
    monkeypatch.setattr(handlers, "time", SimpleNamespace(monotonic=counter.__next__))
    asyncio.run(run())

import asyncio
import logging
from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest
from telegram.error import Forbidden, NetworkError

from ai.analyzer import Analyzer, validate
from bot.sender import send
from config import now
from database.connection import connect
from demo import DemoAI, DemoGitHub
from scrapers.github import GitHub
from scrapers.trending import merge, parse
from services.daily_report import Radar
from services.formatter import card, details
from services.ranking import heat, score
from utils.helpers import clean, repo_name
from utils.logger import Safe


def test_parse():
    html = '<article class="Box-row"><h2><a href="/A/B"></a></h2><span class="float-sm-right d-inline-block">1,234 stars today</span></article>'
    rows = merge(parse(html, "daily") + parse(html.replace("A/B", "a/b"), "weekly"))
    assert len(rows) == 1 and rows[0]["stars_week"] == rows[0]["stars_today"] == 1234
    assert rows[0]["forks"] is None


@pytest.mark.parametrize(
    "bad",
    [
        "http://github.com/a/b",
        "https://github.com.evil/a/b",
        "a/..",
        "a/%20",
        "a/b/x",
        "a/b?url=x",
        "https://user@github.com/a/b",
        "a/b#x",
    ],
)
def test_url(bad):
    assert repo_name("https://github.com/X/Y/") == repo_name("x/y")
    with pytest.raises(ValueError):
        repo_name(bad)


def test_clean():
    assert clean("<script>bad()</script>![badge](abc)\nHello\nHello") == "Hello"
    assert len(clean("文" * 9000)) == 5000


def test_validation():
    a = asyncio.run(DemoAI(None).analyze({}))
    assert validate(a) == a
    for key, value in [
        ("innovation_score", 11),
        ("difficulty", True),
        ("summary", ""),
        ("tech_stack", 1),
        ("learning_score", float("nan")),
    ]:
        with pytest.raises(ValueError):
            validate({**a, key: value})


def test_score():
    assert heat({"total_stars": 10, "stars_today": 20}) > heat(
        {"total_stars": 50000, "stars_today": 20}
    )
    assert (
        score(
            {
                "analysis": {
                    "innovation_score": 10,
                    "learning_score": 10,
                    "practical_score": 10,
                }
            }
        )
        == 7
    )
    assert score({}) is None


def test_format():
    r = {
        "full_name": "a/b",
        "url": "https://github.com/a/b",
        "description": "<&" * 3000,
    }
    assert "&lt;" in card(r, 1)
    assert all(len(x) < 4096 and "<" not in x for x in details(r))


def test_failures(monkeypatch):
    monkeypatch.setattr(asyncio, "sleep", AsyncMock())
    monkeypatch.setenv("AI_API_KEY", "local-demo")
    monkeypatch.setenv("AI_BASE_URL", "https://example.invalid/v1")
    monkeypatch.setattr("ai.analyzer.MODEL", "demo")

    async def run():
        calls = []

        def route(req):
            calls.append(req.url.host)
            if req.url.host == "api.github.com":
                return httpx.Response(500)
            return httpx.Response(
                200, json={"choices": [{"message": {"content": "{}"}}]}
            )

        async with httpx.AsyncClient(transport=httpx.MockTransport(route)) as http:
            assert await GitHub(http).enrich({"full_name": "a/b"}) is None
            rows = await Radar(DemoGitHub(http), Analyzer(http)).generate(now().date())
            assert rows and not rows[0]["analysis"]
            assert (
                calls.count("api.github.com") == 3
                and calls.count("example.invalid") == 30
            )
        bot = AsyncMock()
        bot.send_message.side_effect = [NetworkError("offline"), Forbidden("blocked")]
        assert await send(bot, 1, "x") == "blocked"
        db = MagicMock()
        db.connect.side_effect = OSError()
        with pytest.raises(OSError):
            await connect(db)
        assert db.connect.call_count == 3

    asyncio.run(run())


def test_logs(monkeypatch):
    monkeypatch.setenv("AI_API_KEY", "demo-secret")
    out = Safe().format(
        logging.makeLogRecord({"msg": "demo-secret https://example.invalid/private"})
    )
    assert "demo-secret" not in out and "private" not in out


def test_mobile():
    row = {
        "full_name": "a/b",
        "total_stars": 22275,
        "stars_today": 1851,
        "description": "word " * 50,
        "score": 3,
    }
    text = card(row, 1)
    assert "22.3K Stars\n📈 今日 +1,851 · 本周 未知" in text
    assert "word…" in text and "3.0/10" not in text
    row["analysis"] = asyncio.run(DemoAI(None).analyze({}))
    assert "上手难度 ★★☆☆☆" in card(row, 1)

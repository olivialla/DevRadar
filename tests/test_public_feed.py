import asyncio
import json
from datetime import UTC, datetime, timedelta

from crawler.collect import parse, publish
from services.news import select_news
from services.web_posts import web_posts


def test_rolling_feed(tmp_path):
    path = tmp_path / "posts.json"
    now = datetime.now(UTC)
    row = {"url": "one", "date": now.isoformat(), "points": 1}
    publish(
        path,
        [
            row,
            dict(row, url="two"),
            dict(row, url="old", date=(now - timedelta(hours=23)).isoformat()),
        ],
        now,
    )
    publish(path, [dict(row, points=50)], now + timedelta(hours=2))
    items = json.loads(path.read_bytes())["items"]
    assert {i["url"]: i["points"] for i in items} == {"one": 50, "two": 1}


def test_public_feed(tmp_path, monkeypatch):
    now = datetime.now(UTC)
    html = f"""<div class="loop-card__content"><h2>
    <a href="https://techcrunch.com/story/" class="loop-card__title-link">New AI benchmark</a></h2>
    <time datetime="{now.isoformat()}"></time><a href="/author/test/">Editor</a></div>"""
    (row,) = parse("TechCrunch", html)
    path = tmp_path / "feed.json"
    publish(
        path,
        [
            row,
            dict(row, url="https://other.example/"),
            dict(row, date=(now - timedelta(days=2)).isoformat()),
        ],
        now,
    )
    monkeypatch.delenv("CRAWL_FEED_URL", raising=False)
    monkeypatch.setenv("CRAWL_FEED_FILE", str(path))
    result = asyncio.run(web_posts(None))
    assert len(result) == 1 and result[0]["author"] == "Editor"
    assert len(select_news(result + result, [], now)) == 1
    path.write_text("broken")
    assert asyncio.run(web_posts(None)) == []

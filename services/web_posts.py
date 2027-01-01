"""Consume the optional public feed produced by the separate Crawl4AI worker."""

import asyncio
import json
import logging
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import urlsplit

import httpx

import config
from services.social import TOPIC, story

logger = logging.getLogger(__name__)
LOCAL_FEED = Path(__file__).resolve().parents[1] / "data" / "web-posts.json"
HOSTS = {
    "Hacker News": "news.ycombinator.com",
    "DEV": "dev.to",
    "TechCrunch": "techcrunch.com",
}


def parse_item(item):
    source = item["source"]
    url = item["url"]
    location = urlsplit(url)
    if (
        location.scheme != "https"
        or location.netloc != HOSTS[source]
        or len(url) > 300
        or any(c.isspace() for c in url)
    ):
        return None
    stamp = datetime.fromisoformat(item["date"])
    title = " ".join(item["title"].split())[:160]
    author = " ".join(item["author"].split())[:80]
    if (
        not stamp.tzinfo
        or not title
        or not config.now() - timedelta(hours=24) <= stamp <= config.now()
    ):
        return None
    if source == "Hacker News":
        row = story(
            source, title, url, stamp, int(item["points"]), int(item["replies"])
        )
        if row:
            row["author"] = author
        return row
    if source == "DEV" and not TOPIC.search(title):
        return None
    return {
        "kind": "news",
        "source": source,
        "url": url,
        "date": stamp.isoformat(),
        "title": title,
        "summary": "",
        "author": author,
        "web_post": True,
    }


async def web_posts(http):
    url = config.env("CRAWL_FEED_URL")
    path = config.env("CRAWL_FEED_FILE")
    if not url and not path:
        if not LOCAL_FEED.is_file():
            return []
        path = LOCAL_FEED
    try:
        async with asyncio.timeout(10):
            if url:
                if not url.startswith("https://"):
                    raise ValueError("Expected HTTPS")
                async with http.stream("GET", url, follow_redirects=False) as response:
                    response.raise_for_status()
                    data = bytearray()
                    async for chunk in response.aiter_bytes():
                        data.extend(chunk)
                        if len(data) > 512000:
                            raise ValueError("Feed too large")
            else:
                data = await asyncio.to_thread(Path(path).read_bytes)
        payload = json.loads(data)
        rows = []
        for item in payload["items"][:800]:
            try:
                row = parse_item(item)
                if row:
                    rows.append(row)
            except (KeyError, AttributeError, TypeError, ValueError, OverflowError):
                continue
        return rows
    except (
        httpx.HTTPError,
        OSError,
        TimeoutError,
        ValueError,
        TypeError,
        KeyError,
    ) as exc:
        logger.warning("Crawl4AI 采集结果暂不可用 %s", type(exc).__name__)
        return []

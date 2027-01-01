"""Collect public AI posts and publish a small, atomic JSON feed."""

import argparse
import asyncio
import json
import logging
import os
import tempfile
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)
PAGES = {
    "TechCrunch": "https://techcrunch.com/category/artificial-intelligence/",
    "DEV": "https://dev.to/t/ai",
    "Hacker News": "https://news.ycombinator.com/",
}
EXTRA_PAGES = [
    ("TechCrunch", "page/2/"),
    ("DEV", "/t/ai/latest"),
    ("Hacker News", "news?p=2"),
    ("Hacker News", "news?p=3"),
]


def parse(source, html):
    soup = BeautifulSoup(html, "html.parser")
    selector = {
        "TechCrunch": ".loop-card__content",
        "DEV": ".crayons-story__body",
        "Hacker News": "tr.athing",
    }[source]
    for card in soup.select(selector)[:60]:
        try:
            if source == "Hacker News":
                link = card.select_one(".titleline > a")
                info = card.find_next_sibling("tr")
                author = info.select_one(".hnuser")
                stamp = info.select_one(".age")["title"].split()[0]
                published = datetime.fromisoformat(stamp).replace(tzinfo=UTC)
                url = "item?id=" + str(int(card["id"]))
                score = int(info.select_one(".score").get_text().split()[0])
                comments = info.select("a")[-1].get_text(strip=True).split()
                replies = int(comments[0]) if comments and comments[0].isdigit() else 0
                metrics = {"points": score, "replies": replies}
            else:
                link = card.select_one(
                    ".loop-card__title-link"
                    if source == "TechCrunch"
                    else ".crayons-story__title a"
                )
                author = card.select_one(
                    "a[href*='/author/']"
                    if source == "TechCrunch"
                    else ".crayons-story__secondary"
                )
                published = datetime.fromisoformat(card.select_one("time")["datetime"])
                url = link["href"]
                metrics = {}
            title = " ".join(link.stripped_strings)
            url = urljoin(PAGES[source], url)
            if (
                not title
                or not published.tzinfo
                or urlsplit(url).netloc != urlsplit(PAGES[source]).netloc
            ):
                continue
            yield dict(
                source=source,
                title=title[:160],
                url=url,
                author=" ".join(author.stripped_strings)[:80] if author else "",
                date=published.astimezone(UTC).isoformat(),
                **metrics,
            )
        except (ValueError, TypeError, AttributeError, KeyError, IndexError):
            continue


def publish(path, rows, now):
    try:
        old = json.loads(path.read_bytes())["items"]
    except (OSError, ValueError, KeyError, TypeError):
        old = []
    merged = {}
    refreshed = False
    for batch in (old, rows):
        if not isinstance(batch, list):
            continue
        for item in batch:
            try:
                stamp = datetime.fromisoformat(item["date"])
                if now - timedelta(hours=24) <= stamp <= now:
                    merged[item["url"]] = item
                    if batch is rows:
                        refreshed = True
            except (KeyError, ValueError, TypeError):
                continue
    if not refreshed:
        raise RuntimeError("No current articles, retaining previous feed")
    rows = sorted(merged.values(), key=lambda r: r["date"], reverse=True)[:800]
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        "w", dir=path.parent, encoding="utf8", delete=False
    ) as out:
        json.dump(
            {"generated": now.isoformat(), "items": rows}, out, ensure_ascii=False
        )
    os.replace(out.name, path)
    return len(rows)


async def collect(path):
    from crawl4ai import AsyncWebCrawler, CacheMode, CrawlerRunConfig
    from crawl4ai.async_crawler_strategy import AsyncHTTPCrawlerStrategy

    options = CrawlerRunConfig(
        cache_mode=CacheMode.BYPASS, check_robots_txt=True, page_timeout=18000
    )
    now = datetime.now(UTC)
    items = {}
    async with AsyncWebCrawler(
        crawler_strategy=AsyncHTTPCrawlerStrategy(), verbose=False
    ) as crawler:
        pages = [
            *PAGES.items(),
            *((s, urljoin(PAGES[s], suffix)) for s, suffix in EXTRA_PAGES),
        ]
        for source, url in pages:
            try:
                await asyncio.sleep(1)
                async with asyncio.timeout(18):
                    result = await crawler.arun(url=url, config=options)
                if not result.success or result.status_code != 200:
                    logger.warning("%s unavailable %s", source, result.status_code)
                    continue
                count = 0
                for item in parse(source, result.html):
                    if (
                        now - timedelta(hours=24)
                        <= datetime.fromisoformat(item["date"])
                        <= now
                    ):
                        items[item["url"]] = item
                        count += 1
                print(source, count, flush=True)
            except Exception as exc:  # noqa: BLE001 - isolate each website
                logger.warning("%s failed: %s", source, type(exc).__name__)
    retained = publish(path, list(items.values()), now)
    print(
        f"Crawl4AI pages={len(pages)} fresh={len(items)} retained={retained}",
        flush=True,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    asyncio.run(collect(parser.parse_args().output))

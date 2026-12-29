"""Adapted from Thysrael/Horizon src/scrapers/github.py (MIT)."""

import re

from bs4 import BeautifulSoup

from utils.helpers import repo_name


def parse(html: str, period: str) -> list[dict]:
    soup = BeautifulSoup(html, "html.parser")
    items = []
    for article in soup.select("article.Box-row"):
        link = article.select_one("h2 a")
        href = (link.get("href") or "").strip() if link else ""
        try:
            name = repo_name(href.strip("/"))
        except ValueError:
            continue
        owner, _, repo = name.partition("/")

        def field(selector):
            node = article.select_one(selector)
            return node.get_text(" ", strip=True) if node else None

        def count(selector):
            m = re.fullmatch(r"([\d,]+)(?:\s+stars?.*)?", field(selector) or "")
            return int(m[1].replace(",", "")) if m and m[1][0].isdigit() else None

        row = dict(
            full_name=name,
            owner=owner,
            repository_name=repo,
            url="https://github.com/" + name,
            description=field("p"),
            programming_language=field("span[itemprop=programmingLanguage]"),
            total_stars=count("a[href*=stargazers]"),
            forks=count("a[href$='/forks']"),
            stars_today=None,
            stars_week=None,
        )
        row["stars_today" if period == "daily" else "stars_week"] = count(
            "span.d-inline-block.float-sm-right"
        )
        items.append(row)
    return items


def merge(rows: list[dict]) -> list[dict]:
    result = {}
    for row in rows:
        result.setdefault(repo_name(row["full_name"]), {}).update(
            {k: v for k, v in row.items() if v is not None}
        )
    for row in result.values():
        for k in (
            "stars_today",
            "stars_week",
            "total_stars",
            "forks",
            "description",
            "programming_language",
        ):
            row.setdefault(k, None)
    return list(result.values())

"""Fetch AI discussions through public feeds and configured social APIs."""

import asyncio
import logging
import re
from datetime import datetime, timedelta
from urllib.parse import urlsplit

import httpx
from bs4 import BeautifulSoup

import config

logger = logging.getLogger(__name__)
TOPIC = re.compile(
    r"\b(ai|llms?|openai|gpt\w*|claude|anthropic|gemini|deepseek|qwen|chatgpt|mistral|llama|grok|codex|transformers?|diffusion models?|neural networks?|vllm|inference|fine-tuning|artificial intelligence|machine learning|generative ai)\b|人工智能|大模型|语言模型|多模态",
    re.IGNORECASE,
)


def story(
    source, text, link, stamp, points, replies, target=None, *, summary="", tagged=False
):
    title = " ".join(text.split())
    if not title or not link.startswith("https://") or len(link) > 300:
        return None
    if not tagged and source != "Reddit" and not TOPIC.search(title + " " + summary):
        return None
    if not config.now() - timedelta(hours=24) <= stamp <= config.now():
        return None
    engagement = max(0, points) + 2 * max(0, replies)
    if not engagement:
        return None
    return {
        "kind": "news",
        "source": source,
        "title": title[:130],
        "summary": (title[130:] or summary)[:500],
        "date": stamp.astimezone(config.TZ).isoformat(),
        "url": link,
        "target": target or link,
        "engagement": engagement,
        "metric": f"{points} 分 · {replies} 评论"
        if source in ("Reddit", "Hacker News")
        else f"{points} 次互动 · {replies} 回复",
    }


async def social(http):
    cutoff = int((config.now() - timedelta(hours=24)).timestamp())
    requests = [
        (
            "Hacker News",
            "https://hn.algolia.com/api/v1/search",
            {
                "tags": "story",
                "numericFilters": f"created_at_i>{cutoff},points>0",
                "hitsPerPage": 300,
            },
            {},
        )
    ]
    requests.extend(
        [
            (
                "DEV",
                "https://dev.to/api/articles",
                {"tag": "ai", "top": 1, "per_page": 100},
                {},
            ),
            (
                "Hugging Face Papers",
                "https://huggingface.co/api/daily_papers",
                {"limit": 100},
                {},
            ),
            (
                "Mastodon",
                "https://mastodon.social/api/v1/trends/statuses",
                {"limit": 40},
                {},
            ),
        ]
    )
    if token := config.env("REDDIT_ACCESS_TOKEN"):
        requests.append(
            (
                "Reddit",
                "https://oauth.reddit.com/r/artificial+MachineLearning+LocalLLaMA/top",
                {"t": "day", "limit": 40},
                {
                    "Authorization": "Bearer " + token,
                    "User-Agent": config.env("REDDIT_USER_AGENT", "DevRadar/1.0"),
                },
            )
        )
    if config.env("ENABLE_PAID_X") == "1" and (token := config.env("X_BEARER_TOKEN")):
        requests.append(
            (
                "X",
                "https://api.x.com/2/tweets/search/recent",
                {
                    "query": "(OpenAI OR Claude OR Gemini OR LLM OR ChatGPT OR DeepSeek) -is:retweet -is:reply",
                    "start_time": datetime.fromtimestamp(cutoff, config.TZ).isoformat(),
                    "max_results": 100,
                    "sort_order": "relevancy",
                    "tweet.fields": "created_at,public_metrics,author_id",
                    "expansions": "author_id",
                    "user.fields": "username",
                },
                {"Authorization": "Bearer " + token},
            )
        )
    if token := config.env("FB_PAGE_TOKEN"):
        version = config.env("FB_GRAPH_VERSION", "")
        for page in config.env("FB_PAGE_IDS", "").split(",")[:5]:
            if page.isdigit() and re.fullmatch(r"v\d+\.\d+", version):
                requests.append(
                    (
                        "Facebook",
                        f"https://graph.facebook.com/{version}/{page}/posts",
                        {
                            "since": cutoff,
                            "fields": "message,from,created_time,permalink_url,reactions.limit(0).summary(true),comments.limit(0).summary(true)",
                        },
                        {"Authorization": "Bearer " + token},
                    )
                )
    batches = await asyncio.gather(*(fetch(http, *args) for args in requests))
    return [row for batch in batches for row in batch]


async def fetch(http, source, url, params, headers):
    rows = []
    try:
        async with asyncio.timeout(18):
            response = await http.get(
                url, params=params, headers=headers, follow_redirects=False
            )
        response.raise_for_status()
        data = response.json()
        if source in ("DEV", "Hugging Face Papers", "Mastodon"):
            items = data
        elif source == "Hacker News":
            items = data["hits"]
        elif source == "Reddit":
            items = [entry["data"] for entry in data["data"]["children"]]
        else:
            items = data["data"]
        users = (
            {u["id"]: u["username"] for u in data.get("includes", {}).get("users", [])}
            if source == "X"
            else {}
        )
        for item in items:
            try:
                row = parse(source, item)
                if row:
                    row["author"] = attribution(source, item, users)
                    rows.append(row)
            except (KeyError, ValueError, TypeError, AttributeError, OverflowError):
                continue
    except (
        httpx.HTTPError,
        TimeoutError,
        ValueError,
        KeyError,
        TypeError,
        AttributeError,
    ) as exc:
        logger.warning("%s 热点读取失败 %s", source, type(exc).__name__)
    return rows


def parse(source, item):
    if source == "DEV":
        if (item.get("reading_time_minutes") or 0) < 3:
            return None
        return story(
            source,
            item["title"],
            item["url"],
            datetime.fromisoformat(item["published_at"]),
            item["positive_reactions_count"],
            item["comments_count"],
            item.get("canonical_url"),
            summary=item.get("description") or "",
        )
    if source == "Hugging Face Papers":
        paper = item["paper"]
        stamp = paper.get("submittedOnDailyAt") or item["publishedAt"]
        row = story(
            source,
            item["title"],
            "https://huggingface.co/papers/" + paper["id"],
            datetime.fromisoformat(stamp),
            paper["upvotes"],
            item["numComments"],
            "https://arxiv.org/abs/" + paper["id"],
            summary=item["summary"],
            tagged=True,
        )
        if row:
            row["metric"] = f"{paper['upvotes']} 赞 · {item['numComments']} 评论"
        return row
    if source == "Mastodon":
        if (
            item.get("sensitive")
            or item.get("reblog")
            or item.get("visibility") != "public"
            or item.get("in_reply_to_id")
        ):
            return None
        content = BeautifulSoup(item["content"], "html.parser").get_text(
            " ", strip=True
        )
        target = (item.get("card") or {}).get("url")
        if not target or len(content) < 60:
            return None
        return story(
            source,
            content,
            item["url"],
            datetime.fromisoformat(item["created_at"]),
            item["favourites_count"] + item["reblogs_count"],
            item["replies_count"],
            target,
        )

    if source == "Hacker News":
        return story(
            source,
            item["title"],
            "https://news.ycombinator.com/item?id=" + item["objectID"],
            datetime.fromisoformat(item["created_at"]),
            item["points"],
            item["num_comments"],
            item.get("url"),
            summary=BeautifulSoup(item.get("story_text") or "", "html.parser").get_text(
                " ", strip=True
            ),
        )
    if source == "Reddit":
        if item.get("over_18") or item.get("stickied"):
            return None
        return story(
            source,
            item["title"],
            "https://www.reddit.com" + item["permalink"],
            datetime.fromtimestamp(item["created_utc"], config.TZ),
            item["score"],
            item["num_comments"],
            item.get("url"),
        )
    if source == "X":
        metrics = item["public_metrics"]
        return story(
            source,
            item["text"],
            "https://x.com/i/status/" + item["id"],
            datetime.fromisoformat(item["created_at"]),
            metrics["like_count"] + metrics["retweet_count"],
            metrics["reply_count"],
        )
    return story(
        source,
        item["message"],
        item["permalink_url"],
        datetime.fromisoformat(item["created_time"]),
        item["reactions"]["summary"]["total_count"],
        item["comments"]["summary"]["total_count"],
    )


def identity(row):
    try:
        url = urlsplit(row.get("target") or row["url"])
    except ValueError:
        url = urlsplit(row["url"])
    return (
        url.netloc.lower(),
        url.path.rstrip("/"),
        url.query if url.hostname == "news.ycombinator.com" else "",
    )


def attribution(source, item, users):
    if source == "Hugging Face Papers":
        submitter = (
            item.get("submittedBy") or item["paper"].get("submittedOnDailyBy") or {}
        )
        return submitter.get("name") or submitter.get("fullname") or ""
    if source == "DEV":
        return "@" + item["user"]["username"]
    if source == "Mastodon":
        return "@" + item["account"]["acct"]
    if source == "X":
        name = users.get(item.get("author_id"))
        return (
            "@" + name
            if name
            else "ID " + item["author_id"]
            if item.get("author_id")
            else ""
        )
    if source == "Facebook":
        return (item.get("from") or {}).get("name") or ""
    name = item.get("author")
    if source == "Reddit":
        community = item.get("subreddit_name_prefixed") or ""
        return " · ".join(
            filter(
                None,
                [
                    community,
                    "u/" + name
                    if name and name != "[deleted]"
                    else "账号已删除"
                    if name
                    else "作者未公开",
                ],
            )
        )
    return name or ""

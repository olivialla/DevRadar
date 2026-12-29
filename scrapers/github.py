import asyncio
import logging
import time

import httpx

from config import env
from scrapers.trending import merge, parse
from utils.helpers import clean, repo_name


class GitHub:
    def __init__(self, http: httpx.AsyncClient):
        self.http = http
        self.gate = asyncio.Semaphore(2)
        self.reset = 0

    async def fetch(self, path: str, raw=False):
        """只向 API 域发送凭据，流式限制响应大小，限流时停止请求。"""
        api = path.startswith("/repos/")
        url = ("https://api.github.com" if api else "https://github.com") + path
        headers = {
            "Accept": "application/vnd.github.raw+json"
            if raw
            else "application/json"
            if api
            else "text/html"
        }
        if api and env("GITHUB_TOKEN"):
            headers["Authorization"] = "Bearer " + env("GITHUB_TOKEN")
        async with self.gate:
            for attempt in range(3):
                if api and time.time() < self.reset:
                    return None
                try:
                    async with self.http.stream(
                        "GET", url, headers=headers, follow_redirects=False
                    ) as res:
                        if api and res.headers.get("x-ratelimit-remaining") == "0":
                            self.reset = float(
                                res.headers.get("x-ratelimit-reset", time.time() + 3600)
                            )
                        if res.status_code in (403, 429):
                            if api:
                                self.reset = max(
                                    self.reset,
                                    time.time()
                                    + int(res.headers.get("retry-after", 60)),
                                )
                            return None
                        if res.status_code < 500 and res.status_code != 200:
                            return None
                        res.raise_for_status()
                        buf = bytearray()
                        async for chunk in res.aiter_bytes(32768):
                            buf.extend(chunk)
                            if raw and len(buf) >= 60000:
                                break
                            if len(buf) > 2500000:
                                return None
                        if raw or not api:
                            return buf.decode("utf8", "replace")
                        import json

                        return json.loads(buf)
                except (httpx.HTTPError, ValueError):
                    if attempt < 2:
                        await asyncio.sleep(2**attempt)
            logging.warning("GitHub 请求重试耗尽")
            return None

    async def trending(self) -> list:
        rows = []
        for period in ("daily", "weekly"):
            html = await self.fetch("/trending?since=" + period)
            if html:
                rows.extend(await asyncio.to_thread(parse, html, period))
        return merge(rows)

    async def enrich(self, row: dict) -> dict | None:
        name = repo_name(row["full_name"])
        path = "/repos/" + name
        info = await self.fetch(path)
        if (
            not info
            or info.get("archived") is not False
            or info.get("private") is not False
            or info.get("disabled")
        ):
            return None
        raw = await self.fetch(path + "/readme", True)
        tree = await self.fetch(path + "/contents")
        owner, repo = name.split("/")
        return {
            **row,
            "owner": owner,
            "repository_name": repo,
            "full_name": name,
            "url": "https://github.com/" + name,
            **{
                k: info.get(k)
                for k in ("created_at", "pushed_at", "topics", "default_branch")
            },
            "description": info.get("description") or row.get("description"),
            "license": (info.get("license") or {}).get("name"),
            "programming_language": info.get("language")
            or row.get("programming_language"),
            "total_stars": info.get("stargazers_count", row.get("total_stars")),
            "forks": info.get("forks_count", row.get("forks")),
            "root": [i["name"] for i in tree[:60]] if isinstance(tree, list) else None,
            "readme": await asyncio.to_thread(clean, raw) if raw else None,
        }

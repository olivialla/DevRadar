import asyncio
import json
import logging

import httpx

from ai.prompts import LIST, SCORES, SYSTEM, TEXT
from config import CONCURRENCY, MODEL, env

DOTS_ROOT = "https://note3-prev-api.askdiandian.com"
DOTS_BASE = DOTS_ROOT + "/v1"
DOTS_MODEL = "dots3-note-prev"


def endpoint(base: str, key: str) -> tuple[str, dict[str, str]]:
    """仅对精确匹配的 Dots 官方接口使用专属认证头。"""
    base = base.strip().rstrip("/")
    if base in (DOTS_ROOT, DOTS_BASE, DOTS_BASE + "/chat/completions"):
        return DOTS_BASE + "/chat/completions", {"api-key": key}
    return base + "/chat/completions", {"Authorization": "Bearer " + key}


def validate(a: dict) -> dict:
    if not isinstance(a, dict) or set(a) != set(TEXT + LIST + SCORES + ("difficulty",)):
        raise ValueError("字段错误")
    for key in TEXT:
        if not isinstance(a[key], str) or not a[key].strip() or len(a[key]) > 300:
            raise ValueError(key)
    for key in LIST:
        if (
            not isinstance(a[key], list)
            or len(a[key]) > 8
            or any(not isinstance(i, str) or len(i) > 80 for i in a[key])
        ):
            raise ValueError(key)
    if type(a["difficulty"]) is not int or not 1 <= a["difficulty"] <= 5:
        raise ValueError("difficulty")
    for key in SCORES:
        if type(a[key]) not in (int, float) or not 0 <= a[key] <= 10:
            raise ValueError(key)
    return a


class Analyzer:
    def __init__(self, http: httpx.AsyncClient):
        self.http = http
        self.gate = asyncio.Semaphore(CONCURRENCY)
        self.calls = self.ok = 0

    async def analyze(self, row: dict, *, retry: bool = True) -> dict | None:
        base = env("AI_BASE_URL", "").rstrip("/")
        key = env("AI_API_KEY")
        if not (base.startswith("https://") and key and MODEL):
            return None
        url, headers = endpoint(base, key.strip())
        body = dict(
            model=MODEL,
            messages=[
                dict(role="system", content=SYSTEM),
                dict(role="user", content=json.dumps(row, ensure_ascii=False)),
            ],
            max_tokens=1600,
        )
        async with self.gate:
            for attempt in range(2 if retry else 1):
                try:
                    self.calls += 1
                    res = await self.http.post(
                        url,
                        json=body,
                        headers=headers,
                        follow_redirects=False,
                        timeout=50,
                    )
                    if 300 <= res.status_code < 500:
                        logging.warning("AI HTTP %d", res.status_code)
                        break
                    res.raise_for_status()
                    payload = res.json()
                    usage = payload.get("usage") or {}
                    logging.info(
                        "AI tokens %s",
                        {
                            k: v
                            for k, v in usage.items()
                            if k
                            in ("prompt_tokens", "completion_tokens", "total_tokens")
                            and type(v) is int
                        },
                    )
                    result = validate(
                        json.loads(payload["choices"][0]["message"]["content"])
                    )
                    self.ok += 1
                    return result
                except (
                    httpx.HTTPError,
                    KeyError,
                    ValueError,
                    TypeError,
                    IndexError,
                    AttributeError,
                ) as exc:
                    logging.warning("AI 请求或格式校验失败 %s", type(exc).__name__)
                    if retry and attempt == 0:
                        await asyncio.sleep(1)
        logging.warning("AI 不可用，采用基础介绍")
        return None

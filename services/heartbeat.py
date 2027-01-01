"""仅上报聚合指标和公开日报仓库名。"""

import asyncio
import hmac
import json
import logging
import re
import time
from pathlib import Path
from datetime import timedelta

import httpx
from sqlalchemy import func, select

from config import now
from database.connection import ROOT
from database.models import User

log = logging.getLogger(__name__)


def rss() -> int:
    try:
        for line in Path("/proc/self/status").read_text().splitlines():
            if line.startswith("VmRSS:"):
                return round(int(line.split()[1]) / 1024)
    except OSError:
        pass
    return 0


def install_monitor(app, radar) -> None:
    path = ROOT / "monitor.secret"
    if not path.exists():
        return
    key = path.read_bytes().strip()
    endpoint = (ROOT / "monitor.url").read_text().strip()
    started = time.monotonic()
    connected = False

    async def heartbeat(context):
        nonlocal connected
        if not context.application.updater.running:
            return
        try:
            async with asyncio.timeout(12):
                day = now().date()
                rows = await radar.store.report(day) or []
                latest = rows or await radar.store.report(day - timedelta(days=1)) or []
                names = [
                    r["full_name"]
                    for r in latest[:10]
                    if re.fullmatch(
                        r"[a-zA-Z0-9-]{1,39}/[a-zA-Z0-9_.-]{1,100}",
                        r.get("full_name", ""),
                    )
                ]
                async with radar.store.session() as session:
                    users = await session.scalar(
                        select(func.count()).select_from(User).where(User.subscribed)
                    )
                raw = json.dumps(
                    {
                        "ts": int(time.time()),
                        "rss": rss(),
                        "uptime": int(time.monotonic() - started),
                        "projects": len(rows),
                        "repos": names,
                        "ai": sum(bool(r.get("analysis")) for r in rows),
                        "users": users,
                        "calls": radar.ai.calls,
                        "ok": radar.ai.ok,
                    }
                ).encode()
                signature = hmac.digest(key, raw, "sha256").hex()
                async with httpx.AsyncClient(timeout=6, trust_env=False) as client:
                    result = await client.post(
                        endpoint, content=raw, headers={"X-Signature": signature}
                    )
                    result.raise_for_status()
                    if result.status_code != 204:
                        raise ValueError("unexpected status")
            if not connected:
                log.info("监控心跳已接通")
            connected = True
        except Exception as exc:  # noqa: BLE001 - 监控故障不能影响日报任务
            connected = False
            log.warning("监控心跳失败 %s", type(exc).__name__)

    app.job_queue.run_repeating(
        heartbeat,
        interval=60,
        first=5,
        job_kwargs={"max_instances": 1, "coalesce": True},
    )

import asyncio
import logging
from datetime import date, timedelta

from ai.analyzer import Analyzer
from config import CAP, EXCLUDED_REPOS, LIMIT, now
from database.repository import Store
from scrapers.github import GitHub
from services.ranking import heat, score
from utils.helpers import clean, repo_name

logger = logging.getLogger(__name__)


class Radar:
    def __init__(self, github: GitHub, ai: Analyzer, store: Store | None = None):
        self.github, self.ai, self.store = github, ai, store
        self.lock = asyncio.Lock()
        self.slots = asyncio.Semaphore(3)

    async def project(self, row: dict) -> dict | None:
        async with self.slots:
            data = await self.github.enrich(row)
            if not data:
                return None
            rid = await self.store.repo(data) if self.store else None
            result = await self.store.get(rid) if self.store else None
            if not result:
                result = await self.ai.analyze(data)
                if result and self.store:
                    await self.store.cache(rid, result)
            data.pop("readme", None)
            data.update(id=rid, analysis=result)
            data["score"] = score(data)
            return data

    async def repair(self, day: date, rows: list, *, force: bool = False) -> list:
        """在生成锁内补齐缺失分析。保持槽位稳定，旧消息的详情按钮仍指向原项目。"""
        missing = [r for r in rows if not r.get("analysis")]
        if not missing:
            return rows
        meta = rows[0].get("_repair", {})
        if not force and (
            meta.get("attempts", 0) >= 2 or meta.get("after", 0) > now().timestamp()
        ):
            return rows
        for row in missing:
            try:
                rid = row["id"]
                result = await self.store.get(rid)
                if not result:
                    # 复用当天的 GitHub 元数据，只补回未持久化的 README。
                    name = repo_name(row["full_name"])
                    try:
                        async with asyncio.timeout(12):
                            raw = await self.github.fetch(f"/repos/{name}/readme", True)
                    except TimeoutError:
                        logger.warning("README 超时，仅使用已保存的项目元数据")
                        raw = None
                    data = {
                        k: v
                        for k, v in row.items()
                        if k not in {"id", "analysis", "score", "_repair"}
                    }
                    data["readme"] = (
                        await asyncio.to_thread(clean, raw) if raw else None
                    )
                    # HTTP 读取超时只约束相邻数据块，另设整个分析的时限。
                    async with asyncio.timeout(45):
                        result = await self.ai.analyze(data)
                    if result:
                        await self.store.cache(rid, result)
                if result:
                    updated = dict(row, analysis=result)
                    row.update(analysis=result, score=score(updated))
            except Exception as exc:  # noqa: BLE001 - 隔离独立任务失败
                logger.warning("补全项目失败 %s", type(exc).__name__)
        rows[0].pop("_repair", None)
        remaining = sum(not r.get("analysis") for r in rows)
        if remaining:
            rows[0]["_repair"] = {
                "attempts": meta.get("attempts", 0) + 1,
                "after": (now() + timedelta(hours=1)).timestamp(),
            }
        await self.store.replace_report(day, rows)
        logger.info(
            "日报 %s 已写入，AI 分析 %d/%d", day, len(rows) - remaining, len(rows)
        )
        return rows

    async def generate(self, day: date, *, force_repair: bool = False) -> list:
        """锁内复查快照，同时触发时只有第一次会消耗额度。"""
        async with self.lock:
            if self.store and (saved := await self.store.report(day)):
                return await self.repair(day, saved, force=force_repair)
            recent = await self.store.recent(day) if self.store else set()
            recent.update(EXCLUDED_REPOS)
            rows = [
                r for r in await self.github.trending() if r["full_name"] not in recent
            ]
            rows.sort(key=lambda r: heat(r) or 0, reverse=True)
            results = await asyncio.gather(
                *(self.project(r) for r in rows[:CAP]), return_exceptions=True
            )
            good = []
            for item in results:
                if isinstance(item, Exception):
                    logger.warning("候选处理失败 %s", type(item).__name__)
                elif item:
                    good.append(item)
            best = sorted(
                good,
                key=lambda r: r["score"] if r["score"] is not None else -1,
                reverse=True,
            )[:LIMIT]
            if best and self.store:
                if any(not r.get("analysis") for r in best):
                    best[0]["_repair"] = {
                        "after": (now() + timedelta(minutes=20)).timestamp()
                    }
                await self.store.save(day, best)
            return best

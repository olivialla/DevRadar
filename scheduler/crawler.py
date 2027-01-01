"""Run the HTTP-only crawler outside the Telegram process."""

import asyncio
import logging
import os
import sys
from pathlib import Path

import httpx

from database.connection import ROOT
from services.web_posts import LOCAL_FEED, web_posts

logger = logging.getLogger(__name__)


async def refresh(context):
    worker = ROOT / "crawler" / "collect.py"
    packages = ROOT / "crawler" / "packages"
    env = {
        k: os.environ[k]
        for k in ("HOME", "PATH", "LANG", "SYSTEMROOT", "PYTHONUSERBASE")
        if k in os.environ
    }
    env.update(
        PYTHONPATH=os.pathsep.join(
            [str(packages), str(Path(httpx.__file__).resolve().parent.parent)]
        ),
        PYTHONDONTWRITEBYTECODE="1",
        OPENBLAS_NUM_THREADS="1",
        OMP_NUM_THREADS="1",
        CRAWL4_AI_BASE_DIRECTORY=str(ROOT / "data"),
        CRAWL4AI_NO_CLOUD_NOTICE="1",
        LITELLM_LOCAL_MODEL_COST_MAP="True",
    )
    process = await asyncio.create_subprocess_exec(
        sys.executable, "-u", str(worker), str(LOCAL_FEED), cwd=ROOT, env=env
    )
    try:
        async with asyncio.timeout(150):
            code = await process.wait()
        if code:
            logger.warning("Crawl4AI 采集退出 %s，保留上次结果", code)
        else:
            logger.info(
                "Crawl4AI 更新成功，可用候选 %d", len(await web_posts(context.job.data))
            )
    except TimeoutError:
        logger.warning("Crawl4AI 采集超时")
    finally:
        if process.returncode is None:
            process.kill()
            await process.wait()


def install_crawler(app, http):
    if os.getenv("CRAWL_FEED_URL") or os.getenv("CRAWL_FEED_FILE"):
        return
    if not (ROOT / "crawler" / "packages" / "crawl4ai").is_dir():
        return
    app.job_queue.run_repeating(
        refresh,
        interval=1800,
        first=10,
        data=http,
        job_kwargs={"max_instances": 1, "coalesce": True},
    )
    logger.info("Crawl4AI HTTP 采集任务已启用，间隔 30 分钟")

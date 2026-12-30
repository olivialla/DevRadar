from datetime import datetime, time
from os import getenv as env
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

load_dotenv(interpolate=False)
TZ = ZoneInfo(env("TIMEZONE", "Asia/Shanghai"))
FETCH = time.fromisoformat(env("FETCH_TIME", "07:30"))
PUSH = time.fromisoformat(env("PUSH_TIME", "08:00"))
LIMIT = int(env("DAILY_PROJECT_LIMIT", 10))
CAP = int(env("MAX_AI_CANDIDATES", 15))
DAYS = int(env("DEDUP_DAYS", 7))
CONCURRENCY = int(env("AI_CONCURRENCY", 2))
if not (
    FETCH <= PUSH and 1 <= LIMIT <= CAP <= 15 and DAYS >= 0 and 1 <= CONCURRENCY <= 4
):
    raise ValueError("请检查时刻、条数、去重周期和并发配置")
WEIGHTS = dict(
    innovation_score=0.25,
    learning_score=0.25,
    practical_score=0.20,
    heat=0.20,
    activity=0.10,
)
EXCLUDED_REPOS = frozenset(
    x.strip().lower() for x in env("EXCLUDED_REPOS", "").split(",") if x.strip()
)
README_LIMIT = 5000
MODEL = env("AI_MODEL", "")


def now() -> datetime:
    return datetime.now(TZ)

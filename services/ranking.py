import math
from datetime import datetime

from config import WEIGHTS, now


def heat(row: dict) -> float | None:
    """日均增量除以规模平方根，再对数压缩。"""
    stars = row.get("total_stars")
    daily = row.get("stars_today")
    if daily is None and row.get("stars_week") is not None:
        daily = row["stars_week"] / 7
    if stars is None or daily is None:
        return None
    return min(10, 4 * math.log1p(daily / math.sqrt(100 + stars)))


def score(row: dict) -> float | None:
    parts = dict(row.get("analysis") or {})
    parts["heat"] = heat(row)
    if ts := row.get("pushed_at"):
        days = max(0, (now() - datetime.fromisoformat(ts)).total_seconds() / 86400)
        parts["activity"] = 10 * 2 ** (-days / 30)
    # 缺失维度不贡献分值，保留原分母，防止基础介绍因缺项获得高分。
    if not any(parts.get(k) is not None for k in WEIGHTS):
        return None
    return round(
        sum(w * (parts.get(k) or 0) for k, w in WEIGHTS.items())
        / sum(WEIGHTS.values()),
        2,
    )

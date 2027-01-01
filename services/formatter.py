import re
from html import escape
from textwrap import wrap


def show(v) -> str:
    if isinstance(v, list):
        v = " · ".join(v)
    return str(v) if v is not None and v != "" else "未知"


def overview(day, rows: list) -> str:
    return f"📡 <b>DevRadar | GitHub 每日精选</b>\n📅 {day} · 精选 {len(rows)} 个开源项目"


def compact(n: int | None) -> str:
    if n is None:
        return "未知"
    for unit, scale in (("M", 1_000_000), ("K", 1_000)):
        if n >= scale:
            return f"{n / scale:.1f}".removesuffix(".0") + unit
    return str(n)


def growth(n: int | None) -> str:
    return f"{n:+,}" if n is not None else "未知"


def excerpt(value, limit: int = 125) -> str:
    """优先保留整句或完整单词，最后才按字符截断。"""
    text = " ".join(show(value).split())
    if len(text) > limit:
        head = text[: limit - 1]
        cuts = [m.end() for m in re.finditer(r"[。！？；，]|[.!?](?=\s)|\s", head)]
        if cuts and cuts[-1] >= limit // 2:
            head = head[: cuts[-1]]
        text = head.rstrip() + "…"
    return escape(text)


def project_caption(day, row: dict) -> str:
    """为 Telegram 图片说明保留短摘要，长分析由详情按钮展示。"""
    analysis = row.get("analysis") or {}
    language = row.get("programming_language") or ""
    tag = {"C++": "CPP", "C#": "CSharp", "F#": "FSharp"}.get(language, language)
    tag = re.sub(r"\W+", "", tag)[:24] or "开源项目"
    lines = [
        f"#{tag}   ·   {day:%m 月 %d 日}",
        f'<b><a href="{escape(row["url"], quote=True)}">{escape(row["full_name"])}</a></b>',
    ]
    summary = analysis.get("summary") or row.get("description")
    if summary:
        lines.append(f"<blockquote>{excerpt(summary, 165)}</blockquote>")
    stack = analysis.get("tech_stack")
    if stack and show(stack) != language:
        lines.append(excerpt(stack, 60))
    stats = [f"⭐ {compact(row.get('total_stars'))} Stars"]
    for label, key in (("今日", "stars_today"), ("本周", "stars_week")):
        if row.get(key) is not None:
            stats.append(f"{label} {growth(row[key])}")
    lines.append("  ·  ".join(stats))
    assessment = []
    if analysis and row.get("score") is not None:
        assessment.append(f"综合评分 {row['score']:.1f}/10")
    if difficulty := analysis.get("difficulty"):
        assessment.append("上手难度 " + "★" * difficulty + "☆" * (5 - difficulty))
    if assessment:
        lines[-1] += "\n" + "  ·  ".join(assessment)
    return "\n\n".join(lines)


def card(r: dict, index: int) -> str:
    a = r.get("analysis") or {}
    diff = a.get("difficulty")
    rank = ("🥇", "🥈", "🥉")[index - 1] if index <= 3 else "🔹"
    fields = [
        f"{rank} <b>{index:02} · {escape(r['full_name'])}</b>",
        "",
        f"⭐ {compact(r.get('total_stars'))} Stars",
        f"📈 今日 {growth(r.get('stars_today'))} · 本周 {growth(r.get('stars_week'))}",
        "💻 " + excerpt(a.get("tech_stack") or r.get("programming_language"), 55),
    ]
    for label, value in [
        ("📖 项目简介", a.get("summary") or r.get("description")),
        ("⚙️ 核心技术", a.get("technical_principle")),
        ("🎓 学习价值", a.get("learning_value")),
        ("💡 二次开发", a.get("development_ideas")),
    ]:
        if value:
            fields.append(f"\n<b>{label}</b>\n" + excerpt(value))
    fields.append("")
    if not a:
        fields.append("基础介绍 · 暂无 AI 综合评分")
    elif r.get("score") is not None:
        fields.append(f"📊 综合评分 <b>{r['score']:.1f}/10</b>")
    if diff:
        fields.append("🔥 上手难度 " + "★" * diff + "☆" * (5 - diff))
    return "\n".join(fields)


def details(r: dict) -> list[str]:
    """先拆纯文本再转义，避免切断 HTML 实体或标签。"""
    a = r.get("analysis") or {}
    lines = [r["full_name"], r["url"]]
    for key, label in zip(
        (
            "description",
            "programming_language",
            "license",
            "created_at",
            "pushed_at",
            "topics",
            "default_branch",
            "root",
            "total_stars",
            "forks",
            "score",
        ),
        (
            "描述",
            "语言",
            "许可",
            "创建",
            "最近推送",
            "主题",
            "默认分支",
            "根目录（最多60项）",
            "Stars",
            "Forks",
            "综合分",
        ),
    ):
        if key != "score" or a:
            lines.append(label + "：" + show(r.get(key)))
    if not a:
        lines.append("暂无 AI 分析")
    for key, label in zip(
        (
            "summary",
            "problem",
            "tech_stack",
            "technical_principle",
            "use_cases",
            "learning_value",
            "difficulty",
            "development_ideas",
            "innovation_score",
            "learning_score",
            "practical_score",
            "recommendation",
        ),
        (
            "简介",
            "解决问题",
            "技术栈",
            "原理",
            "场景",
            "学习价值",
            "难度",
            "开发建议",
            "创新",
            "学习",
            "实用",
            "推荐理由",
        ),
    ):
        if a:
            lines.append(label + "：" + show(a[key]))
    chunks = [""]
    for line in lines:
        for part in wrap(line, 500):
            safe = escape(part) + "\n"
            if len(chunks[-1]) + len(safe) > 3500:
                chunks.append("")
            chunks[-1] += safe
    return chunks

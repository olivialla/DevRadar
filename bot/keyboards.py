from datetime import date

from telegram import InlineKeyboardButton as Button
from telegram import InlineKeyboardMarkup, ReplyKeyboardMarkup

from services.formatter import project_caption
from services.news import news_caption

ACTIONS = {
    "📰 今日精选": "/daily",
    "🤖 AI 热点": "/news",
    "📚 历史日报": "/history",
    "⭐ 我的收藏": "/favorites",
    "🔍 分析项目": "/analyze",
    "🔔 开启订阅": "/start",
    "🔕 暂停订阅": "/stop",
    "❓ 使用帮助": "/help",
}
labels = list(ACTIONS)
MENU = ReplyKeyboardMarkup(
    [labels[i : i + 2] for i in range(0, len(labels), 2)], resize_keyboard=True
)
PAGE_SIZE = 7


def favorite_buttons(day: date, slot: int, saved: bool, *, news: bool = False):
    action, label = ("remove", "取消收藏") if saved else ("save", "⭐ 收藏")
    if news:
        action = "news_" + action
    return [
        Button(label, callback_data=f"{action}:{day}:{slot}"),
        Button(
            "⭐ 我的收藏", callback_data="news_favorites:0" if news else "favorites:0"
        ),
    ]


def news_page(day: date, rows: list, slot: int, saved: bool = False):
    row = rows[slot - 1]
    actions = [
        Button("查看原帖 ↗" if row.get("metric") else "阅读原文 ↗", url=row["url"])
    ]
    target = row.get("target") or ""
    if target.startswith("https://") and target != row["url"] and len(target) <= 300:
        if row["source"] == "Hacker News":
            actions.append(Button("阅读原文 ↗", url=target))
        elif row["source"] == "Hugging Face Papers":
            actions.append(Button("查看论文 ↗", url=target))
    buttons = [actions, favorite_buttons(day, slot, saved, news=True)]
    size = len(rows)
    if size > 1:
        buttons.append(
            [
                Button("‹ 上一条", callback_data=f"news:{day}:{slot - 1 or size}"),
                Button(f"{slot} / {size}", callback_data="news_index"),
                Button("下一条 ›", callback_data=f"news:{day}:{slot % size + 1}"),
            ]
        )
    return news_caption(day, row), InlineKeyboardMarkup(buttons)


def project_page(
    day: date, rows: list, slot: int, saved: bool
) -> tuple[str, InlineKeyboardMarkup]:
    """按钮指向固定日期和项目序号，跨天也能继续浏览。"""
    row = rows[slot - 1]
    key = f"{day}:{slot}"
    buttons = [
        [
            Button("查看仓库 ↗", url=row["url"]),
            Button("详细分析", callback_data=f"detail:{key}"),
        ],
        favorite_buttons(day, slot, saved),
    ]
    if len(rows) > 1:
        buttons.append(
            [
                Button("‹ 上一个", callback_data=f"page:{day}:{slot - 1 or len(rows)}"),
                Button(f"{slot} / {len(rows)}", callback_data="index"),
                Button("下一个 ›", callback_data=f"page:{day}:{slot % len(rows) + 1}"),
            ]
        )
    buttons.append([Button("📚 历史日报", callback_data="history:0")])
    return project_caption(day, row), InlineKeyboardMarkup(buttons)


async def directory_page(db, uid: int, kind: str, page: int, *, auto_select=False):
    offset = page * PAGE_SIZE
    limit = PAGE_SIZE + 1
    if kind == "news_favorites":
        rows = await db.news_favorites(uid, offset, limit)
    else:
        rows = await db.directory(uid, kind == "favorites", offset, limit)
        if auto_select and kind == "favorites" and not rows:
            rows = await db.news_favorites(uid, offset, limit)
            if rows:
                kind = "news_favorites"
    news = kind == "news_favorites"
    title = {
        "favorites": "⭐ 我的收藏 · GitHub 项目",
        "news_favorites": "⭐ 我的收藏 · AI 热点",
        "history": "📚 历史日报",
    }[kind]
    action = "news" if news else "page"
    buttons = [
        [Button(name or str(day), callback_data=f"{action}:{day}:{slot}")]
        for day, slot, name in rows[:PAGE_SIZE]
    ]
    nav = []
    if page:
        nav.append(Button("◀ 上一页", callback_data=f"{kind}:{page - 1}"))
    if len(rows) > PAGE_SIZE:
        nav.append(Button("下一页 ▶", callback_data=f"{kind}:{page + 1}"))
    if nav:
        buttons.append(nav)
    if not rows:
        title += "\n本页暂无记录。"
    if news:
        buttons.append([Button("查看 GitHub 收藏", callback_data="to_projects")])
        buttons.append([Button("🤖 今日 AI 热点", callback_data="news_today")])
    else:
        if kind == "favorites":
            buttons.append([Button("查看 AI 热点收藏", callback_data="to_news")])
        buttons.append([Button("📰 今日精选", callback_data="today")])
    return title, InlineKeyboardMarkup(buttons)

from datetime import date

from telegram import InlineKeyboardButton as Button
from telegram import InlineKeyboardMarkup, ReplyKeyboardMarkup

from services.formatter import card, overview

ACTIONS = {
    "📰 今日精选": "/daily",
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


def project_page(
    day: date, rows: list, slot: int, saved: bool
) -> tuple[str, InlineKeyboardMarkup]:
    """按钮指向固定日期和项目序号，跨天也能继续浏览。"""
    row = rows[slot - 1]
    key = f"{day}:{slot}"
    action, label = ("remove", "取消收藏") if saved else ("save", "⭐ 收藏")
    buttons = [
        [
            Button("GitHub ↗", url=row["url"]),
            Button("详细分析", callback_data=f"detail:{key}"),
        ],
        [
            Button(label, callback_data=f"{action}:{key}"),
            Button("⭐ 我的收藏", callback_data="favorites:0"),
        ],
    ]
    if len(rows) > 1:
        buttons.append(
            [
                Button("◀ 上一个", callback_data=f"page:{day}:{slot - 1 or len(rows)}"),
                Button(f"{slot}/{len(rows)}", callback_data="index"),
                Button("下一个 ▶", callback_data=f"page:{day}:{slot % len(rows) + 1}"),
            ]
        )
    buttons.append([Button("📚 历史日报", callback_data="history:0")])
    text = overview(day, rows) + "\n\n" + card(row, slot)
    return text, InlineKeyboardMarkup(buttons)


async def directory_page(db, uid: int, kind: str, page: int):
    favorites = kind == "favorites"
    rows = await db.directory(uid, favorites, page * PAGE_SIZE, PAGE_SIZE + 1)
    title = "⭐ 我的收藏" if favorites else "📚 历史日报"
    buttons = [
        [Button(name or str(day), callback_data=f"page:{day}:{slot}")]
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
    buttons.append([Button("📰 今日精选", callback_data="today")])
    return title, InlineKeyboardMarkup(buttons)

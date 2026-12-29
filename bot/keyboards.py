from telegram import InlineKeyboardButton as Button
from telegram import InlineKeyboardMarkup


def keyboard(row: dict, day, slot: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                Button("查看 GitHub 项目", url=row["url"]),
                Button("详细分析", callback_data=f"detail:{day}:{slot}"),
            ]
        ]
    )

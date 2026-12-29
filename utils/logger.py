import logging
import os
import re
from logging.handlers import RotatingFileHandler
from pathlib import Path


class Safe(logging.Formatter):
    def format(self, record):
        text = super().format(record)
        for key in ("AI_API_KEY", "GITHUB_TOKEN", "TELEGRAM_BOT_TOKEN"):
            if value := os.getenv(key):
                text = text.replace(value, "***")
        return re.sub(r"(?:https?|sqlite\+aiosqlite)://\S+", "[URL]", text)


def setup() -> None:
    Path("logs").mkdir(exist_ok=True)
    handlers = [
        logging.StreamHandler(),
        RotatingFileHandler(
            "logs/devradar.log", maxBytes=1048576, backupCount=3, encoding="utf8"
        ),
    ]
    for h in handlers:
        h.setFormatter(Safe("%(asctime)s %(levelname)s %(message)s"))
    logging.basicConfig(
        level=os.getenv("LOG_LEVEL", "INFO"), handlers=handlers, force=True
    )
    for name in ("httpx", "httpcore", "telegram", "apscheduler", "aiosqlite"):
        logging.getLogger(name).setLevel(logging.WARNING)

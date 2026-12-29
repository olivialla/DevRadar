# DevRadar 1.0

[中文](README.md)

A single-process Python 3.12 Telegram bot that publishes a Simplified Chinese digest of public GitHub projects. It combines daily and weekly Trending charts with GitHub REST metadata, ranks up to 15 candidates and stores snapshots in SQLite 3.35+ via SQLAlchemy 2.0 and aiosqlite.

~~~sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python main.py --mock
python -m pytest
cp .env.example .env
~~~

Use --preview for live public data without Telegram or database writes. Configured AI calls can incur charges. For production, set TELEGRAM_BOT_TOKEN. DB_PATH defaults to data/devradar.db. Keep the database on persistent local storage. Configure AI_API_KEY, AI_MODEL and an HTTPS AI_BASE_URL including any API version prefix for OpenAI-compatible chat completions. GITHUB_TOKEN is optional.

Run `python main.py` to automatically apply Alembic migrations and start polling. Use --init-db to initialize without Telegram. Use --backup for an online snapshot. The scheduler keeps three daily backups by default. Copy snapshots off the server before reinstalling. Use one polling process. Private chat commands include /start, /stop, /daily, /help and /analyze owner/repo. Default preparation and delivery times are 07:30 and 08:00 Asia/Shanghai. Restarting can trigger same-day catch-up. Ambiguous network failures can cause missed or duplicate messages.

Missing AI analyses are retried without resending the digest. Use /daily to read the updated cards.

See [database](docs/DATABASE.md), [deployment](docs/DEPLOYMENT.md) and [credits](THIRD_PARTY_NOTICES.md).

# 📡 DevRadar 1.0

[简体中文](README.md) · **English**

DevRadar sends a daily selection of open-source projects to your private Telegram chat. It combines GitHub Trending’s daily and weekly lists, checks each repository against the GitHub REST API, and highlights what you can learn or build with it.

**The bot writes its analysis in Simplified Chinese.** You can also send a public repository link to get an individual report.

## Try it offline

You need Python 3.12 and SQLite 3.35 or later. The mock uses 15 sample repositories and requires no API keys, database setup, or network access after installation.

~~~sh
git clone https://github.com/olivialla/DevRadar.git
cd DevRadar
~~~

Create a virtual environment using the commands for your platform.

**Windows PowerShell**

~~~powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
~~~

**Linux or macOS**

~~~sh
python3.12 -m venv .venv
source .venv/bin/activate
~~~

Install the dependencies, print a sample digest, and run the tests.

~~~sh
python -m pip install -r requirements.txt
python main.py --mock
python -m pytest -q
~~~

## Connect your bot

Copy [`.env.example`](.env.example) to `.env` in the project root. Use `Copy-Item .env.example .env` in PowerShell or `cp .env.example .env` in a Unix shell. Keep credentials, logs, and database files out of version control.

| Variable | What to set |
|---|---|
| `TELEGRAM_BOT_TOKEN` | Get a token from [BotFather](https://t.me/BotFather). Required for live polling. |
| `GITHUB_TOKEN` | Optional. A token with read access to public repositories is sufficient. |
| `AI_API_KEY` | Your model provider’s API key. |
| `AI_BASE_URL` | The provider’s HTTPS base URL, including any version prefix such as `/v1`. DevRadar appends `/chat/completions`. |
| `AI_MODEL` | An exact model ID available to your account at that endpoint. |

Set all three AI variables to enable analysis. DevRadar sends public repository metadata and a cleaned README excerpt to your chosen provider. If analysis is unavailable, the card shows the original repository description and omits the AI-based rating.

### Choose a run mode

| Command | Behavior |
|---|---|
| `python main.py --mock` | Print an offline sample digest. |
| `python main.py --preview` | Print HTML using live GitHub data. Skips database history and Telegram delivery. Configured AI calls may incur charges. |
| `python main.py --init-db` | Create or migrate the SQLite database and exit. |
| `python main.py --backup` | Back up the existing database and exit. |
| `python main.py` | Apply migrations, start Telegram long polling, and schedule the digest. A late start can trigger same-day delivery. |

Run **one polling process per bot token**. If the bot is already running on a server, use `--mock` or `--preview` for local development.

## Use DevRadar in Telegram

Open a private chat with your bot and send `/start`. To try an individual analysis, send `/analyze fastapi/fastapi` or paste `https://github.com/fastapi/fastapi`.

| Command or button | Action |
|---|---|
| `/start` | Subscribe to daily delivery. |
| `/stop` | Pause your subscription. |
| `/daily` | Read today’s saved digest, if ready. This does not trigger a new AI request. |
| `/analyze owner/repo` | Analyze a public GitHub repository. A bare `owner/repo` also works. |
| `/history` | Browse past digests by date. |
| `/favorites` | Open your saved projects. Use the star button on a card to save or remove it. |
| `/help` | Show the quick menu and command guide. |
| **详细分析** (Full analysis) | Open the saved report for the selected project without another model call. |

## How the digest works

By default, DevRadar prepares the digest at **07:30** and sends it at **08:00** in `Asia/Shanghai`. Adjust `FETCH_TIME`, `PUSH_TIME`, and `TIMEZONE` in `.env`.

1. Merge both Trending lists by repository name. Skip archived repositories and projects successfully delivered in the previous seven days.
2. Select up to 15 candidates for analysis. Python computes the final score from innovation (25%), learning value (25%), practical value (20%), star growth (20%), and maintenance activity (10%). The weights live in [config.py](config.py).
3. Send one message with page controls for up to 10 projects (`DAILY_PROJECT_LIMIT=10`). Fewer cards may be available after filtering or API limits.
4. Retry missing analyses in the background. Repairs preserve the project order so earlier detail buttons still work. Read the updated cards with `/daily`. Repairs do not resend the digest.

Check technical claims against the original repository before relying on them.

## Hosting and backups

DevRadar runs as a single Python process with SQLite, SQLAlchemy, aiosqlite, and Alembic. It needs no public webhook, browser, or local model. Keep `DB_PATH` (default `data/devradar.db`) on persistent storage. The scheduler retains three daily backups by default. Copy backups off the server before reinstalling.

For a maintenance day, place an empty `no-push-YYYY-MM-DD.flag` file next to `main.py` before startup, using the date in the configured time zone. Automatic delivery is skipped for that date. Manual commands can still send replies.

## Documentation and credits

The following guides are in Chinese.

[Architecture](docs/ARCHITECTURE.md) · [Database and ER diagram](docs/DATABASE.md) · [Wispbyte deployment](docs/DEPLOYMENT.md) · [Development and testing](docs/DEVELOPMENT.md) · [Roadmap](docs/ROADMAP.md) · [File tree](docs/TREE.md)

DevRadar adapts parts of [Horizon](https://github.com/Thysrael/Horizon). See the [reuse notes](docs/HORIZON.md), [MIT license](LICENSE), and [third-party notices](THIRD_PARTY_NOTICES.md).

# V1.0 源码目录

运行时自动创建 data/ 和 logs/，不纳入版本控制。

~~~text
DevRadar/
├── .env.example
├── .gitignore
├── LICENSE
├── README.en.md
├── README.md
├── THIRD_PARTY_NOTICES.md
├── ai/
│   ├── __init__.py
│   ├── analyzer.py
│   └── prompts.py
├── alembic.ini
├── bot/
│   ├── __init__.py
│   ├── handlers.py
│   ├── keyboards.py
│   └── sender.py
├── config.py
├── database/
│   ├── __init__.py
│   ├── backup.py
│   ├── connection.py
│   ├── migrations/
│   │   ├── env.py
│   │   ├── script.py.mako
│   │   └── versions/
│   │       ├── 0001_initial.py
│   │       └── 0002_favorites.py
│   ├── models.py
│   └── repository.py
├── demo.py
├── docs/
│   ├── ARCHITECTURE.md
│   ├── DATABASE.md
│   ├── DEPLOYMENT.md
│   ├── DEVELOPMENT.md
│   ├── HORIZON.md
│   ├── ROADMAP.md
│   └── TREE.md
├── main.py
├── requirements.txt
├── scheduler/
│   ├── __init__.py
│   └── tasks.py
├── schema.sql
├── scrapers/
│   ├── __init__.py
│   ├── github.py
│   └── trending.py
├── services/
│   ├── __init__.py
│   ├── daily_report.py
│   ├── formatter.py
│   └── ranking.py
├── tests/
│   ├── __init__.py
│   ├── profile_mock.py
│   ├── test_bot.py
│   ├── test_core.py
│   ├── test_dots.py
│   └── test_sqlite.py
└── utils/
    ├── __init__.py
    ├── helpers.py
    └── logger.py
~~~

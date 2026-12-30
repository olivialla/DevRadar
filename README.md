# 📡 DevRadar 1.0

[English](README.en.md) · [源码导读](docs/ARCHITECTURE.md) · [数据库与 ER 图](docs/DATABASE.md) · [部署](docs/DEPLOYMENT.md) · [开发与测试](docs/DEVELOPMENT.md)

每天从 GitHub 日榜和周榜挑选技术项目，生成中文 Telegram 私聊日报。Python 3.12 单进程运行，使用 SQLite 3.35+、SQLAlchemy 2.0、aiosqlite 和 Alembic。无需浏览器、Webhook 或本地模型。

## 先跑一个离线示例

在解压目录打开 PowerShell。已创建环境时可跳过第一行。若系统未提供 py，请使用本机 Python 3.12 可执行文件。

~~~powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python main.py --mock
python -m pytest -q
~~~

Linux 用 `python3.12 -m venv .venv` 和 `source .venv/bin/activate`。无法激活时直接使用虚拟环境中的 Python。

| 入口 | 数据及影响 |
|---|---|
| python main.py --mock | 内置 15 个教学样本，完全离线，无需数据库或密钥 |
| python main.py --preview | 读真实 GitHub，有 AI 配置时会消耗额度。只打印 HTML，独立于数据库，不做历史过滤 |
| python main.py --init-db | 创建或升级 SQLite 文件，完成后退出 |
| python main.py --backup | 在线备份现有数据库，完成后退出 |
| python main.py | 自动迁移 SQLite，启动长轮询，可能立即补发当日日报 |

## 配置正式运行

1. 将 .env.example 复制为 .env，默认使用 [data/devradar.db](docs/DATABASE.md)，无需数据库账号。不要提交 .env、私钥或数据库导出。
2. 填入 BotFather 提供的 TELEGRAM_BOT_TOKEN。GITHUB_TOKEN 可选，建议使用仅允许读取公开数据的凭据。
3. 智能分析需同时填写 AI_API_KEY、AI_BASE_URL（HTTPS，包含服务所需的 /v1 等前缀）和 AI_MODEL。程序追加 /chat/completions。缺少配置或分析失败时显示仓库原始描述。配好 AI 后，公开仓库资料会发给你选定的服务。
4. 可先运行 `python main.py --init-db` 检查文件权限。正式运行 `python main.py`。同一 Token 只启动一个实例。

程序每天首次调度时在 data/backups 保存一份本机快照，默认保留最近三份。请定期下载至服务器以外，并在切换镜像或重装之前备份。

日报会自动重试缺失的 AI 分析，保留原项目顺序和旧消息的详情按钮。修复后用 /daily 查看更新，不重复推送。参阅[静默维护说明](docs/DEPLOYMENT.md)。

## 与机器人交互

| 输入 | 行为 |
|---|---|
| /start、/stop | 开启、暂停每日订阅 |
| /daily | 查看当天已生成的快照，没有快照时提示等待 |
| /analyze owner/repo | 查询公开仓库，也可直接发 owner/repo 或 https://github.com/owner/repo |
| /history | 按日期浏览历史日报 |
| /favorites | 查看个人收藏，打开卡片可取消收藏 |
| /help | 打开快捷菜单和使用说明 |
| 详细分析 | 读取当日报告中的完整项目分析，不再调用模型 |

默认上海时间 07:30 准备，08:00 推送一条可翻页的日报，最多展示 10 个项目（`DAILY_PROJECT_LIMIT=10`）。项目可能因七天去重、归档或接口限制而减少。模型结论请对照原仓库核实。

[Horizon 复用说明](docs/HORIZON.md) · [MIT](LICENSE) · [第三方声明](THIRD_PARTY_NOTICES.md) · [路线图](docs/ROADMAP.md) · [文件清单](docs/TREE.md)

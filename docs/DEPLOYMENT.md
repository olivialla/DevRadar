# Wispbyte · SQLite 版

已有实例升级前先备份 SQLite，在 .env 设置 DAILY_PROJECT_LIMIT=10 和 MAX_AI_CANDIDATES=15。启动时 Alembic 迁移到 0002 并新增收藏表。已生成的日报按原数量展示，下一份新日报使用新上限。发送 /help 可打开快捷菜单。

## 先检查运行环境

在控制面板 General → Settings → Change technology 中查看 Python 选项。切换会重装实例，可能删除文件，先下载已有项目、数据库快照和需要保留的配置。启动页 Node.js 镜像列表只能切换 Node.js 版本。切换前无法确认目标 Python 小版本。

选择 Python 3.12 运行环境后确认 Python 内置的 SQLite 至少为 3.35。使用持久化本地文件系统，允许创建数据库、WAL 和共享内存文件。确认实例可以通过 HTTPS 访问 Telegram、GitHub 和所选 AI 服务。无需开数据库端口，也无需购买托管数据库。

## 安装

1. 将源码包解压后，把 DevRadar 目录内的文件放入启动目录，保证 main.py、requirements.txt、alembic.ini、database/ 同级。面板无法解压时在本地解压后用 SFTP 上传。不要覆盖已有的 data/ 和 .env。
2. 在 Python 环境使用平台的依赖安装功能读取 requirements.txt。有终端时可用以下命令进行验证。正在运行的应用控制台不一定支持 Shell 命令。
~~~sh
python --version
python -c "import sqlite3; print(sqlite3.sqlite_version)"
python -m pip install --no-cache-dir -r requirements.txt
python -m pip check
python main.py --init-db
python main.py --mock
~~~
3. 在 Configuration → Environment 创建 /.env，参照 .env.example 填写 TELEGRAM_BOT_TOKEN。智能分析还需 AI_API_KEY、AI_MODEL 和 HTTPS AI_BASE_URL，程序会追加 /chat/completions。GITHUB_TOKEN 可选。DB_PATH 默认 data/devradar.db，BACKUP_KEEP 默认 3。无需填写数据库登录信息。
4. Python 入口设为 main.py，启动命令为 python main.py。没有终端也可由正式入口自动创建目录、建库并执行 Alembic 升级。只运行一个进程。实际启动可能立即补发当日日报，仅在允许真实推送时启动。
5. 验收时确认 data/devradar.db 存在，使用 /start 订阅，重启实例确认订阅仍然有效，并用 /daily 检查快照。观察完整日报周期的内存、磁盘、CPU 和日志。资源紧张时将 AI_CONCURRENCY 降为 1 并减少 MAX_AI_CANDIDATES。

## 数据保护

每日首次调度会在 data/backups 生成在线备份。重装、升级或切换镜像前，使用 python main.py --backup 并下载快照到服务器以外。若没有命令行，下载最近一次快照，并核对时间。只有在 Bot 已停止的情况下才可直接复制整套数据库文件。恢复步骤见 [数据库教程](DATABASE.md)。

## 排障

| 现象 | 处理 |
|---|---|
| 仍然尝试运行 index.js | 检查实例技术类型和 Python 入口 |
| 无法打开数据库 | 检查 DB_PATH、父目录写权限以及可用空间 |
| database is locked | 检查是否重复启动、是否有其他工具长期占用写事务，以及磁盘文件锁支持 |
| WAL 初始化失败 | 确认使用可持久化的本地目录，避免不支持文件锁的挂载 |
| 文件在重启后消失 | 暂停正式使用，向平台确认持久化路径，恢复异地备份 |
| 没有项目 | 检查限流、榜单结构、排除列表、去重周期及时间配置 |
| 只有基础介绍 | 核对模型、额度和 API 路径。已保存的日报不会自动改写 |
| 409 或收不到消息 | 检查是否重复轮询、Token 和私聊权限 |

同机备份无法防止整台实例被删除。请遵守面板提示的免费实例登录和保留要求。

### 降级日报修复与静默维护

当日报包含基础介绍时，系统保留项目顺序和详情按钮，按仓库补齐缺少的分析并重算分数。新日报首次等待约 20 分钟，第二次等待约 1 小时，每份日报最多自动修复两轮。旧版降级日报首次重新加载时立即尝试。订阅和投递记录独立保存。手动 /daily 只读取已提交的快照。

维护当天在 main.py 同目录放置空文件 no-push-YYYY-MM-DD.flag，使用配置时区的实际日期。重启后该日期只生成和修复日报，跳过自动推送。手动命令仍能回复。次日标记自动失效，不必删除。离线测试使用 python -m pytest，测试库和 Telegram 均隔离。

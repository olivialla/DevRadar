# SQLite 使用与表设计

## 建库和连接

Python 3.12 需要包含 SQLite 3.35 或更高版本，用于 RETURNING。可以用以下命令检查。所有命令从项目根目录执行。

~~~sh
python -c "import sqlite3; print(sqlite3.sqlite_version)"
python main.py --init-db
python -m alembic current
python -m alembic check
~~~

正式启动也会在开始轮询前执行升级，无需数据库服务、端口或密码。DB_PATH 默认为 data/devradar.db，相对路径从项目根目录解析。父目录自动创建。仅使用允许创建和锁定文件的持久化本地磁盘。已有其他数据库的数据不会自动导入。

需要手动建库时，可以在全新的空 SQLite 文件中执行根目录 schema.sql，脚本包含版本记录。两种方式任选其一。更新已存在的数据库用 Alembic，升级前做备份。

## 并发与事务

应用最多使用两个 aiosqlite 池连接。WAL 允许读写并行，写入仍然串行。每个连接启用外键检查、FULL 同步和 5000 毫秒锁等待。启动连接最多尝试三次，避免重放业务写入。session.begin() 自动提交或回滚。HTTP 请求期间不持有事务。

仓库和用户用 ON CONFLICT 更新，RETURNING 返回新旧记录的真实主键。领取推送使用带订阅条件的单条写入语句，用户、日期和槽位组成唯一键。完成投递时仅更新 sending 状态，记录成功历史和状态更新共用事务。

## 备份与恢复

- 每天第一次调度时，程序在数据库同级 backups 目录写入数据库名加日期的快照，默认保留最近三份。BACKUP_KEEP=0 关闭自动备份。手动执行 python main.py --backup 会更新当天快照。
- 备份使用 SQLite 在线接口读取包含 WAL 的已提交状态，校验后替换目标。请给数据库、日志、临时快照和保留的备份留足空间。备份包含 Telegram 用户标识，限制访问并定期下载到安全位置。
- 恢复前停止 Bot，把原数据库和可能存在的 -wal、-shm 文件一起移到单独的安全目录。将选定快照复制成 DB_PATH 对应的文件。不要混用不同时刻的 WAL 文件。执行 python main.py --init-db 和 python -m alembic check，通过后再启动。恢复旧快照可能丢失最近订阅和投递历史，先核对当天发送状态。

## ER 图

~~~mermaid
erDiagram
 USERS ||--o{ DELIVERIES : receives
 USERS ||--o{ PUSH_HISTORY : reads
 REPOSITORIES ||--o{ PUSH_HISTORY : appears
 REPOSITORIES ||--o{ ANALYSIS_CACHE : has
 REPOSITORIES ||--o{ FAVORITES : saved
 DAILY_REPORTS ||--o{ FAVORITES : contains
 DAILY_REPORTS ||--o{ DELIVERIES : schedules
 DAILY_REPORTS ||--o{ PUSH_HISTORY : records
~~~

## 字段与索引

七张业务表使用 SQLite INTEGER 主键 id，自动分配行号。alembic_version 记录迁移版本。时间戳由应用写入无时区 UTC DATETIME，report_date 为业务时区 DATE。完整类型、可空约束和外键见 [schema.sql](../schema.sql)。

| 表 | 字段含义 | 约束和访问方式 |
|---|---|---|
| users | telegram_id 和 chat_id 为 BIGINT，subscribed 为订阅开关，created_at、updated_at 为创建和变更时间 | telegram_id 唯一，(subscribed,id) 支持订阅分页 |
| repositories | full_name 为小写仓库名，url 为官方地址，description、language、stars、forks 允许缺失，updated_at 为记录更新时间 | full_name 唯一，避免大小写重复 |
| analysis_cache | repository_id 指向仓库，analysis_json 保存已校验分析，model 为模型名，created_at、expires_at 控制有效期 | (repository_id,model) 唯一，expires_at 索引加速清理 |
| daily_reports | report_date 为本地日期，report_json 含排名、元数据及分析快照，created_at 为生成时间 | 日期唯一，支持快速按日查询 |
| favorites | telegram_id 标识收藏人，repository_id、report_date 和 slot 定位原卡片 | 每人每仓库唯一，按用户和 id 倒序分页 |
| deliveries | user_id、report_date 为外键，slot 为消息序号，0 代表可翻页日报（旧版总览），status 为 sending、sent、failed、blocked、limited 或 invalid，updated_at 为最后变更时间 | (user_id,report_date,slot) 唯一，防止重复自动领取 |
| push_history | user_id、repository_id、report_date 为外键，push_status 为 sent，pushed_at 为成功时间 | (user_id,report_date,repository_id) 唯一，(report_date,repository_id) 复合索引支持历史筛选 |

报表 JSON 保留生成时的内容，即使仓库记录更新也不改旧日报。日常排障可按 report_date 和 status 分组计数，重点核查长时间处于 sending 的记录。

# 开发练习与验收

建议先读 demo.py 和 services/daily_report.py，再跟踪 scheduler/tasks.py → bot/sender.py → database/repository.py。职责边界是用普通字典传递资料，网络、数据库和格式化各自独立。

## 测试

~~~sh
python main.py --mock
python -m pytest -q
python -m pip install psutil ruff
python -m tests.profile_mock
ruff check --isolated --select I,F,E4,E7,E9 main.py config.py demo.py ai bot database scheduler scrapers services tests utils
~~~

所有测试均可离线运行。MockTransport 和模拟 Bot 隔离外部调用，pytest 的 tmp_path 为每个数据库测试创建独立文件，不会访问正式订阅数据。请保留示例中的默认候选上限、去重天数、排除列表和推荐条数以复现实验。

数据库练习建议先读 tests/test_sqlite.py。试着让 12 个协程同时领取同一条推送，再观察唯一约束如何保证只有一次写入成功。另一个用例通过关闭连接池并重新连接，验证数据在重启后仍可读取。tests/profile_mock.py 只测离线 Python 进程内存。

## 如何扩展

- 新增筛选规则时先在 config.py 定义，再在 Radar.generate 截取候选之前应用。为被过滤与保留的项目各写一个测试。
- 修改评分时只动 services/ranking.py 和 WEIGHTS。可试着改变半衰期，观察相同热度时两个仓库的排序。
- 新增 AI 字段需同步修改 prompts、校验器、demo、展示和测试，考虑已有三天缓存与历史快照兼容。
- 改表先修改 models.py，在开发库执行 `python -m alembic revision --autogenerate -m change_name`。逐行复核 upgrade 和 downgrade，同步 schema.sql，在空库和已有数据副本测试后再发布。

## V1 SQLite 验收记录

Windows、Python 3.12.14、SQLite 3.53.1。33 项离线测试通过，覆盖自动迁移、回退重建、独立 SQL 初始化、连接参数、外键、并发领取、重复回执、重启去重、事务回滚、缓存清理与在线备份恢复。还包括移动端卡片、降级日报修复和静默模式测试。离线测试不会访问真实服务。

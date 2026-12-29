# 从 Horizon 到 DevRadar

审阅基线为 [Horizon d90bdd6](https://github.com/Thysrael/Horizon/tree/d90bdd6f7ab5be3619d661e1e4c64fc903191637)。README 介绍多来源、多语言新闻摘要，src/main.py 是入口。原始 MIT 全文保存在根目录 LICENSE。

| 上游位置 | 实际处理 |
|---|---|
| src/scrapers/github.py 中的 _fetch_trending | 直接改写 article.Box-row、h2 a、描述、语言、Stars 和周期增量提取。用规范仓库名合并两榜，增加 forks、缺失值处理和 REST 补全 |
| src/ai/analyzer.py | 借鉴 Semaphore、有限重试和单条隔离。重新实现 httpx 客户端与严格字段校验，移除多供应商 SDK |
| src/processing/filtering.py | 上游按分数、分类配额与总量选稿。本项目按历史成功投递去重，按规模修正热度后计算五维分数 |
| src/services/publisher.py | 上游发布本地化摘要到页面等渠道。这里重新实现 Telegram 私聊订阅、消息按钮、快照和重启续发 |
| src/scrapers/telegram.py | 上游用于采集，未作为机器人发送端复用 |

不打包上游完整源码、站点、其他新闻源或发布渠道。数据库、调度、Bot 和测试在本项目内独立实现。

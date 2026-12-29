"""只从 --mock 和测试导入，不访问网络。"""

from ai.analyzer import Analyzer
from scrapers.github import GitHub


class DemoGitHub(GitHub):
    async def fetch(self, path: str, raw=False):
        if path.startswith("/trending"):
            return "".join(
                f'<article class="Box-row"><h2><a href="/example/demo{i}">模拟</a></h2><span class="d-inline-block float-sm-right">{i + 1} stars today</span></article>'
                for i in range(15)
            )
        if raw:
            return "# 模拟项目\n" * 400
        if path.endswith("/contents"):
            return [{"name": "main.py"}]
        return dict(
            private=False,
            archived=False,
            language="Python",
            description="教学模拟仓库",
            stargazers_count=120,
        )


class DemoAI(Analyzer):
    async def analyze(self, row: dict) -> dict:
        return dict(
            summary="模拟的异步采集示例",
            problem="减少等待",
            tech_stack=["Python"],
            technical_principle="协程调度",
            use_cases=["教学"],
            learning_value="理解并发上限",
            difficulty=2,
            development_ideas=["添加缓存"],
            innovation_score=6,
            learning_score=8,
            practical_score=7,
            recommendation="适合练习",
        )

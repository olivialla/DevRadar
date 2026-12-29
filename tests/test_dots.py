import asyncio
import json

import httpx
import pytest

from ai.analyzer import DOTS_BASE, DOTS_MODEL, DOTS_ROOT, Analyzer, endpoint
from demo import DemoAI


@pytest.mark.parametrize(
    "base", [DOTS_ROOT, DOTS_BASE + "/", DOTS_BASE + "/chat/completions"]
)
def test_dots_headers(base):
    assert endpoint(base, "example") == (
        DOTS_BASE + "/chat/completions",
        {"api-key": "example"},
    )


def test_bearer_compatible():
    host = DOTS_ROOT + ".example.org/v1"
    assert endpoint(host, "example") == (
        host + "/chat/completions",
        {"Authorization": "Bearer example"},
    )


@pytest.mark.parametrize("code", [200, 302, 401, 429])
def test_dots_response(code, monkeypatch):
    monkeypatch.setattr("ai.analyzer.MODEL", DOTS_MODEL)
    monkeypatch.setenv("AI_API_KEY", "mock-only")
    monkeypatch.setenv("AI_BASE_URL", DOTS_BASE)

    async def run():
        valid = await DemoAI(None).analyze({})
        calls = []

        def route(req):
            calls.append(req.url)
            assert (
                req.headers["api-key"] == "mock-only"
                and "authorization" not in req.headers
            )
            assert json.loads(req.content)["model"] == DOTS_MODEL
            return httpx.Response(
                code,
                headers={"Location": "https://example.invalid/redirect"},
                json={"choices": [{"message": {"content": json.dumps(valid)}}]},
            )

        async with httpx.AsyncClient(
            transport=httpx.MockTransport(route), follow_redirects=True
        ) as client:
            result = await Analyzer(client).analyze({"description": "demo"})
            assert result == (valid if code == 200 else None)
            assert calls == [DOTS_BASE + "/chat/completions"]

    asyncio.run(run())

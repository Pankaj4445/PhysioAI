import httpx
import pytest

from app.ai.providers import clients
from app.core.config import Settings


@pytest.mark.asyncio
async def test_ollama_stream_with_blank_api_key(monkeypatch):
    config = Settings(ai_provider="ollama", ai_model="qwen2.5:3b", ai_api_key="")
    monkeypatch.setattr(clients, "settings", lambda: config)

    def respond(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v1/chat/completions"
        assert "authorization" not in request.headers
        return httpx.Response(
            200,
            text='data: {"choices":[{"delta":{"content":"OK"}}]}\n\ndata: [DONE]\n\n',
        )

    async_client = httpx.AsyncClient
    monkeypatch.setattr(
        clients.httpx,
        "AsyncClient",
        lambda **kwargs: async_client(transport=httpx.MockTransport(respond), **kwargs),
    )
    assert (
        await clients.llm().complete("Keep it short.", [{"role": "user", "content": "Reply OK"}])
        == "OK"
    )

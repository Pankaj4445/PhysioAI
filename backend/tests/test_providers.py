import json

import httpx
import pytest

from app.ai.providers import clients
from app.ai.rag import engine
from app.core.config import Settings


@pytest.mark.asyncio
@pytest.mark.parametrize("key", ["", "unused-hosted-provider-key"])
async def test_ollama_stream_omits_hosted_credentials(monkeypatch, key):
    config = Settings(ai_provider="ollama", ai_model="qwen2.5:3b", ai_api_key=key)
    monkeypatch.setattr(clients, "settings", lambda: config)

    def respond(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/chat"
        assert json.loads(request.content)["options"] == {"num_thread": 4, "num_predict": 256}
        assert "authorization" not in request.headers
        return httpx.Response(
            200,
            text='{"message":{"content":"OK"},"done":false}\n{"done":true}\n',
        )

    async_client = httpx.AsyncClient
    monkeypatch.setattr(
        clients.httpx,
        "AsyncClient",
        lambda **kwargs: async_client(transport=httpx.MockTransport(respond), **kwargs),
    )
    assert (
        await clients.llm().complete("PLAN_DRAFT", [{"role": "user", "content": "Reply OK"}])
        == "OK"
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("provider", ["openai", "gemini", "anthropic"])
@pytest.mark.parametrize("key", ["", "   ", "invalid key"])
async def test_hosted_providers_reject_invalid_keys_before_connecting(monkeypatch, provider, key):
    config = Settings(ai_provider=provider, ai_api_key=key)
    monkeypatch.setattr(clients, "settings", lambda: config)

    def unexpected_client(**kwargs):
        pytest.fail("Invalid credentials should be rejected before opening an HTTP client")

    monkeypatch.setattr(clients.httpx, "AsyncClient", unexpected_client)
    with pytest.raises(ValueError, match="valid AI_API_KEY"):
        await clients.llm().complete("Keep it short.", [{"role": "user", "content": "Reply OK"}])


@pytest.mark.asyncio
async def test_ollama_reranking_uses_local_relevance_without_model_call(monkeypatch):
    monkeypatch.setattr(engine, "settings", lambda: Settings(ai_provider="ollama"))

    def unexpected_model():
        pytest.fail("Ollama should be reserved for the final response")

    monkeypatch.setattr(engine, "llm", unexpected_model)
    rows = [{"body": "elbow movement"}, {"body": "knee extension"}]
    assert await engine.HybridRetriever.rerank("knee extension", rows) == rows[::-1]

import httpx
import pytest

from app.ai.providers import clients
from app.core.config import Settings


@pytest.mark.asyncio
@pytest.mark.parametrize("key", ["", "unused-hosted-provider-key"])
async def test_ollama_stream_omits_hosted_credentials(monkeypatch, key):
    config = Settings(ai_provider="ollama", ai_model="qwen2.5:3b", ai_api_key=key)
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

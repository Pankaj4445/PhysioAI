import hashlib
import json
import math
import re
from abc import ABC, abstractmethod
from collections.abc import AsyncIterator

import httpx

from app.core.config import settings

DIMENSIONS = 384
Turn = dict[str, str]


class BaseLLMProvider(ABC):
    @abstractmethod
    def stream(self, system: str, messages: list[Turn]) -> AsyncIterator[str]: ...

    async def complete(self, system: str, messages: list[Turn]) -> str:
        return "".join([part async for part in self.stream(system, messages)])


class BaseEmbeddingProvider(ABC):
    @abstractmethod
    async def embed(self, texts: list[str]) -> list[list[float]]: ...


class MockProvider(BaseLLMProvider, BaseEmbeddingProvider):
    async def embed(self, texts: list[str]) -> list[list[float]]:
        vectors = []
        for text in texts:
            vector = [0.0] * DIMENSIONS
            for word in re.findall(r"\w+", text.casefold()):
                index = int.from_bytes(hashlib.blake2s(word.encode(), digest_size=4).digest())
                vector[index % DIMENSIONS] += 1 if index & 512 else -1
            norm = math.sqrt(sum(value * value for value in vector))
            vectors.append([value / norm for value in vector] if norm else vector)
        return vectors

    async def stream(self, system: str, messages: list[Turn]) -> AsyncIterator[str]:
        if "PLAN_DRAFT" in system:
            yield (
                "Review the reported symptoms and confirm the assessment before prescribing. "
                "Set a measurable functional goal, document baseline pain and mobility, and "
                "review the retrieved sources and any precautions with the patient."
            )
        else:
            yield "Review the guidance and any assigned exercises in your treatment plan. "
            yield "Ask your physiotherapist before changing the prescribed exercises, especially if symptoms worsen."


class OpenAIEmbedding(BaseEmbeddingProvider):
    async def embed(self, texts: list[str]) -> list[list[float]]:
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.post(
                "https://api.openai.com/v1/embeddings",
                headers={"Authorization": f"Bearer {settings().embedding_api_key}"},
                json={"input": texts, "model": "text-embedding-3-small", "dimensions": DIMENSIONS},
            )
            response.raise_for_status()
            return [
                row["embedding"]
                for row in sorted(response.json()["data"], key=lambda item: item["index"])
            ]


class OllamaModel(BaseLLMProvider):
    async def stream(self, system: str, messages: list[Turn]) -> AsyncIterator[str]:
        config = settings()
        payload = {
            "model": config.ai_model,
            "messages": [{"role": "system", "content": system}, *messages],
            "options": {
                "num_thread": config.ollama_num_thread,
                "num_predict": 256 if "PLAN_DRAFT" in system else 384,
            },
            "stream": True,
        }
        timeout = httpx.Timeout(config.ollama_timeout_seconds, connect=5)
        async with httpx.AsyncClient(timeout=timeout) as client:
            async with client.stream(
                "POST", f"{config.ollama_url.rstrip('/')}/api/chat", json=payload
            ) as response:
                response.raise_for_status()
                async for line in response.aiter_lines():
                    if not line:
                        continue
                    event = json.loads(line)
                    if event.get("error"):
                        raise ValueError("Ollama reported a generation error")
                    if part := event.get("message", {}).get("content"):
                        yield part
                    if event.get("done"):
                        return
                raise ValueError("Ollama stream ended before completion")


class HTTPModel(BaseLLMProvider):
    async def stream(self, system: str, messages: list[Turn]) -> AsyncIterator[str]:
        config = settings()
        key, model = config.ai_api_key.strip(), config.ai_model
        if not key or not all(33 <= ord(character) <= 126 for character in key):
            raise ValueError("A valid AI_API_KEY is required for the selected hosted AI provider")
        headers = {"Authorization": f"Bearer {key}"}
        if config.ai_provider == "anthropic":
            endpoint = "https://api.anthropic.com/v1/messages"
            headers = {"x-api-key": key, "anthropic-version": "2023-06-01"}
            payload = {
                "model": model,
                "system": system,
                "messages": messages,
                "max_tokens": 1200,
                "stream": True,
            }
        else:
            endpoint = {
                "openai": "https://api.openai.com/v1",
                "gemini": "https://generativelanguage.googleapis.com/v1beta/openai",
            }[config.ai_provider] + "/chat/completions"
            payload = {
                "model": model,
                "messages": [{"role": "system", "content": system}, *messages],
                "max_tokens": 1200,
                "stream": True,
            }
        async with httpx.AsyncClient(timeout=40) as client:
            async with client.stream("POST", endpoint, headers=headers, json=payload) as response:
                response.raise_for_status()
                async for line in response.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        break
                    event = json.loads(data)
                    if config.ai_provider == "anthropic":
                        if event.get("type") == "error":
                            raise ValueError("Model provider reported a stream error")
                        part = event.get("delta", {}).get("text")
                    else:
                        choices = event.get("choices", [])
                        part = choices[0].get("delta", {}).get("content") if choices else None
                    if part:
                        yield part


def llm() -> BaseLLMProvider:
    provider = settings().ai_provider
    if provider == "mock":
        return MockProvider()
    if provider == "ollama":
        return OllamaModel()
    return HTTPModel()


def generation_timeout() -> int:
    config = settings()
    return config.ollama_timeout_seconds if config.ai_provider == "ollama" else 60


def embedding() -> BaseEmbeddingProvider:
    return MockProvider() if settings().embedding_provider == "mock" else OpenAIEmbedding()

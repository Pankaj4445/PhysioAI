import asyncio
from abc import ABC, abstractmethod
from pathlib import Path

import httpx

from app.core.config import settings


class BaseVideoGenerator(ABC):
    @abstractmethod
    async def generate(self, prompt: str, destination: Path) -> dict: ...


class FallbackMockVideoGenerator(BaseVideoGenerator):
    async def generate(self, prompt: str, destination: Path) -> dict:
        import shutil

        from anyio import to_thread

        await to_thread.run_sync(shutil.copyfile, Path(__file__).with_name("demo.mp4"), destination)
        return {
            "mode": "demo",
            "duration_seconds": 8,
            "description": "Sample seated knee extension. Follow the written instructions for your prescribed exercise.",
            "keyframes": [
                {"second": 0, "phase": "setup"},
                {"second": 1, "phase": "extension"},
                {"second": 4, "phase": "return"},
            ],
        }


class ReplicateVideoGenerator(BaseVideoGenerator):
    async def generate(self, prompt: str, destination: Path) -> dict:
        config = settings()
        async with httpx.AsyncClient(timeout=40) as client:
            response = await client.post(
                "https://api.replicate.com/v1/predictions",
                headers={"Authorization": f"Bearer {config.replicate_api_key}"},
                json={"version": config.replicate_model_version, "input": {"prompt": prompt}},
            )
            response.raise_for_status()
            prediction = response.json()
            for _ in range(60):
                if prediction["status"] in ("succeeded", "failed", "canceled"):
                    break
                await asyncio.sleep(5)
                response = await client.get(
                    f"https://api.replicate.com/v1/predictions/{prediction['id']}",
                    headers={"Authorization": f"Bearer {config.replicate_api_key}"},
                )
                response.raise_for_status()
                prediction = response.json()
            if prediction["status"] != "succeeded":
                raise ValueError("Video generation did not succeed")
            output = prediction["output"]
            url = httpx.URL(output[0] if isinstance(output, list) else output)
            if url.scheme != "https" or url.host not in (
                "replicate.delivery",
                "pbxt.replicate.delivery",
            ):
                raise ValueError("Unexpected video delivery host")
            async with client.stream("GET", url) as media:
                media.raise_for_status()
                if not media.headers.get("content-type", "").startswith(
                    ("video/mp4", "application/octet-stream")
                ):
                    raise ValueError("Video provider did not return an MP4-compatible response")
                from anyio import open_file

                size = 0
                async with await open_file(destination, "wb") as file:
                    async for chunk in media.aiter_bytes():
                        size += len(chunk)
                        if size > 80_000_000:
                            raise ValueError("Video exceeds 80 MB")
                        await file.write(chunk)
        return {
            "mode": "generated",
            "description": "AI-generated illustration. Follow the prescribed written instructions.",
        }


def video_provider() -> BaseVideoGenerator:
    config = settings()
    if config.replicate_api_key and config.replicate_model_version:
        return ReplicateVideoGenerator()
    return FallbackMockVideoGenerator()

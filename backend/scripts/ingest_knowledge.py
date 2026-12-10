import argparse
import asyncio
import json
from abc import ABC, abstractmethod
from dataclasses import asdict
from io import BytesIO
from pathlib import Path
from urllib.parse import urlparse

import httpx
from anyio import to_thread
from bs4 import BeautifulSoup
from pypdf import PdfReader

from app.ai.rag.engine import Document, Ingestor
from app.db.session import engine, sessions

CATEGORIES = ("regulation", "symptom", "exercise", "course_material")
MAX_DOCUMENT_BYTES = 20_000_000
SEEDS = Path(__file__).resolve().parents[1] / "data" / "seed_knowledge"


class BaseDocumentLoader(ABC):
    @abstractmethod
    async def load(self, source: str, category: str, region: str | None) -> list[Document]: ...


def extract_pdf(data: bytes) -> str:
    return "\n\n".join(page.extract_text() or "" for page in PdfReader(BytesIO(data)).pages)


class LocalLoader(BaseDocumentLoader):
    async def load(self, source: str, category: str, region: str | None) -> list[Document]:
        path = Path(source)
        if path.stat().st_size > MAX_DOCUMENT_BYTES:
            raise ValueError("Document exceeds 20 MB")
        if path.suffix.lower() == ".pdf":
            body = await to_thread.run_sync(lambda: extract_pdf(path.read_bytes()))
        else:
            body = await to_thread.run_sync(path.read_text, "utf-8")
        if path.suffix.lower() == ".json":
            rows = json.loads(body)
            if not isinstance(rows, list):
                raise ValueError("JSON datasets must contain an array of documents")
            docs = []
            for row in rows:
                doc = Document(**{"category": category, "region": region, **row})
                if doc.category not in CATEGORIES or doc.doctor_id or doc.entry_id:
                    raise ValueError("Invalid seed category or ownership")
                docs.append(doc)
            return docs
        if path.suffix.lower() not in (".pdf", ".md", ".markdown", ".txt"):
            raise ValueError("Supported local inputs are PDF, Markdown, text, and JSON")
        return [Document(path.stem, body, category, region=region)]


class WebLoader(BaseDocumentLoader):
    async def load(self, source: str, category: str, region: str | None) -> list[Document]:
        # This loader is an operator-only CLI. No user-supplied URLs are fetched by the app.
        async with (
            httpx.AsyncClient(timeout=30, follow_redirects=True, max_redirects=5) as client,
            client.stream("GET", source) as response,
        ):
            response.raise_for_status()
            data = bytearray()
            async for block in response.aiter_bytes():
                data.extend(block)
                if len(data) > MAX_DOCUMENT_BYTES:
                    raise ValueError("Document exceeds 20 MB")
            media = response.headers.get("content-type", "")
        if "application/pdf" in media or urlparse(source).path.lower().endswith(".pdf"):
            body = await to_thread.run_sync(extract_pdf, bytes(data))
            return [Document(Path(urlparse(source).path).stem, body, category, source, region)]
        if "text/html" not in media:
            raise ValueError("Remote inputs must be HTML or PDF")
        soup = BeautifulSoup(bytes(data), "html.parser")
        for tag in soup.select("script,style,nav,footer,aside,noscript"):
            tag.decompose()
        main = soup.select_one("main, article") or soup.body or soup
        title = soup.title.get_text(strip=True) if soup.title else source
        return [Document(title, main.get_text(" ", strip=True), category, source, region)]


async def run(sources: list[str], category: str, region: str | None, as_json: bool):
    try:
        for source in sources:
            loader = WebLoader() if urlparse(source).scheme in ("http", "https") else LocalLoader()
            documents = await loader.load(source, category, region)
            if as_json:
                print(json.dumps([asdict(doc) for doc in documents], indent=2))
                continue
            async with sessions.begin() as db:
                total = 0
                for doc in documents:
                    total += await Ingestor().index(db, doc)
            print(f"{source}: {total} new chunks")
    finally:
        await engine.dispose()


def main():
    parser = argparse.ArgumentParser(description="Index curated physiotherapy references")
    parser.add_argument(
        "sources", nargs="*", help="Trusted URLs or local JSON, PDF, Markdown, or text"
    )
    parser.add_argument("--category", choices=CATEGORIES, default="course_material")
    parser.add_argument("--region")
    parser.add_argument(
        "--print-json", action="store_true", help="Preview extracted documents without indexing"
    )
    args = parser.parse_args()
    asyncio.run(
        run(
            args.sources or [str(path) for path in sorted(SEEDS.glob("*.json"))],
            args.category,
            args.region,
            args.print_json,
        )
    )


if __name__ == "__main__":
    main()

import os
import re
from pathlib import Path
from uuid import UUID, uuid4

from anyio import open_file
from fastapi import HTTPException, Request
from fastapi.responses import FileResponse

from app.core.config import settings


def exercise_video(doctor: UUID, exercise: UUID, name: str) -> Path:
    safe_name = re.sub(r"[^\w-]+", "-", name.lower(), flags=re.ASCII).strip("-")[:70]
    return (
        Path(settings().media_dir)
        / "exercise-videos"
        / str(doctor)
        / str(exercise)
        / f"{safe_name or 'exercise'}.mp4"
    )


def profile_photo(user_id: UUID) -> Path:
    return Path(settings().media_dir) / "profile-photos" / f"{user_id}.img"


def photo_type(header: bytes) -> str | None:
    if header.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if header.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    return None


async def upload(request: Request, target: Path, *, photo: bool = False):
    allowed = {"image/png", "image/jpeg"} if photo else {"video/mp4"}
    kind = request.headers.get("content-type", "").split(";", 1)[0]
    if kind not in allowed:
        raise HTTPException(415, "Choose a JPEG or PNG photo" if photo else "Choose an MP4 video")
    limit = 5 * 1024**2 if photo else 80 * 1024**2
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(f".{uuid4()}.upload")
    header = bytearray()
    try:
        size = 0
        async with await open_file(temporary, "xb") as stream:
            async for block in request.stream():
                size += len(block)
                if size > limit:
                    raise HTTPException(
                        413, "Photo exceeds 5 MB" if photo else "Video exceeds 80 MB"
                    )
                if len(header) < 16:
                    header.extend(block[: 16 - len(header)])
                await stream.write(block)
        valid = (
            photo_type(bytes(header)) == kind
            if photo
            else len(header) >= 12 and header[4:8] == b"ftyp"
        )
        if not valid:
            raise HTTPException(422, "File contents do not match the selected file type")
        os.replace(temporary, target)
    finally:
        temporary.unlink(missing_ok=True)


def serve(path: Path, media_type: str):
    if not path.is_file():
        raise HTTPException(404, "Media not found")
    return FileResponse(
        path,
        media_type=media_type,
        headers={
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )

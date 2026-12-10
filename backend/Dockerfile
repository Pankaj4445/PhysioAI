FROM ghcr.io/astral-sh/uv:0.10 AS uv

FROM python:3.12-alpine AS builder
COPY --from=uv /uv /usr/local/bin/uv
WORKDIR /srv/physio
COPY . .
RUN UV_LINK_MODE=copy UV_NO_CACHE=1 uv sync --frozen --no-dev

FROM python:3.12-alpine
ENV PATH="/srv/physio/.venv/bin:${PATH}" PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
RUN adduser -D -H -u 10001 physio && mkdir -p /media && chown physio:physio /media
WORKDIR /srv/physio
COPY --from=builder --chown=10001:10001 /srv/physio .
USER physio
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]

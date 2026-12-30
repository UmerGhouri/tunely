# syntax=docker/dockerfile:1
# Tunely API + dashboard image. Build from the repository root:
#   docker build -f deploy/docker/Dockerfile -t tunely-api .
# Usually built through deploy/docker-compose.yml.

# ---- 1. Build the React dashboard -------------------------------------------
FROM node:22-alpine AS dashboard
WORKDIR /build/frontend/dashboard
COPY frontend/dashboard/package.json frontend/dashboard/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/dashboard/ ./
# vite writes to ../../src/tunely/server/static, i.e. /build/src/tunely/server/static
RUN npm run build

# ---- 2. Python runtime --------------------------------------------------------
FROM python:3.12-slim AS app

# Optional extras, comma-separated, e.g. "rag,tracking" to run RAG experiments in
# this container. The server alone needs none, which keeps the image small.
ARG EXTRAS=""

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    TUNELY_HOME=/data \
    TUNELY_CORS_ORIGINS=""

WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY notebooks ./notebooks
COPY src ./src
COPY --from=dashboard /build/src/tunely/server/static ./src/tunely/server/static

RUN pip install ".${EXTRAS:+[$EXTRAS]}" \
 && useradd --create-home --uid 1000 tunely \
 && mkdir -p /data && chown tunely:tunely /data

USER tunely
VOLUME ["/data"]
EXPOSE 8851

HEALTHCHECK --interval=15s --timeout=5s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8851/api/health', timeout=4)"

CMD ["uvicorn", "tunely.server.asgi:app", "--host", "0.0.0.0", "--port", "8851", \
     "--proxy-headers", "--forwarded-allow-ips", "*"]

FROM node:24-bookworm-slim AS frontend
WORKDIR /build
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web/ ./
RUN npm run build

FROM python:3.13-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HUNTER_DATA=/data HUNTER_FRONTEND=/app/web/dist
WORKDIR /app
RUN groupadd -g 10001 hunter && useradd --no-log-init -u 10001 -g hunter -M hunter \
    && install -d -o hunter -g hunter -m 0700 /data
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY hunter hunter
COPY sources.toml ./
COPY --from=frontend /build/dist web/dist
USER 10001:10001
EXPOSE 8000
CMD ["uvicorn", "hunter.api:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--limit-concurrency", "64", "--no-server-header"]

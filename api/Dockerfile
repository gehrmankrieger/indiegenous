# The API as a container. Settings come from the host's environment variables (see
# .env.example): ANTHROPIC_API_KEY, SITE_API_KEY and DATABASE_URL at least.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy
COPY --from=ghcr.io/astral-sh/uv:0.13.15 /uv /usr/local/bin/uv

WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY app ./app
COPY migrations ./migrations
COPY scripts ./scripts

# Download the embedding model at build time, so a cold start doesn't fetch it again.
RUN uv run --no-sync python -c "from app.rag.embed import model; model()"

# Run as a plain user; only the model cache needs to be its own.
RUN useradd --create-home api && chown -R api /app/data
USER api

EXPOSE 8000
CMD ["sh", "-c", "uv run --no-sync uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]

FROM python:3.12-slim@sha256:4a68d3169325c47e1bafbb86425220f03fbdff6f079a419e8d39407183288217

LABEL io.modelcontextprotocol.server.name="io.github.Mason-Levyy/garmin-personal-mcp"

COPY --from=ghcr.io/astral-sh/uv:0.13.1@sha256:9a853e40f2eb00f980d265a84fba919dc38ff17750197e7f13c055e4e2f12edd /uv /usr/local/bin/uv

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

WORKDIR /app
COPY pyproject.toml uv.lock README.md LICENSE ./
COPY src/ ./src/

RUN uv sync --locked --no-dev --no-cache \
    && useradd --uid 1000 --create-home --home-dir /home/garmin --shell /usr/sbin/nologin garmin \
    && install -d -m 700 -o garmin -g garmin /home/garmin/.config/garmin

ENV HOME=/home/garmin \
    PATH=/app/.venv/bin:$PATH
USER garmin

ENTRYPOINT ["garmin-personal-mcp"]

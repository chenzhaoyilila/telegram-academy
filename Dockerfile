# syntax=docker/dockerfile:1
# ==============================================================================
# Telegram Academy Controller (@chenzhaoyilila) — Multi-arch Python 3.13 slim
# ==============================================================================
FROM python:3.13-slim

LABEL org.opencontainers.image.source="https://github.com/chenzhaoyilila/telegram-academy"
LABEL org.opencontainers.image.description="Free-tier Telegram Magazine Layout publisher, course catalog controller & cloud YouTube RSS notifier"
LABEL org.opencontainers.image.licenses="MIT"

ARG UID=1000
ARG GID=1000

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN groupadd --gid "${GID}" botuser \
    && useradd --uid "${UID}" --gid "${GID}" --create-home --shell /bin/bash botuser \
    && mkdir -p /workspace \
    && chown -R botuser:botuser /workspace

WORKDIR /workspace
COPY --chown=botuser:botuser publish_demo.py README.md .env.example /workspace/
COPY --chown=botuser:botuser telegram_academy /workspace/telegram_academy/
COPY --chown=botuser:botuser data /workspace/data/
COPY --chown=botuser:botuser state /workspace/state/

USER botuser

# Default standalone run executes a safe local dry-run preview
ENTRYPOINT ["python3", "publish_demo.py"]
CMD ["--dry-run"]

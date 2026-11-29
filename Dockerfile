# syntax=docker/dockerfile:1
# ==============================================================================
# Telegram Academy Controller (@chenzhaoyilila) — Multi-arch Python 3.13 slim
# ==============================================================================
FROM python:3.13-slim

LABEL org.opencontainers.image.source="https://github.com/chenzhaoyilila/telegram-academy"
LABEL org.opencontainers.image.description="Automated Telegram Bot API channel publisher, lesson controller & quiz poll runner"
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

USER botuser

# Default standalone run executes a safe local dry-run preview (pass --inspect or no args with .env to publish live)
ENTRYPOINT ["python3", "publish_demo.py"]
CMD ["--dry-run"]

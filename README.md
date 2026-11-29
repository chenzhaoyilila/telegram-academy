# Telegram Academy Controller (`@chenzhaoyilila`)

A lightweight, Dockerized Telegram Bot API controller that inspects, previews (`--dry-run`), and publishes bilingual Economics, Causal Inference, Game Theory, and CFA Level I lessons + interactive Quiz Polls.

## Quick Start with Docker

```bash
cd ~/docker/projects/telegram-academy

# 1. Configure your bot credentials (kept strictly local via .gitignore & .dockerignore)
cp -n .env.example .env

# 2. Start the background controller container
docker compose up -d --build

# 3. Preview payloads safely without contacting Telegram
docker compose exec telegram-academy python3 publish_demo.py --dry-run

# 4. Audit channel permissions & settings
docker compose exec telegram-academy python3 publish_demo.py --inspect

# 5. Publish live to your Telegram channel
docker compose exec telegram-academy python3 publish_demo.py
```

## Run Prebuilt Public Image (`ghcr.io`)

```bash
# Safe dry-run preview (no token required)
docker run --rm ghcr.io/chenzhaoyilila/telegram-academy:latest --dry-run

# Live run passing your local .env file at runtime
docker run --rm --env-file .env ghcr.io/chenzhaoyilila/telegram-academy:latest --inspect
```

## Bot Setup Steps (60 Seconds)

1. **Create your public channel in Telegram Desktop** (e.g. `@zhaoyichen_lab`).
2. **Get a Bot Token from `@BotFather`** (`/newbot`) and paste it into `.env`.
3. **Add your bot as an Administrator** of your channel (`Change Channel Info`, `Post Messages`, and `Pin Messages`).

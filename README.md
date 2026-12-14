# Telegram Academy Controller (`@chenzhaoyilila`)

A zero-dependency, cloud-automated **Telegram Channel Magazine Layout & YouTube Auto-Notifier** for bilingual Economics, Causal Inference, Microeconomic Theory, Banking Models, and Quantitative Finance coursework — designed to unlock **100% of Free-Tier Telegram capabilities** (no Telegram Premium or Channel Boosts required).

---

## ✨ What This Unlocks on Free Telegram (No Premium Needed)

| Feature | How It Works (100% Free via Official Bot API) |
| --- | --- |
| **Pinned Master Portal (`#start_here`)** | Pinned top banner with **1-tap in-channel jump buttons** (`t.me/<channel>/<msg_id>`) straight to each course module, YouTube, GitHub, and personal site |
| **Collapsible Syllabus Drawers** | Uses native `<blockquote expandable>` accordion blocks so **22+ Causal Inference videos** and **4 coursework labs** stay compact and expand on tap |
| **Multi-Column Button Grids** | `InlineKeyboardMarkup` navigation buttons under every post (unavailable when typing manually as a regular user) |
| **In-Place Layout Updates** | Saves message IDs in `state/channel_state.json` and edits existing directory cards via `editMessageText` — **zero duplicate spam** |
| **Auto YouTube → Telegram Cloud Notifier** | Scheduled GitHub Action checks `@michaelchen4098` RSS every 30 min ($0/mo, no YouTube API key needed), skips raw `"Recording the courses"` streams, posts a **16:9 thumbnail card** with **clickable chapter timestamps**, and updates the channel catalog automatically |
| **Interactive Quiz Mode Polls** | Native lightbulb-explanation quizzes (`Selection Bias`, `Difference-in-Differences`, `Regression Discontinuity`) |
| **Hashtag Topic Filters** | `#start_here` · `#new_video` · `#videos` · `#coursework` · `#causal_inference` · `#micro_theory` · `#banking` · `#quant_finance` · `#slides` · `#quiz` |

> **Bonus Free Telegram App Tip (30 seconds, no Premium):** In Telegram Desktop/Mobile → *Channel Info → Edit → Discussion → Create a New Group*, link a discussion supergroup and toggle **Topics** ON inside that group. Supergroup Forum Topics are **100% free** and automatically add a *"Leave a comment"* thread button beneath every lecture post!

---

## ☁️ Run 100% in the Cloud (GitHub Actions — $0/month)

No always-on server or Docker host is required:

1. **Create or pick your Telegram Bot & Channel**
   - Get a bot token from `@BotFather` (`/newbot`).
   - Add your bot as a **Channel Administrator** with `Change Channel Info`, `Post Messages`, `Edit Messages`, and `Pin Messages`.
2. **Add 2 GitHub Repository Secrets**
   - Open this repo on GitHub → **Settings → Secrets and variables → Actions → New repository secret**:
     - `TELEGRAM_BOT_TOKEN` — your `@BotFather` token
     - `TELEGRAM_CHAT_ID` — your channel handle (e.g. `@zhaoyichen_lab`) or numeric `-100...` ID
3. **Publish Your Upgraded Channel Layout (1 Click)**
   - Go to **Actions → Telegram Channel Layout Publisher → Run workflow** (`sync_layout`).
   - It configures your channel bio, publishes Module 01 (22 Causal Inference videos + Beamer decks), Module 02 (Micro Theory + Banking Models Ch. 1–9), Module 03 (Quant Backtesting + 10-Step Financial Engineering), pins the `#start_here` Master Directory with jump links, and saves the message IDs.
4. **Automatic YouTube Video Notifications (Runs Automatically Every 30 Minutes)**
   - **Actions → YouTube → Telegram Auto-Notifier** polls `UCe4MKftKv0lpvts3PjkYcAw` (`@michaelchen4098`) automatically every 30 minutes.
   - To immediately post a card for your newest lecture video as a live test, run **YouTube → Telegram Auto-Notifier** manually with `mode = notify_latest`.

---

## 💻 Local CLI & Docker Usage

```bash
# 1. Safe dry-run preview (no credentials required)
python3 publish_demo.py --dry-run

# 2. Audit channel settings, permissions & free-tier checklist
python3 publish_demo.py --inspect

# 3. Publish or update the Master Layout in-place (idempotent)
python3 publish_demo.py --sync-layout

# 4. Poll YouTube RSS for new lecture videos & post notifications
python3 publish_demo.py --check-youtube

# 5. Announce the latest lecture video (or a specific YouTube URL / ID) on demand
python3 publish_demo.py --notify-video latest

# 6. Post a Quiz Mode poll (0 = Selection Bias, 1 = DiD, 2 = RDD)
python3 publish_demo.py --post-quiz 1
```

### Run via Docker Compose or `ghcr.io`

```bash
cp -n .env.example .env
docker compose up -d --build
docker compose exec telegram-academy python3 publish_demo.py --sync-layout

# Or run the prebuilt public image:
docker run --rm ghcr.io/chenzhaoyilila/telegram-academy:latest --dry-run
```

---

## 📂 Repository Structure

- `data/catalog.json` — Single source of truth for all **23 YouTube lecture videos**, playlists, **5 LaTeX Beamer slide decks**, **4 interactive coursework repositories** (`All-files-of-lectures`, `bankingmodel`, `backtest_market`, `Cloud`), and quiz bank.
- `state/channel_state.json` — Cloud state tracking already-notified YouTube video IDs and published Telegram `message_id`s for clean in-place updates.
- `telegram_academy/layout.py` — Validated Telegram HTML layout builder (`<blockquote expandable>`, character/tag verifier, deep-link builder).
- `telegram_academy/youtube.py` — Zero-API-key YouTube Atom/RSS parser, recording-stream filter, and chapter-timestamp deep-linker.
- `telegram_academy/client.py` — Official Telegram Bot HTTP API client & idempotent sync orchestrator.
- `.github/workflows/youtube-notify.yml` — Scheduled + manual cloud YouTube → Telegram notifier.
- `.github/workflows/telegram-layout.yml` — 1-click cloud layout publisher & inspector.

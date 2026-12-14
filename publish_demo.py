#!/usr/bin/env python3
"""
Telegram Academy Layout Publisher & Cloud YouTube Notifier (@chenzhaoyilila).

Maximizes Free-Tier Telegram Channel capabilities (zero Telegram Premium required):
  1. Configures clickable channel bio (Website + GitHub + YouTube)
  2. Publishes / updates modular video & coursework cards with collapsible drawers:
     - Module 01: All 22 Causal Inference videos + paired LaTeX Beamer slide decks
     - Module 02: Microeconomic Theory videos + Interactive Banking Models (Ch. 1–9)
     - Module 03: Quantitative Backtesting Lab + 10-Step Financial Engineering Course
  3. Publishes & pins the #start_here Master Course Directory with 1-tap module jump buttons
  4. Publishes interactive Quiz Mode self-check polls with instant explanations
  5. Monitors YouTube (@michaelchen4098) Atom/RSS feed in the cloud and posts rich 16:9
     thumbnail notifications with clickable timestamp chapters whenever a new video drops!

Usage:
  # Preview full layout + sample YouTube notification safely without credentials:
  python3 publish_demo.py --dry-run

  # Audit channel settings, permissions & free-tier layout checklist:
  python3 publish_demo.py --inspect

  # Publish or update the channel's Master Layout in-place (idempotent):
  python3 publish_demo.py --sync-layout

  # Force fresh posts of all layout modules + re-pin Master Directory:
  python3 publish_demo.py --republish

  # Check YouTube RSS for new videos and announce unseen uploads (used by GitHub Actions):
  python3 publish_demo.py --check-youtube

  # Immediately announce the latest lecture video (or a specific YouTube URL / video ID):
  python3 publish_demo.py --notify-video latest
"""

from __future__ import annotations

import argparse
import os
import sys

from telegram_academy.client import (
    TelegramClient,
    auto_discover_channel,
    check_and_notify_youtube,
    inspect_channel,
    load_dotenv,
    load_state,
    normalize_chat_id,
    notify_specific_video,
    post_video_notification,
    sync_channel_layout,
)
from telegram_academy.layout import build_quiz_payload, load_catalog
from telegram_academy.youtube import YouTubeVideo


def _sample_dry_run_video() -> YouTubeVideo:
    return YouTubeVideo(
        video_id="hsMsyKwbI6E",
        title="Causal Inference: Regression Discontinuity Design (Part II.2)",
        published="2026-12-06T20:10:43+00:00",
        description=(
            "Timeline:\n"
            "00:00 Continue: the nonparametric method\n"
            "06:21 How should we know if continuity is failed\n"
            "21:39 Key Takeaways"
        ),
        thumbnail_url="https://i.ytimg.com/vi/hsMsyKwbI6E/hqdefault.jpg",
    )


def main(argv: list[str] | None = None) -> int:
    load_dotenv()
    parser = argparse.ArgumentParser(
        description="Publish/sync Free-Tier Telegram Academy layout and automated YouTube notifications."
    )
    parser.add_argument(
        "--token",
        default=os.environ.get("TELEGRAM_BOT_TOKEN", ""),
        help="Bot token from @BotFather (or TELEGRAM_BOT_TOKEN env var)",
    )
    parser.add_argument(
        "--chat-id",
        default=os.environ.get("TELEGRAM_CHAT_ID", ""),
        help="Channel @handle, t.me URL, or numeric -100... ID (auto-discovered if omitted)",
    )
    parser.add_argument(
        "--inspect",
        action="store_true",
        help="Audit channel settings, bot permissions, and free-tier layout checklist",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview all API payloads locally without contacting Telegram",
    )
    parser.add_argument(
        "--sync-layout",
        action="store_true",
        help="Publish or update the Master Hub + Video/Coursework cards in-place (default action)",
    )
    parser.add_argument(
        "--republish",
        action="store_true",
        help="Post fresh copies of all layout cards and re-pin the Master Directory",
    )
    parser.add_argument(
        "--check-youtube",
        action="store_true",
        help="Poll YouTube RSS feed and post Telegram notifications for any unseen videos",
    )
    parser.add_argument(
        "--notify-video",
        metavar="VIDEO_ID_OR_LATEST",
        default="",
        help="Send a notification card for 'latest' or a specific YouTube video ID / URL",
    )
    parser.add_argument(
        "--include-recordings",
        action="store_true",
        default=os.environ.get("YOUTUBE_INCLUDE_RECORDINGS", "").lower() in ("1", "true", "yes"),
        help="Also announce raw 'Recording the courses' stream uploads (skipped by default)",
    )
    parser.add_argument(
        "--post-quiz",
        type=int,
        metavar="INDEX",
        default=None,
        help="Publish a specific Quiz Mode poll by index (0=Selection Bias, 1=DiD, 2=RDD)",
    )
    args = parser.parse_args(argv)

    if not args.dry_run and not args.token:
        print("Error: Provide --token (or set TELEGRAM_BOT_TOKEN in .env / GitHub Secrets).", file=sys.stderr)
        return 1

    client = TelegramClient(token=args.token, dry_run=args.dry_run)
    chat_id = normalize_chat_id(args.chat_id)

    if not args.dry_run and not chat_id:
        print("Auto-discovering channel where this bot was added as Admin...")
        chat_id, title = auto_discover_channel(client)
        if chat_id:
            print(f"  ✓ Found channel: {title!r} ({chat_id})")
        else:
            print(
                "Error: Bot verified, but could not auto-discover channel. "
                "Add the bot as Channel Admin (or pass --chat-id @your_channel).",
                file=sys.stderr,
            )
            return 1
    chat_id = chat_id or "@your_channel_handle"

    catalog = load_catalog()
    state = load_state()

    if args.inspect and not args.dry_run:
        return inspect_channel(client, chat_id)

    if args.check_youtube:
        return check_and_notify_youtube(
            client,
            chat_id=chat_id,
            catalog=catalog,
            state=state,
            include_recordings=args.include_recordings,
        )

    if args.notify_video:
        return notify_specific_video(
            client,
            chat_id=chat_id,
            target=args.notify_video,
            catalog=catalog,
            state=state,
            include_recordings=args.include_recordings,
        )

    if args.post_quiz is not None and not args.sync_layout and not args.republish:
        payload = {"chat_id": chat_id, **build_quiz_payload(catalog, index=args.post_quiz)}
        res = client.call("sendPoll", payload)
        if not res.get("ok"):
            print(f"✗ Failed to publish quiz poll: {res}", file=sys.stderr)
            return 1
        print(f"✓ Quiz poll #{args.post_quiz} published (message_id={res['result']['message_id']}).")
        return 0

    rc = sync_channel_layout(
        client,
        chat_id=chat_id,
        catalog=catalog,
        state=state,
        republish=args.republish,
        quiz_index=args.post_quiz if args.post_quiz is not None else 0,
    )
    if rc != 0:
        return rc

    if args.dry_run:
        print("\nPreviewing automated YouTube -> Telegram video notification card...")
        post_video_notification(client, chat_id, _sample_dry_run_video(), catalog)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Telegram Bot HTTP API controller, idempotent layout sync & cloud state manager."""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .layout import (
    DEFAULT_CATALOG_PATH,
    build_causal_inference_card,
    build_channel_description,
    build_master_hub_card,
    build_message_link,
    build_micro_banking_card,
    build_quant_coursework_card,
    build_quiz_payload,
)
from .youtube import (
    YouTubeVideo,
    append_video_to_catalog,
    build_video_notification,
    extract_video_id,
    fetch_channel_rss,
    fetch_video_by_id,
    is_raw_recording_stream,
)

DEFAULT_STATE_PATH = Path(__file__).resolve().parent.parent / "state" / "channel_state.json"


def load_dotenv(env_path: Path | None = None) -> None:
    target = env_path or (Path(__file__).resolve().parent.parent / ".env")
    if not target.is_file():
        return
    for line in target.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k = k.strip()
        v = v.strip().strip('"').strip("'")
        if k and k not in os.environ:
            os.environ[k] = v


def load_state(path: Path | None = None) -> dict[str, Any]:
    target = path or DEFAULT_STATE_PATH
    if not target.is_file():
        return {
            "youtube_channel_id": "UCe4MKftKv0lpvts3PjkYcAw",
            "notified_video_ids": [],
            "last_checked_at": None,
            "layout_messages": {},
        }
    return json.loads(target.read_text(encoding="utf-8"))


def save_state(state: dict[str, Any], path: Path | None = None) -> None:
    target = path or DEFAULT_STATE_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def save_catalog(catalog: dict[str, Any], path: Path | None = None) -> None:
    target = path or DEFAULT_CATALOG_PATH
    target.write_text(json.dumps(catalog, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def write_step_summary(markdown: str) -> None:
    """Appends markdown report to GitHub Actions Job Summary when running in CI."""
    summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
    if not summary_path:
        return
    with open(summary_path, "a", encoding="utf-8") as fh:
        fh.write(markdown.rstrip() + "\n\n")


class TelegramClient:
    def __init__(self, token: str, dry_run: bool = False) -> None:
        self.token = token
        self.dry_run = dry_run
        self._dry_id = 200

    def call(self, method: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        payload = payload or {}
        if self.dry_run:
            self._dry_id += 1
            print(f"\n[DRY-RUN] POST /{method}")
            print(json.dumps(payload, indent=2, ensure_ascii=False))
            return {"ok": True, "result": {"message_id": self._dry_id}}

        url = f"https://api.telegram.org/bot{self.token}/{method}"
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=25) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", errors="replace")
            try:
                parsed = json.loads(body)
                if isinstance(parsed, dict):
                    return parsed
            except json.JSONDecodeError:
                pass
            return {"ok": False, "error_code": e.code, "description": body}


def normalize_chat_id(raw: str) -> str:
    raw = (raw or "").strip()
    if not raw:
        return ""
    for prefix in ("https://t.me/", "http://t.me/", "t.me/"):
        if raw.startswith(prefix):
            slug = raw[len(prefix) :].strip("/")
            if slug and not slug.startswith("+") and not slug.startswith("joinchat/"):
                return "@" + slug
            return ""
    if not raw.startswith("@") and not raw.lstrip("-").isdigit():
        return "@" + raw
    return raw


def auto_discover_channel(client: TelegramClient) -> tuple[str, str]:
    res = client.call(
        "getUpdates",
        {"limit": 100, "allowed_updates": ["my_chat_member", "channel_post", "edited_channel_post"]},
    )
    if not res.get("ok"):
        return "", ""
    for upd in reversed(res.get("result", [])):
        mcm = upd.get("my_chat_member")
        if mcm and mcm.get("chat", {}).get("type") == "channel":
            status = mcm.get("new_chat_member", {}).get("status")
            if status in ("administrator", "member", "creator"):
                chat = mcm["chat"]
                cid = f"@{chat['username']}" if chat.get("username") else str(chat["id"])
                return cid, chat.get("title", "")
        for key in ("channel_post", "edited_channel_post"):
            obj = upd.get(key)
            if obj and obj.get("chat", {}).get("type") == "channel":
                chat = obj["chat"]
                cid = f"@{chat['username']}" if chat.get("username") else str(chat["id"])
                return cid, chat.get("title", "")
    return "", ""


def resolve_chat_metadata(client: TelegramClient, chat_id: str) -> tuple[str, int | None]:
    """Returns (@username_if_public_else_chat_id, numeric_id) for deep-link construction."""
    if client.dry_run:
        return chat_id, None
    res = client.call("getChat", {"chat_id": chat_id})
    if not res.get("ok"):
        return chat_id, None
    chat = res.get("result", {})
    username = chat.get("username")
    handle = f"@{username}" if username else chat_id
    return handle, chat.get("id")


def inspect_channel(client: TelegramClient, chat_id: str) -> int:
    me_res = client.call("getMe")
    if not me_res.get("ok"):
        print(f"✗ Bot token check failed: {me_res}", file=sys.stderr)
        return 1
    bot = me_res["result"]
    print(f"🤖 Bot Verified: {bot.get('first_name')} (@{bot.get('username')}, id={bot.get('id')})")

    chat_res = client.call("getChat", {"chat_id": chat_id})
    if not chat_res.get("ok"):
        print(f"✗ Cannot access channel {chat_id!r}: {chat_res.get('description')}", file=sys.stderr)
        return 1

    chat = chat_res["result"]
    count_res = client.call("getChatMemberCount", {"chat_id": chat_id})
    mem_res = client.call("getChatMember", {"chat_id": chat_id, "user_id": bot["id"]})

    print("\n=== 📢 Channel Audit ===")
    print(f"  Title:              {chat.get('title')}")
    print(f"  Numeric ID:         {chat.get('id')}")
    print(
        f"  Public Handle:      {'@' + chat['username'] if chat.get('username') else '(Private Channel — no public @handle yet)'}"
    )
    print(f"  Subscribers:        {count_res.get('result', '?')}")
    print(f"  Description:        {chat.get('description') or '(Empty)'}")
    print(f"  Linked Discussion:  {chat.get('linked_chat_id') or '(Not linked yet)'}")
    print(
        f"  Pinned Message:     {'Yes (id=' + str(chat['pinned_message']['message_id']) + ')' if chat.get('pinned_message') else '(None)'}"
    )

    if mem_res.get("ok"):
        m = mem_res["result"]
        print(f"\n=== 🔑 Bot Admin Permissions (status={m.get('status')}) ===")
        for perm in (
            "can_change_info",
            "can_post_messages",
            "can_edit_messages",
            "can_delete_messages",
            "can_pin_messages",
            "can_invite_users",
        ):
            print(f"  {perm:22s}: {m.get(perm)}")

    print("\n=== ✨ Free-Tier Layout Checklist (No Telegram Premium Required) ===")
    print(f"  [{'✓' if chat.get('username') else '!'}] Public @handle enabled (enables clean t.me/<handle>/<id> deep links)")
    print(
        f"  [{'✓' if chat.get('linked_chat_id') else '!'}] Linked Discussion Supergroup (unlocks 'Leave a comment' + FREE Forum Topics)"
    )
    print(f"  [{'✓' if chat.get('pinned_message') else '!'}] Pinned #start_here Master Course Directory")
    return 0


def upsert_html_card(
    client: TelegramClient,
    chat_id: str,
    text: str,
    reply_markup: dict[str, Any],
    existing_message_id: int | None = None,
    force_new: bool = False,
) -> tuple[int, str]:
    """Edits an existing channel card in-place or creates a new one if absent."""
    base_payload: dict[str, Any] = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "HTML",
        "link_preview_options": {"is_disabled": True},
        "reply_markup": reply_markup,
    }

    if existing_message_id and not force_new:
        edit_res = client.call(
            "editMessageText",
            {"message_id": existing_message_id, **base_payload},
        )
        if edit_res.get("ok"):
            return existing_message_id, "updated"
        desc = str(edit_res.get("description", "")).lower()
        if "message is not modified" in desc:
            return existing_message_id, "unchanged"
        if "message to edit not found" not in desc and "message_id_invalid" not in desc:
            raise RuntimeError(f"Failed to edit message {existing_message_id}: {edit_res}")

    send_res = client.call("sendMessage", base_payload)
    if not send_res.get("ok"):
        raise RuntimeError(f"Failed to send message: {send_res}")
    return int(send_res["result"]["message_id"]), "created"


def sync_channel_layout(
    client: TelegramClient,
    chat_id: str,
    catalog: dict[str, Any],
    state: dict[str, Any],
    republish: bool = False,
    quiz_index: int | None = 0,
    state_path: Path | None = None,
) -> int:
    """Publishes or updates the full Free-Tier Magazine Layout and pins the Master Course Hub."""
    handle_ref, numeric_id = resolve_chat_metadata(client, chat_id)
    prev_layout = state.get("layout_messages", {})
    same_chat = prev_layout.get("chat_id") in (chat_id, handle_ref, str(numeric_id))
    prev_ids: dict[str, int] = prev_layout.get("cards", {}) if (same_chat and not republish) else {}

    print(f"Step 1/5: Configuring channel bio for {handle_ref}...")
    bio = build_channel_description(catalog)
    res_desc = client.call("setChatDescription", {"chat_id": chat_id, "description": bio})
    if res_desc.get("ok"):
        print("  ✓ Channel bio updated.")
    else:
        print(f"  ! Skipped bio update (grant 'Change Channel Info' if desired): {res_desc.get('description')}")

    ci_series = next(s for s in catalog["series"] if s["key"] == "causal_inference")
    ci_total = sum(len(ch["videos"]) for ch in ci_series["chapters"])
    modules = [
        (
            "causal_inference",
            f"Module 01 · Causal Inference ({ci_total} Videos + Beamer Slides)",
            build_causal_inference_card,
        ),
        ("micro_banking", "Module 02 · Microeconomic Theory & Banking Models", build_micro_banking_card),
        ("quant_coursework", "Module 03 · Quant Finance & Open Coursework Labs", build_quant_coursework_card),
    ]

    card_ids: dict[str, int] = {}
    card_actions: dict[str, str] = {}
    module_links: dict[str, str] = {}

    print("Step 2/5: Publishing / syncing video & coursework module cards...")
    for key, label, builder in modules:
        body, buttons = builder(catalog)
        msg_id, action = upsert_html_card(
            client,
            chat_id=chat_id,
            text=body,
            reply_markup=buttons,
            existing_message_id=prev_ids.get(key),
            force_new=republish,
        )
        card_ids[key] = msg_id
        card_actions[key] = action
        jump_url = build_message_link(handle_ref, msg_id, numeric_chat_id=numeric_id)
        if jump_url:
            module_links[key] = jump_url
        print(f"  ✓ {label} [{action}, message_id={msg_id}]")

    print("Step 3/5: Publishing / syncing #start_here Master Course Directory...")
    hub_body, hub_buttons = build_master_hub_card(catalog, module_links=module_links)
    hub_id, hub_action = upsert_html_card(
        client,
        chat_id=chat_id,
        text=hub_body,
        reply_markup=hub_buttons,
        existing_message_id=prev_ids.get("hub"),
        force_new=republish,
    )
    card_ids["hub"] = hub_id
    card_actions["hub"] = hub_action
    print(f"  ✓ Master Course Directory [{hub_action}, message_id={hub_id}]")

    if hub_action == "created" or republish:
        res_pin = client.call(
            "pinChatMessage",
            {"chat_id": chat_id, "message_id": hub_id, "disable_notification": True},
        )
        if res_pin.get("ok"):
            print("  ✓ Master Course Directory pinned to top of channel.")
        else:
            print(f"  ! Could not auto-pin (enable 'Pin Messages' for bot): {res_pin.get('description')}")

    if quiz_index is not None and (republish or not prev_ids or prev_ids.get("quiz") is None):
        print("Step 4/5: Publishing interactive Quiz Mode self-check poll...")
        poll_payload = {"chat_id": chat_id, **build_quiz_payload(catalog, index=quiz_index)}
        res_poll = client.call("sendPoll", poll_payload)
        if not res_poll.get("ok"):
            print(f"  ✗ Failed to send quiz poll: {res_poll}", file=sys.stderr)
            return 1
        card_ids["quiz"] = int(res_poll["result"]["message_id"])
        card_actions["quiz"] = "created"
        print(f"  ✓ Quiz poll published (message_id={card_ids['quiz']}).")
    else:
        if prev_ids.get("quiz"):
            card_ids["quiz"] = prev_ids["quiz"]
            card_actions["quiz"] = "kept"
        print("Step 4/5: Existing Quiz poll preserved (pass --republish or --post-quiz to add a new quiz).")

    print("Step 5/5: Saving layout state...")
    if not client.dry_run:
        state["layout_messages"] = {
            "chat_id": handle_ref,
            "numeric_chat_id": numeric_id,
            "updated_at": datetime.now(UTC).isoformat(),
            "cards": card_ids,
        }
        save_state(state, state_path)
        print("  ✓ Layout message IDs saved to state/channel_state.json for clean in-place updates.")

    summary_lines = [
        "### 🏛 Telegram Academy Layout Sync Summary",
        f"- **Channel**: `{handle_ref}`" + (" *(dry-run)*" if client.dry_run else ""),
        "",
        "| Card | Status | Message ID | Direct Link |",
        "| --- | --- | --- | --- |",
    ]
    for key in ("hub", "causal_inference", "micro_banking", "quant_coursework", "quiz"):
        if key not in card_ids:
            continue
        mid = card_ids[key]
        link = build_message_link(handle_ref, mid, numeric_chat_id=numeric_id)
        link_md = f"[Open]({link})" if link else "—"
        summary_lines.append(f"| `{key}` | `{card_actions.get(key, 'ok')}` | `{mid}` | {link_md} |")
    write_step_summary("\n".join(summary_lines))

    print("\n🎉 Done! Your Free-Tier Telegram Magazine Layout is ready.")
    return 0


def post_video_notification(
    client: TelegramClient,
    chat_id: str,
    video: YouTubeVideo,
    catalog: dict[str, Any],
) -> tuple[bool, int | None]:
    """Posts a 16:9 YouTube thumbnail notification card with automatic large-preview fallback."""
    card = build_video_notification(video, catalog, probe_thumbnail=not client.dry_run)
    photo_res = client.call(
        "sendPhoto",
        {
            "chat_id": chat_id,
            "photo": card["photo_url"],
            "caption": card["caption"],
            "parse_mode": "HTML",
            "reply_markup": card["reply_markup"],
        },
    )
    if photo_res.get("ok"):
        return True, int(photo_res["result"]["message_id"])

    print(
        f"  ! sendPhoto returned {photo_res.get('description')!r}; falling back to large media link preview...",
        file=sys.stderr,
    )
    msg_res = client.call(
        "sendMessage",
        {
            "chat_id": chat_id,
            "text": card["caption"],
            "parse_mode": "HTML",
            "link_preview_options": {
                "is_disabled": False,
                "url": card["watch_url"],
                "prefer_large_media": True,
                "show_above_text": True,
            },
            "reply_markup": card["reply_markup"],
        },
    )
    if msg_res.get("ok"):
        return True, int(msg_res["result"]["message_id"])

    print(f"  ✗ Failed to send notification for {video.video_id}: {msg_res}", file=sys.stderr)
    return False, None


def check_and_notify_youtube(
    client: TelegramClient,
    chat_id: str,
    catalog: dict[str, Any],
    state: dict[str, Any],
    include_recordings: bool = False,
    max_notifications: int = 3,
    state_path: Path | None = None,
    catalog_path: Path | None = None,
) -> int:
    """Checks YouTube RSS feed for unseen videos, sends Telegram notifications, and updates state."""
    channel_id = state.get("youtube_channel_id") or catalog["profile"]["youtube_channel_id"]
    print(f"Checking YouTube RSS feed for channel {channel_id}...")
    videos = fetch_channel_rss(channel_id)
    seen = set(state.get("notified_video_ids", []))

    candidates: list[YouTubeVideo] = []
    skipped_recordings = 0
    for v in videos:
        if v.video_id in seen:
            continue
        if not include_recordings and is_raw_recording_stream(v.title):
            skipped_recordings += 1
            continue
        candidates.append(v)

    print(
        f"  RSS entries={len(videos)} | new_candidates={len(candidates)} | skipped_raw_recordings={skipped_recordings}"
    )

    if not candidates:
        if not client.dry_run:
            state["last_checked_at"] = datetime.now(UTC).isoformat()
        write_step_summary(
            "### 🔔 YouTube → Telegram Auto-Notifier\n"
            f"- Checked `{len(videos)}` latest RSS items on `{channel_id}`.\n"
            f"- **0 new lecture videos** to announce (`{skipped_recordings}` raw recording streams skipped)."
        )
        print("✓ No new YouTube videos to announce.")
        return 0

    to_send = candidates[-max_notifications:]
    announced: list[tuple[YouTubeVideo, int | None]] = []
    catalog_changed = False

    for v in to_send:
        print(f"Announcing new YouTube video: {v.video_id} — {v.title!r}...")
        ok, mid = post_video_notification(client, chat_id, v, catalog)
        if not ok:
            return 1
        announced.append((v, mid))
        if append_video_to_catalog(v, catalog):
            catalog_changed = True
        if not client.dry_run and v.video_id not in seen:
            seen.add(v.video_id)
            state.setdefault("notified_video_ids", []).append(v.video_id)

    if not client.dry_run:
        state["last_checked_at"] = datetime.now(UTC).isoformat()
        if catalog_changed:
            save_catalog(catalog, catalog_path)
            print("  ✓ Added newly discovered lecture video(s) to data/catalog.json.")
            # If channel directory cards already exist, refresh them silently in-place!
            existing_cards = state.get("layout_messages", {}).get("cards", {})
            if existing_cards:
                print("  ↻ Refreshing in-channel Video Directory cards in-place...")
                sync_channel_layout(
                    client,
                    chat_id=chat_id,
                    catalog=catalog,
                    state=state,
                    republish=False,
                    quiz_index=None,
                    state_path=state_path,
                )
        save_state(state, state_path)

    lines = [
        "### 🔔 YouTube → Telegram Notifications Sent",
        f"- **Channel**: `{chat_id}`" + (" *(dry-run)*" if client.dry_run else ""),
        "",
        "| Video ID | Title | Telegram Message ID |",
        "| --- | --- | --- |",
    ]
    for v, mid in announced:
        lines.append(f"| [`{v.video_id}`]({v.watch_url}) | {v.title} | `{mid}` |")
    write_step_summary("\n".join(lines))
    return 0


def notify_specific_video(
    client: TelegramClient,
    chat_id: str,
    target: str,
    catalog: dict[str, Any],
    state: dict[str, Any],
    include_recordings: bool = False,
    state_path: Path | None = None,
) -> int:
    """Announces either 'latest' or a specific YouTube video ID / URL on demand."""
    channel_id = state.get("youtube_channel_id") or catalog["profile"]["youtube_channel_id"]
    if target.strip().lower() == "latest":
        rss_videos = fetch_channel_rss(channel_id)
        filtered = [v for v in rss_videos if include_recordings or not is_raw_recording_stream(v.title)]
        if not filtered:
            print("Error: No matching video found in channel RSS feed.", file=sys.stderr)
            return 1
        video = filtered[-1]
    else:
        vid = extract_video_id(target)
        video = fetch_video_by_id(vid, channel_id=channel_id)

    print(f"Sending YouTube video notification for: {video.video_id} — {video.title!r}...")
    ok, mid = post_video_notification(client, chat_id, video, catalog)
    if not ok:
        return 1
    print(f"  ✓ Video notification published (message_id={mid}).")

    if not client.dry_run:
        notified = state.setdefault("notified_video_ids", [])
        if video.video_id not in notified:
            notified.append(video.video_id)
        state["last_checked_at"] = datetime.now(UTC).isoformat()
        save_state(state, state_path)

    write_step_summary(
        "### 🎬 Manual YouTube Video Notification\n"
        f"- Announced [`{video.title}`]({video.watch_url}) → Telegram `message_id={mid}`"
    )
    return 0

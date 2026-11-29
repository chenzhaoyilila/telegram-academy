#!/usr/bin/env python3
"""
Live Telegram Channel Inspector & Publisher for Zhaoyi Chen (@chenzhaoyilila).

Uses the official Telegram Bot HTTP API to:
0. Inspect channel settings, linked discussion forum, pinned hub, and bot admin rights (--inspect)
1. Configure the channel's clickable description (Website + GitHub + YouTube)
2. Publish & pin the bilingual #StartHere Course Hub with inline buttons
3. Publish a real sample lesson from All-files-of-lectures (Causal Inference: Framework.tex)
4. Publish an interactive 3-option Quiz Mode poll with instant answer explanation

Usage:
  # Inspect channel only:
  python3 publish_demo.py --inspect

  # Preview payloads locally without sending:
  python3 publish_demo.py --dry-run

  # Publish live to your Telegram channel (auto-loads .env if present):
  python3 publish_demo.py
"""

import argparse
import json
import os
from pathlib import Path
import sys
import urllib.error
import urllib.request

CHANNEL_DESCRIPTION = (
    "🎓 Economics, Causal Inference, Game Theory & CFA Level I (EN / 中文)\n"
    "🌐 Site: https://chenzhaoyilila.github.io/home/\n"
    "💻 Lecture Slides: https://github.com/chenzhaoyilila/All-files-of-lectures\n"
    "▶️ YouTube: @michaelchen4098"
)

START_HERE_HTML = """👋 <b>Welcome! I'm Zhaoyi Chen</b>

I study Economics and teach <b>Causal Inference</b>, <b>Game Theory</b>, and <b>CFA Level I</b> — one clear concept at a time, in <b>English &amp; 中文</b>.

This channel is my live learning hub where I drop:
• 📄 <b>1-Click Lecture Slides</b> &amp; LaTeX Beamer updates
• 🧠 <b>Practice Quizzes</b> (CFA Level I &amp; Micro/Econometrics checks)
• 📝 <b>Bilingual Study Notes</b> &amp; intuition breakdowns

🧭 <b>Browse by Topic Hashtag:</b>
#causal_inference · #game_theory · #cfa_level1 · #slides · #quiz

💬 <i>Tap "Leave a comment" below any lesson to ask questions or discuss proofs!</i>

#start_here"""

START_HERE_BUTTONS = {
    "inline_keyboard": [
        [
            {"text": "🌐 Website & Notes", "url": "https://chenzhaoyilila.github.io/home/"},
            {"text": "📚 GitHub Lecture Files", "url": "https://github.com/chenzhaoyilila/All-files-of-lectures"},
        ],
        [
            {"text": "▶️ Watch on YouTube (@michaelchen4098)", "url": "https://www.youtube.com/@michaelchen4098"}
        ],
    ]
}

SAMPLE_LESSON_HTML = """📘 <b>[Causal Inference 02] Potential Outcomes, SUTVA &amp; Selection Bias</b>
<i>课程讲义导读：潜在结果框架与选择性偏误</i>

<b>The Core Question:</b>
Why doesn't a simple comparison between treated and untreated groups — <code>E[Y | D=1] - E[Y | D=0]</code> — give us the true causal effect?

<b>3 Key Takeaways from the Lecture Slides:</b>
1️⃣ <b>Fundamental Problem of Causal Inference:</b> For each unit <i>i</i>, we observe either <code>Y_i(1)</code> or <code>Y_i(0)</code>, never both simultaneously.
2️⃣ <b>SUTVA (No Interference + Consistency):</b> Needed to connect potential outcomes cleanly to realized data: <code>Y_i = D_i · Y_i(1) + (1 - D_i) · Y_i(0)</code>.
3️⃣ <b>Naive Comparison Decomposition:</b>
<code>Naive Diff = ATT + Selection Bias</code>
where Selection Bias is <code>E[Y(0) | D=1] - E[Y(0) | D=0]</code> (baseline differences even without treatment!).

📂 <b>Full LaTeX Beamer Deck (<code>Framework.tex</code>) &amp; DAG Examples:</b>
Use the buttons below to inspect or reuse the source slides on GitHub 👇

🧠 <i>Test yourself on the 1-minute Quiz Poll right below this post!</i>

#causal_inference #slides #github"""

SAMPLE_LESSON_BUTTONS = {
    "inline_keyboard": [
        [
            {
                "text": "📄 Open Framework.tex on GitHub",
                "url": "https://github.com/chenzhaoyilila/All-files-of-lectures/blob/main/SlidesCausalInference/Courses/Framework.tex",
            }
        ],
        [
            {
                "text": "📦 Full Course Repository",
                "url": "https://github.com/chenzhaoyilila/All-files-of-lectures",
            }
        ],
    ]
}

QUIZ_POLL = {
    "question": "Quiz [Causal Inference 02]: When does the naive difference E[Y|D=1] - E[Y|D=0] equal the true ATT?",
    "options": [
        {"text": "Whenever sample size N -> infinity (Law of Large Numbers)"},
        {"text": "When E[Y(0) | D=1] = E[Y(0) | D=0] (zero baseline selection bias)"},
        {"text": "Only when treatment effects Y_i(1) - Y_i(0) are identical for all i"},
    ],
    "type": "quiz",
    "correct_option_id": 1,
    "explanation": "Naive Diff = ATT + {E[Y(0)|D=1] - E[Y(0)|D=0]}. Larger N only shrinks variance, not selection bias! Randomization makes E[Y(0)|D=1] = E[Y(0)|D=0].",
    "is_anonymous": True,
}


def load_dotenv() -> None:
    env_path = Path(__file__).resolve().parent / ".env"
    if not env_path.is_file():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k = k.strip()
        v = v.strip().strip('"').strip("'")
        if k and k not in os.environ:
            os.environ[k] = v


def tg_call(token: str, method: str, payload: dict | None = None, dry_run: bool = False) -> dict:
    payload = payload or {}
    if dry_run:
        print(f"\n[DRY-RUN] POST /{method}")
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return {"ok": True, "result": {"message_id": 101}}

    url = f"https://api.telegram.org/bot{token}/{method}"
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")
        return {"ok": False, "error_code": e.code, "description": body}


def normalize_chat_id(raw: str) -> str:
    raw = raw.strip()
    if not raw:
        return ""
    for prefix in ("https://t.me/", "http://t.me/", "t.me/"):
        if raw.startswith(prefix):
            slug = raw[len(prefix):].strip("/")
            if slug and not slug.startswith("+") and not slug.startswith("joinchat/"):
                return "@" + slug
            return ""
    if not raw.startswith("@") and not raw.lstrip("-").isdigit():
        return "@" + raw
    return raw


def auto_discover_channel(token: str) -> tuple[str, str]:
    res = tg_call(
        token,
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


def inspect_channel(token: str, chat_id: str) -> int:
    me_res = tg_call(token, "getMe")
    if not me_res.get("ok"):
        print(f"✗ Bot token check failed: {me_res}", file=sys.stderr)
        return 1
    bot = me_res["result"]
    print(f"🤖 Bot Verified: {bot.get('first_name')} (@{bot.get('username')}, id={bot.get('id')})")

    chat_res = tg_call(token, "getChat", {"chat_id": chat_id})
    if not chat_res.get("ok"):
        print(f"✗ Cannot access channel {chat_id!r}: {chat_res.get('description')}", file=sys.stderr)
        return 1

    chat = chat_res["result"]
    count_res = tg_call(token, "getChatMemberCount", {"chat_id": chat_id})
    mem_res = tg_call(token, "getChatMember", {"chat_id": chat_id, "user_id": bot["id"]})

    print("\n=== 📢 Channel Audit ===")
    print(f"  Title:              {chat.get('title')}")
    print(f"  Numeric ID:         {chat.get('id')}")
    print(f"  Public Handle:      {'@' + chat['username'] if chat.get('username') else '(Private Channel — no public @handle yet)'}")
    print(f"  Invite Link:        {chat.get('invite_link') or '(None visible to bot)'}")
    print(f"  Subscribers:        {count_res.get('result', '?')}")
    print(f"  Description:        {chat.get('description') or '(Empty)'}")
    print(f"  Linked Discussion:  {chat.get('linked_chat_id') or '(Not linked yet)'}")
    print(f"  Pinned Message:     {'Yes (id=' + str(chat['pinned_message']['message_id']) + ')' if chat.get('pinned_message') else '(None)'}")

    if mem_res.get("ok"):
        m = mem_res["result"]
        print(f"\n=== 🔑 Bot Admin Permissions (status={m.get('status')}) ===")
        for perm in ("can_change_info", "can_post_messages", "can_edit_messages", "can_delete_messages", "can_pin_messages", "can_invite_users"):
            print(f"  {perm:22s}: {m.get(perm)}")
    return 0


def main() -> int:
    load_dotenv()
    parser = argparse.ArgumentParser(description="Inspect or publish starter academy system to Telegram channel.")
    parser.add_argument("--token", default=os.environ.get("TELEGRAM_BOT_TOKEN", ""), help="Bot token from @BotFather")
    parser.add_argument("--chat-id", default=os.environ.get("TELEGRAM_CHAT_ID", ""), help="Channel @handle, t.me URL, or numeric ID")
    parser.add_argument("--inspect", action="store_true", help="Inspect channel settings and permissions without posting")
    parser.add_argument("--dry-run", action="store_true", help="Print API calls without contacting Telegram")
    args = parser.parse_args()

    if not args.dry_run and not args.token:
        print("Error: Provide --token (or set TELEGRAM_BOT_TOKEN in .env).", file=sys.stderr)
        return 1

    chat_id = normalize_chat_id(args.chat_id)
    if not args.dry_run and not chat_id:
        print("Auto-discovering channel where this bot was added as Admin...")
        chat_id, title = auto_discover_channel(args.token)
        if chat_id:
            print(f"  ✓ Found channel: {title!r} ({chat_id})")
        else:
            print(
                "Error: Bot @Zhaoyi_auto_bot is verified, but has not been added to your channel yet (or needs --chat-id @your_channel).",
                file=sys.stderr,
            )
            return 1
    chat_id = chat_id or "@your_channel_handle"

    if args.inspect and not args.dry_run:
        return inspect_channel(args.token, chat_id)

    print(f"Step 1/4: Updating channel description for {chat_id}...")
    res_desc = tg_call(
        args.token,
        "setChatDescription",
        {"chat_id": chat_id, "description": CHANNEL_DESCRIPTION},
        dry_run=args.dry_run,
    )
    if res_desc.get("ok"):
        print("  ✓ Channel description updated.")
    else:
        print(f"  ! Skipped description update (grant 'Change Channel Info' to bot if desired): {res_desc.get('description')}")

    print("Step 2/4: Publishing & pinning #StartHere Course Hub...")
    res_start = tg_call(
        args.token,
        "sendMessage",
        {
            "chat_id": chat_id,
            "text": START_HERE_HTML,
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
            "reply_markup": START_HERE_BUTTONS,
        },
        dry_run=args.dry_run,
    )
    if not res_start.get("ok"):
        print(f"  ✗ Failed to send #StartHere post: {res_start}", file=sys.stderr)
        return 1
    msg_id = res_start["result"]["message_id"]
    print(f"  ✓ #StartHere published (message_id={msg_id}).")

    res_pin = tg_call(
        args.token,
        "pinChatMessage",
        {"chat_id": chat_id, "message_id": msg_id, "disable_notification": True},
        dry_run=args.dry_run,
    )
    if res_pin.get("ok"):
        print("  ✓ #StartHere pinned to top of channel.")
    else:
        print(f"  ! Could not auto-pin (enable 'Pin Messages' / 'Change Channel Info' for bot, or pin manually): {res_pin.get('description')}")

    print("Step 3/4: Publishing sample Causal Inference lesson (Framework.tex)...")
    res_lesson = tg_call(
        args.token,
        "sendMessage",
        {
            "chat_id": chat_id,
            "text": SAMPLE_LESSON_HTML,
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
            "reply_markup": SAMPLE_LESSON_BUTTONS,
        },
        dry_run=args.dry_run,
    )
    if not res_lesson.get("ok"):
        print(f"  ✗ Failed to send lesson post: {res_lesson}", file=sys.stderr)
        return 1
    print(f"  ✓ Lesson post published (message_id={res_lesson['result']['message_id']}).")

    print("Step 4/4: Publishing interactive 3-option Quiz Mode poll...")
    poll_payload = {"chat_id": chat_id, **QUIZ_POLL}
    res_poll = tg_call(args.token, "sendPoll", poll_payload, dry_run=args.dry_run)
    if not res_poll.get("ok"):
        print(f"  ✗ Failed to send quiz poll: {res_poll}", file=sys.stderr)
        return 1
    print(f"  ✓ Quiz poll published (message_id={res_poll['result']['message_id']}).")

    print("\n🎉 Done! Open your Telegram channel to see the pinned hub, GitHub buttons, and live quiz.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

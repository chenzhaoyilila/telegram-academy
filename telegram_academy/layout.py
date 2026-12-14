"""Free-tier Telegram Magazine Layout builder for Zhaoyi Chen (@chenzhaoyilila).

Maximizes every 100%-free Official Telegram Bot API layout capability (no Premium
or Channel Boosts required):
- Pinned Master Directory (#start_here) with 1-tap in-channel jump buttons
- Native collapsible drawers (<blockquote expandable>) for clean 22+ video syllabi
- Multi-column InlineKeyboardMarkup navigation grids
- Clickable hashtag topic filters (#videos, #coursework, #causal_inference, etc.)
- Native Quiz Mode polls with instant lightbulb answer explanations
"""

from __future__ import annotations

import html
import json
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

DEFAULT_CATALOG_PATH = Path(__file__).resolve().parent.parent / "data" / "catalog.json"

ALLOWED_TELEGRAM_TAGS = {
    "b",
    "strong",
    "i",
    "em",
    "u",
    "ins",
    "s",
    "strike",
    "del",
    "a",
    "code",
    "pre",
    "blockquote",
    "tg-spoiler",
}


class _TelegramHTMLInspector(HTMLParser):
    """Validates supported Telegram HTML tags and computes visible plain-text length."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: list[str] = []
        self.text_parts: list[str] = []
        self.entity_count = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag not in ALLOWED_TELEGRAM_TAGS:
            raise ValueError(f"Unsupported Telegram HTML tag: <{tag}>")
        if tag == "a":
            href = dict(attrs).get("href")
            if not href:
                raise ValueError("<a> tag missing href attribute")
        self.stack.append(tag)
        self.entity_count += 1

    def handle_endtag(self, tag: str) -> None:
        if not self.stack or self.stack[-1] != tag:
            raise ValueError(f"Unbalanced Telegram HTML closing tag </{tag}> (stack={self.stack})")
        self.stack.pop()

    def handle_data(self, data: str) -> None:
        self.text_parts.append(data)

    @property
    def visible_text(self) -> str:
        return "".join(self.text_parts)


def validate_telegram_html(raw_html: str, max_visible_len: int = 4096) -> int:
    """Validates Telegram HTML syntax and enforces Telegram's visible character limit."""
    inspector = _TelegramHTMLInspector()
    inspector.feed(raw_html)
    inspector.close()
    if inspector.stack:
        raise ValueError(f"Unclosed Telegram HTML tags: {inspector.stack}")
    vis_len = len(inspector.visible_text)
    if vis_len > max_visible_len:
        raise ValueError(f"Telegram message visible length {vis_len} exceeds limit {max_visible_len}")
    return vis_len


def load_catalog(path: Path | None = None) -> dict[str, Any]:
    target = path or DEFAULT_CATALOG_PATH
    return json.loads(target.read_text(encoding="utf-8"))


def count_total_videos(catalog: dict[str, Any]) -> int:
    total = 0
    for series in catalog.get("series", []):
        for ch in series.get("chapters", []):
            total += len(ch.get("videos", []))
    return total


def build_channel_description(catalog: dict[str, Any]) -> str:
    """Builds a clickable <=255-character Telegram channel bio."""
    p = catalog["profile"]
    desc = (
        "🎓 Economics · Causal Inference · Micro Theory & Quant Finance (EN/中文)\n"
        f"🌐 Site: {p['website_url']}\n"
        f"📚 Slides & Code: {p['github_url']}\n"
        f"▶️ YouTube: https://youtube.com/{p['youtube_handle']}"
    )
    if len(desc) > 255:
        raise ValueError(f"Channel description length {len(desc)} > 255 limit")
    return desc


def build_message_link(
    chat_ref: str,
    message_id: int | None,
    numeric_chat_id: int | str | None = None,
) -> str | None:
    """Constructs a direct t.me jump URL for either a public @handle or private -100 channel."""
    if not message_id:
        return None
    ref = (chat_ref or "").strip()
    if ref.startswith("@") and ref != "@your_channel_handle":
        slug = ref.lstrip("@")
        if slug:
            return f"https://t.me/{slug}/{message_id}"
    raw_num = str(numeric_chat_id or ref).strip()
    if raw_num.startswith("-100") and raw_num[4:].isdigit():
        return f"https://t.me/c/{raw_num[4:]}/{message_id}"
    return None


def build_causal_inference_card(catalog: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    """Module 01: Complete Causal Inference video catalog + paired LaTeX Beamer decks."""
    series = next(s for s in catalog["series"] if s["key"] == "causal_inference")
    chapters = series["chapters"]
    video_count = sum(len(ch["videos"]) for ch in chapters)

    lines: list[str] = [
        f"🎬 <b>[Module 01] {html.escape(series['title_en'])} · Complete Video &amp; Slide Index</b>",
        f"<i>{html.escape(series['title_zh'])}（共 {video_count} 讲视频 + LaTeX Beamer 讲义）</i>",
        "",
        "Tap any chapter drawer below to expand and jump straight to the lecture video or source <code>.tex</code> slides 👇",
    ]

    for ch in chapters:
        ch_lines = [
            f"<b>{html.escape(ch['title'])}</b> · <a href=\"{html.escape(ch['slides_url'])}\">📄 {html.escape(ch['slides_label'])}</a>"
        ]
        for v in ch["videos"]:
            v_url = f"https://youtu.be/{v['id']}"
            ch_lines.append(
                f"• <code>{html.escape(v['ep'])}</code> <a href=\"{html.escape(v_url)}\">{html.escape(v['title'])}</a>"
            )
        lines.append("<blockquote expandable>" + "\n".join(ch_lines) + "</blockquote>")

    lines.extend(
        [
            "",
            "💡 <i>New videos uploaded to YouTube are announced automatically in this channel under</i> #new_video",
            "#causal_inference #videos #slides #coursework",
        ]
    )

    body = "\n".join(lines)
    validate_telegram_html(body, max_visible_len=4096)

    coding_url = "https://youtu.be/8xtShu-3WoQ"
    latest_url = f"https://youtu.be/{chapters[-1]['videos'][-1]['id']}"
    buttons = {
        "inline_keyboard": [
            [
                {"text": f"▶️ Full Playlist ({video_count} Videos)", "url": series["playlist_url"]},
                {"text": "🆕 Latest Lecture (RDD)", "url": latest_url},
            ],
            [
                {"text": "💻 Coding Session (Ep. 13)", "url": coding_url},
                {"text": "📄 LaTeX Beamer Decks", "url": series["slides_dir_url"]},
            ],
        ]
    }
    return body, buttons


def build_micro_banking_card(catalog: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    """Module 02: Microeconomic Theory videos + Interactive Microeconomics of Banking models."""
    micro = next(s for s in catalog["series"] if s["key"] == "micro_theory")
    banking = next(c for c in catalog["coursework"] if c["key"] == "bankingmodel")
    micro_videos = [v for ch in micro["chapters"] for v in ch["videos"]]

    vid_lines = ["<b>🎬 Microeconomic Theory · Video Lectures (微观经济理论视频)</b>"]
    for v in micro_videos:
        vid_lines.append(
            f"• <code>{html.escape(v['ep'])}</code> <a href=\"https://youtu.be/{html.escape(v['id'])}\">{html.escape(v['title'])}</a>"
        )
    vid_lines.append(
        f"• 📚 <a href=\"{html.escape(micro['playlist_url'])}\">Open Microeconomic Theory Playlist</a>"
    )

    bank_lines = [
        f"<b>{banking['icon']} {html.escape(banking['title'])}</b>",
        f"<i>{html.escape(banking['title_zh'])} (EN / 中文 / DE)</i>",
        html.escape(banking["summary"]),
    ]
    for h in banking.get("highlights", []):
        bank_lines.append(f"• {html.escape(h)}")
    bank_lines.append(f"• 🐳 Run locally: <code>docker run --rm -p 8765:8765 {html.escape(banking['docker_image'])}</code>")

    lines = [
        "📐 <b>[Module 02] Microeconomic Theory &amp; Banking Models</b>",
        "<i>微观经济理论课程与银行微观经济学交互模型</i>",
        "",
        "<blockquote>" + "\n".join(vid_lines) + "</blockquote>",
        "<blockquote expandable>" + "\n".join(bank_lines) + "</blockquote>",
        "",
        "#micro_theory #banking #game_theory #videos #coursework",
    ]
    body = "\n".join(lines)
    validate_telegram_html(body, max_visible_len=4096)

    ep1_url = f"https://youtu.be/{micro_videos[0]['id']}"
    buttons = {
        "inline_keyboard": [
            [
                {"text": "▶️ Watch Preference & Choice", "url": ep1_url},
                {"text": "📚 Micro Theory Playlist", "url": micro["playlist_url"]},
            ],
            [
                {"text": "🏦 Banking Models (Ch. 1–9 Repo)", "url": banking["url"]},
                {"text": "🌐 Personal Website", "url": catalog["profile"]["website_url"]},
            ],
        ]
    }
    return body, buttons


def build_quant_coursework_card(catalog: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    """Module 03: Quantitative Backtesting Lab, 10-Step Financial Engineering & Beamer System."""
    bt = next(c for c in catalog["coursework"] if c["key"] == "backtest_market")
    fe = next(c for c in catalog["coursework"] if c["key"] == "financial_engineering")
    beamer = next(c for c in catalog["coursework"] if c["key"] == "beamer_slides")

    def render_project_drawer(proj: dict[str, Any]) -> str:
        p_lines = [
            f"<b>{proj['icon']} <a href=\"{html.escape(proj['url'])}\">{html.escape(proj['title'])}</a></b>",
            f"<i>{html.escape(proj['title_zh'])}</i>",
            html.escape(proj["summary"]),
        ]
        for item in proj.get("highlights", []):
            p_lines.append(f"• {html.escape(item)}")
        return "<blockquote expandable>" + "\n".join(p_lines) + "</blockquote>"

    lines = [
        "📊 <b>[Module 03] Quant Finance, Backtesting &amp; Open Coursework Labs</b>",
        "<i>量化回测平台、金融工程十步课程与开源讲义工程</i>",
        "",
        "All coursework repositories include runnable code, mathematical proofs, and reproducible setups (tap to expand each project):",
        render_project_drawer(bt),
        render_project_drawer(fe),
        render_project_drawer(beamer),
        "",
        "#quant_finance #cfa_level1 #coursework #slides #github",
    ]
    body = "\n".join(lines)
    validate_telegram_html(body, max_visible_len=4096)

    buttons = {
        "inline_keyboard": [
            [
                {"text": "📈 Backtest Market Lab", "url": bt["url"]},
                {"text": "💹 Financial Eng. (10 Steps)", "url": fe["url"]},
            ],
            [
                {"text": "📄 LaTeX Beamer Decks", "url": beamer["url"]},
                {"text": "🌐 Notes & CV", "url": catalog["profile"]["website_url"]},
            ],
        ]
    }
    return body, buttons


def build_master_hub_card(
    catalog: dict[str, Any],
    module_links: dict[str, str] | None = None,
) -> tuple[str, dict[str, Any]]:
    """Pinned #start_here Master Course Portal linking all videos, coursework, and external profiles."""
    p = catalog["profile"]
    module_links = module_links or {}
    total_videos = count_total_videos(catalog)
    ci_series = next(s for s in catalog["series"] if s["key"] == "causal_inference")
    ci_count = sum(len(ch["videos"]) for ch in ci_series["chapters"])
    micro_series = next(s for s in catalog["series"] if s["key"] == "micro_theory")
    bt = next(c for c in catalog["coursework"] if c["key"] == "backtest_market")

    ci_target = module_links.get("causal_inference") or ci_series["playlist_url"]
    micro_target = module_links.get("micro_banking") or micro_series["playlist_url"]
    quant_target = module_links.get("quant_coursework") or bt["url"]

    lines = [
        "🏛 <b>ZHAOYI CHEN · ECONOMICS &amp; QUANT ACADEMY</b>",
        "<i>经济学、因果推断、微观理论与量化金融学习主页 (EN / 中文)</i>",
        "",
        f"Welcome! I'm <b>{html.escape(p['name'])}</b>. This channel is my open course directory &amp; live notification feed — featuring <b>{total_videos} lecture videos</b>, <b>LaTeX Beamer decks</b>, and <b>4 interactive coursework labs</b>.",
        "",
        "🗂 <b>COURSE &amp; VIDEO DIRECTORY · 课程与项目总览</b>",
        (
            "<blockquote>"
            f"<b>01 · <a href=\"{html.escape(ci_target)}\">Causal Inference ({ci_count} Videos + 5 Beamer Decks)</a></b>\n"
            "Potential Outcomes · RCT · Selection &amp; Coding · IV · DiD · RDD\n\n"
            f"<b>02 · <a href=\"{html.escape(micro_target)}\">Microeconomic Theory &amp; Banking Models</a></b>\n"
            "Preference &amp; Choice Video Series · Freixas &amp; Rochet Ch. 1–9 Interactive Lab\n\n"
            f"<b>03 · <a href=\"{html.escape(quant_target)}\">Quant Finance &amp; Coursework Projects</a></b>\n"
            "TradingView/QuantConnect/VectorBT Lab · 10-Step Financial Engineering"
            "</blockquote>"
        ),
        "",
        "🔔 <b>Auto-Notifications:</b> Every new video on <code>@michaelchen4098</code> is posted here automatically with chapter timestamps &amp; slide links.",
        "",
        "🧭 <b>Filter by Topic Hashtag (点击标签分类浏览):</b>",
        "#start_here · #new_video · #videos · #coursework · #causal_inference · #micro_theory · #banking · #quant_finance · #slides · #quiz",
    ]

    body = "\n".join(lines)
    validate_telegram_html(body, max_visible_len=4096)

    buttons = {
        "inline_keyboard": [
            [
                {"text": f"🎬 01 · Causal Inference ({ci_count})", "url": ci_target},
                {"text": "📐 02 · Micro & Banking", "url": micro_target},
            ],
            [
                {"text": "📊 03 · Quant & Coursework", "url": quant_target},
                {"text": "📄 All Lecture Slides", "url": p["lectures_repo_url"]},
            ],
            [
                {"text": f"▶️ YouTube ({p['youtube_handle']})", "url": p["youtube_url"]},
                {"text": "🌐 Website & Notes", "url": p["website_url"]},
            ],
        ]
    }
    return body, buttons


def build_quiz_payload(catalog: dict[str, Any], index: int = 0) -> dict[str, Any]:
    quizzes = catalog.get("quizzes", [])
    q = quizzes[index % len(quizzes)]
    return {
        "question": q["question"],
        "options": [{"text": opt} for opt in q["options"]],
        "type": "quiz",
        "correct_option_id": q["correct_option_id"],
        "explanation": q["explanation"],
        "is_anonymous": True,
    }

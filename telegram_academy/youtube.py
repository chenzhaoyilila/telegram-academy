"""Zero-API-key YouTube RSS watcher, chapter timestamp deep-linker & Telegram card builder."""

from __future__ import annotations

import html
import json
import re
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from typing import Any

from .layout import validate_telegram_html

ATOM_NS = {
    "atom": "http://www.w3.org/2005/Atom",
    "yt": "http://www.youtube.com/xml/schemas/2015",
    "media": "http://search.yahoo.com/mrss/",
}

RAW_RECORDING_PATTERNS = (
    re.compile(r"^\s*recording\s+the\s+courses\b", re.IGNORECASE),
    re.compile(r"^\s*live\s+stream\b", re.IGNORECASE),
    re.compile(r"\bediting\s+videos\s*$", re.IGNORECASE),
)

TIMESTAMP_RE = re.compile(r"^(\s*(?:[-•*]\s*)?)((?:\d{1,2}:)?\d{1,2}:\d{2})\b(.*)$")
VIDEO_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")


@dataclass(frozen=True)
class YouTubeVideo:
    video_id: str
    title: str
    published: str
    updated: str = ""
    description: str = ""
    thumbnail_url: str = ""
    author: str = "Zhaoyi Chen"

    @property
    def watch_url(self) -> str:
        return f"https://www.youtube.com/watch?v={self.video_id}"

    @property
    def short_url(self) -> str:
        return f"https://youtu.be/{self.video_id}"


def extract_video_id(raw: str) -> str:
    """Extracts an 11-char YouTube video ID from a raw ID, watch URL, or youtu.be URL."""
    s = raw.strip()
    if VIDEO_ID_RE.match(s):
        return s
    parsed = urllib.parse.urlparse(s)
    if parsed.hostname in ("youtu.be", "www.youtu.be"):
        candidate = parsed.path.strip("/").split("/")[0]
        if VIDEO_ID_RE.match(candidate):
            return candidate
    if parsed.hostname and "youtube.com" in parsed.hostname:
        qs = urllib.parse.parse_qs(parsed.query)
        if "v" in qs and VIDEO_ID_RE.match(qs["v"][0]):
            return qs["v"][0]
        parts = [p for p in parsed.path.split("/") if p]
        if len(parts) >= 2 and parts[0] in ("shorts", "embed", "live", "v") and VIDEO_ID_RE.match(parts[1]):
            return parts[1]
    raise ValueError(f"Could not extract 11-character YouTube video ID from: {raw!r}")


def is_raw_recording_stream(title: str) -> bool:
    """Returns True for unedited recording streams (e.g. 'Recording the courses')."""
    cleaned = (title or "").strip()
    if not cleaned:
        return True
    return any(pat.search(cleaned) for pat in RAW_RECORDING_PATTERNS)


def parse_youtube_feed_xml(xml_text: str) -> list[YouTubeVideo]:
    """Parses YouTube's official Atom/RSS XML feed into chronological YouTubeVideo items (oldest -> newest)."""
    root = ET.fromstring(xml_text)
    videos: list[YouTubeVideo] = []
    for entry in root.findall("atom:entry", ATOM_NS):
        vid_el = entry.find("yt:videoId", ATOM_NS)
        title_el = entry.find("atom:title", ATOM_NS)
        pub_el = entry.find("atom:published", ATOM_NS)
        upd_el = entry.find("atom:updated", ATOM_NS)
        author_el = entry.find("atom:author/atom:name", ATOM_NS)
        if vid_el is None or not vid_el.text or title_el is None:
            continue
        vid = vid_el.text.strip()
        title = (title_el.text or "").strip()
        published = (pub_el.text or "").strip() if pub_el is not None else ""
        updated = (upd_el.text or "").strip() if upd_el is not None else ""
        author = (author_el.text or "Zhaoyi Chen").strip() if author_el is not None else "Zhaoyi Chen"

        desc = ""
        thumb = f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg"
        mgroup = entry.find("media:group", ATOM_NS)
        if mgroup is not None:
            desc_el = mgroup.find("media:description", ATOM_NS)
            if desc_el is not None and desc_el.text:
                desc = desc_el.text.strip()
            thumb_el = mgroup.find("media:thumbnail", ATOM_NS)
            if thumb_el is not None and thumb_el.attrib.get("url"):
                thumb = thumb_el.attrib["url"]

        videos.append(
            YouTubeVideo(
                video_id=vid,
                title=title,
                published=published,
                updated=updated,
                description=desc,
                thumbnail_url=thumb,
                author=author,
            )
        )
    # Sort oldest -> newest so notifications post in chronological order
    videos.sort(key=lambda v: v.published or "")
    return videos


def fetch_channel_rss(channel_id: str, timeout: int = 20) -> list[YouTubeVideo]:
    url = f"https://www.youtube.com/feeds/videos.xml?channel_id={urllib.parse.quote(channel_id)}"
    req = urllib.request.Request(url, headers={"User-Agent": "TelegramAcademyBot/2.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        xml_text = resp.read().decode("utf-8", errors="replace")
    return parse_youtube_feed_xml(xml_text)


def fetch_video_by_id(video_id: str, channel_id: str | None = None) -> YouTubeVideo:
    """Resolves full metadata from channel RSS if recent, otherwise falls back to YouTube oEmbed."""
    if channel_id:
        try:
            for v in fetch_channel_rss(channel_id):
                if v.video_id == video_id:
                    return v
        except (urllib.error.URLError, ET.ParseError, TimeoutError, OSError):
            # Fall back cleanly to YouTube oEmbed endpoint
            channel_id = None
    oembed_url = (
        "https://www.youtube.com/oembed?format=json&url="
        + urllib.parse.quote(f"https://www.youtube.com/watch?v={video_id}", safe="")
    )
    req = urllib.request.Request(oembed_url, headers={"User-Agent": "TelegramAcademyBot/2.0"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return YouTubeVideo(
        video_id=video_id,
        title=data.get("title", f"Video {video_id}"),
        published="",
        description="",
        thumbnail_url=data.get("thumbnail_url") or f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg",
        author=data.get("author_name", "Zhaoyi Chen"),
    )


def resolve_best_thumbnail(video_id: str, fallback_url: str = "", probe_network: bool = True) -> str:
    """Selects the highest-resolution available 16:9 YouTube thumbnail URL."""
    default_hq = fallback_url or f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg"
    if not probe_network:
        return default_hq
    for variant in ("maxresdefault.jpg", "sddefault.jpg", "hqdefault.jpg"):
        candidate = f"https://i.ytimg.com/vi/{video_id}/{variant}"
        req = urllib.request.Request(candidate, method="HEAD", headers={"User-Agent": "TelegramAcademyBot/2.0"})
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                if resp.status == 200:
                    return candidate
        except (urllib.error.URLError, TimeoutError, OSError):
            continue
    return default_hq


def timestamp_to_seconds(ts: str) -> int:
    parts = [int(p) for p in ts.strip().split(":")]
    if len(parts) == 2:
        return parts[0] * 60 + parts[1]
    if len(parts) == 3:
        return parts[0] * 3600 + parts[1] * 60 + parts[2]
    return 0


def format_description_drawer(video: YouTubeVideo, max_chars: int = 420) -> str:
    """Formats YouTube description / chapter timeline into a collapsible Telegram HTML drawer."""
    desc = (video.description or "").strip()
    if not desc:
        return ""

    raw_lines = [ln.strip() for ln in desc.splitlines() if ln.strip()]
    rendered_lines: list[str] = []
    used_chars = 0

    for ln in raw_lines:
        if ln.lower() in ("timeline:", "timestamps:", "chapters:"):
            continue
        m = TIMESTAMP_RE.match(ln)
        if m:
            _, ts, rest = m.groups()
            rest_clean = rest.strip(" -–—:·")
            secs = timestamp_to_seconds(ts)
            ts_url = f"https://www.youtube.com/watch?v={video.video_id}&t={secs}s"
            visible_piece = f"⏱ {ts} · {rest_clean}" if rest_clean else f"⏱ {ts}"
            if used_chars + len(visible_piece) > max_chars:
                break
            html_line = f"⏱ <a href=\"{html.escape(ts_url)}\"><code>{html.escape(ts)}</code></a>"
            if rest_clean:
                html_line += f" · {html.escape(rest_clean)}"
            rendered_lines.append(html_line)
            used_chars += len(visible_piece) + 1
        else:
            if used_chars + len(ln) > max_chars:
                snippet = ln[: max(0, max_chars - used_chars - 1)].rstrip()
                if snippet:
                    rendered_lines.append(html.escape(snippet + "…"))
                break
            rendered_lines.append(html.escape(ln))
            used_chars += len(ln) + 1

        if len(rendered_lines) >= 10:
            break

    if not rendered_lines:
        return ""
    header = "<b>📑 Chapters &amp; Notes (点击时间戳直达章节)</b>\n"
    return "<blockquote expandable>" + header + "\n".join(rendered_lines) + "</blockquote>"


def classify_video(title: str, catalog: dict[str, Any]) -> dict[str, Any]:
    """Maps a video title to its course series, playlist, matching LaTeX slides, and hashtags."""
    low = title.lower()
    p = catalog["profile"]
    ci = next(s for s in catalog["series"] if s["key"] == "causal_inference")
    micro = next(s for s in catalog["series"] if s["key"] == "micro_theory")

    slides_url = p["lectures_repo_url"]
    slides_btn = "📄 Lecture Slides (GitHub)"

    if any(
        kw in low
        for kw in (
            "causal inference",
            "potential outcome",
            "randomized",
            "selection on observables",
            "doubly robust",
            "instrumental variable",
            "difference in differences",
            "regression discontinuity",
            "synthetic control",
            "sutva",
        )
    ):
        if any(k in low for k in ("difference in differences", "synthetic control", "panel", "time")):
            slides_url = "https://github.com/chenzhaoyilila/All-files-of-lectures/blob/main/SlidesCausalInference/Courses/CIAndTime.tex"
            slides_btn = "📄 Slides (CIAndTime.tex)"
        elif any(k in low for k in ("selection on observables", "doubly robust", "matching", "propensity")):
            slides_url = "https://github.com/chenzhaoyilila/All-files-of-lectures/blob/main/SlidesCausalInference/Courses/Selection.tex"
            slides_btn = "📄 Slides (Selection.tex)"
        elif any(k in low for k in ("instrumental", "randomized", "rct")):
            slides_url = "https://github.com/chenzhaoyilila/All-files-of-lectures/blob/main/SlidesCausalInference/Courses/Randomizaiton.tex"
            slides_btn = "📄 Slides (Randomizaiton.tex)"
        elif any(k in low for k in ("potential outcome", "framework", "dag")):
            slides_url = "https://github.com/chenzhaoyilila/All-files-of-lectures/blob/main/SlidesCausalInference/Courses/Framework.tex"
            slides_btn = "📄 Slides (Framework.tex)"
        else:
            slides_url = ci["slides_dir_url"]
            slides_btn = "📄 Causal Inference Slides"

        return {
            "series_key": "causal_inference",
            "badge": "Causal Inference · 因果推断",
            "playlist_url": ci["playlist_url"],
            "playlist_btn": "📚 Causal Inference Playlist",
            "slides_url": slides_url,
            "slides_btn": slides_btn,
            "hashtags": ["#new_video", "#videos", "#causal_inference", "#slides"],
        }

    if any(kw in low for kw in ("microeconomic", "preference", "choice", "game theory", "nash", "equilibrium")):
        return {
            "series_key": "micro_theory",
            "badge": "Microeconomic Theory · 微观经济理论",
            "playlist_url": micro["playlist_url"],
            "playlist_btn": "📚 Micro Theory Playlist",
            "slides_url": p["lectures_repo_url"],
            "slides_btn": "📄 Lecture Files",
            "hashtags": ["#new_video", "#videos", "#micro_theory", "#game_theory"],
        }

    if any(kw in low for kw in ("banking", "freixas", "rochet")):
        return {
            "series_key": "banking",
            "badge": "Microeconomics of Banking · 银行微观经济学",
            "playlist_url": p["youtube_url"],
            "playlist_btn": "▶️ YouTube Channel",
            "slides_url": "https://github.com/chenzhaoyilila/bankingmodel",
            "slides_btn": "🏦 Banking Models Repo",
            "hashtags": ["#new_video", "#videos", "#banking", "#coursework"],
        }

    if any(kw in low for kw in ("cfa", "finance", "backtest", "option", "black-scholes", "portfolio", "quant")):
        return {
            "series_key": "quant_finance",
            "badge": "Quantitative Finance & CFA · 量化金融",
            "playlist_url": p["youtube_url"],
            "playlist_btn": "▶️ YouTube Channel",
            "slides_url": "https://github.com/chenzhaoyilila/backtest_market",
            "slides_btn": "📈 Quant Backtest Lab",
            "hashtags": ["#new_video", "#videos", "#quant_finance", "#cfa_level1"],
        }

    return {
        "series_key": "general",
        "badge": "Course Update · 课程视频更新",
        "playlist_url": p["youtube_url"],
        "playlist_btn": "▶️ All Videos (@michaelchen4098)",
        "slides_url": p["lectures_repo_url"],
        "slides_btn": slides_btn,
        "hashtags": ["#new_video", "#videos", "#coursework"],
    }


def clean_video_display_title(raw_title: str) -> str:
    """Strips trailing YouTube SEO hashtags (e.g. '#causalinference #statistics') from titles."""
    cleaned = re.sub(r"(?:\s+#[A-Za-z0-9_]+)+\s*$", "", raw_title.strip())
    return cleaned or raw_title.strip()


def build_video_notification(
    video: YouTubeVideo,
    catalog: dict[str, Any],
    probe_thumbnail: bool = True,
) -> dict[str, Any]:
    """Builds a Telegram sendPhoto notification card (+ sendMessage fallback) for a YouTube video."""
    meta = classify_video(video.title, catalog)
    p = catalog["profile"]
    clean_title = clean_video_display_title(video.title)
    pub_date = video.published[:10] if len(video.published) >= 10 else ""
    date_part = f" · <code>{html.escape(pub_date)}</code>" if pub_date else ""

    drawer = format_description_drawer(video, max_chars=420)

    lines = [
        "🔔 <b>NEW YOUTUBE LECTURE · 新视频上线</b>",
        f"<i>{html.escape(meta['badge'])}</i>{date_part}",
        "",
        f"🎬 <b><a href=\"{html.escape(video.watch_url)}\">{html.escape(clean_title)}</a></b>",
    ]
    if drawer:
        lines.extend(["", drawer])
    lines.extend(
        [
            "",
            " ".join(meta["hashtags"]),
        ]
    )

    caption = "\n".join(lines)
    # Guarantee <=1024 visible chars for Telegram sendPhoto captions
    try:
        validate_telegram_html(caption, max_visible_len=1024)
    except ValueError:
        short_drawer = format_description_drawer(video, max_chars=180)
        fallback_lines = [
            "🔔 <b>NEW YOUTUBE LECTURE · 新视频上线</b>",
            f"<i>{html.escape(meta['badge'])}</i>{date_part}",
            "",
            f"🎬 <b><a href=\"{html.escape(video.watch_url)}\">{html.escape(clean_title)}</a></b>",
        ]
        if short_drawer:
            fallback_lines.extend(["", short_drawer])
        fallback_lines.extend(["", " ".join(meta["hashtags"])])
        caption = "\n".join(fallback_lines)
        validate_telegram_html(caption, max_visible_len=1024)

    buttons = {
        "inline_keyboard": [
            [
                {"text": "▶️ Watch on YouTube", "url": video.watch_url},
                {"text": meta["playlist_btn"], "url": meta["playlist_url"]},
            ],
            [
                {"text": meta["slides_btn"], "url": meta["slides_url"]},
                {"text": "🌐 Website & Notes", "url": p["website_url"]},
            ],
        ]
    }

    thumb = resolve_best_thumbnail(video.video_id, video.thumbnail_url, probe_network=probe_thumbnail)
    return {
        "video_id": video.video_id,
        "watch_url": video.watch_url,
        "photo_url": thumb,
        "caption": caption,
        "reply_markup": buttons,
        "series_key": meta["series_key"],
    }


def append_video_to_catalog(video: YouTubeVideo, catalog: dict[str, Any]) -> bool:
    """Adds a newly published lecture video to the matching catalog series if not already listed."""
    if is_raw_recording_stream(video.title):
        return False

    for s in catalog.get("series", []):
        for ch in s.get("chapters", []):
            for existing in ch.get("videos", []):
                if existing.get("id") == video.video_id:
                    return False

    meta = classify_video(video.title, catalog)
    series_key = meta["series_key"]
    target_series = next((s for s in catalog.get("series", []) if s["key"] == series_key), None)
    if target_series is None or not target_series.get("chapters"):
        return False

    total_eps = sum(len(ch.get("videos", [])) for ch in target_series["chapters"])
    next_ep = f"{total_eps + 1:02d}"
    short_title = clean_video_display_title(video.title)
    for prefix in ("Causal Inference:", "Microeconomic Theory:"):
        if short_title.lower().startswith(prefix.lower()):
            short_title = short_title[len(prefix) :].strip()

    target_series["chapters"][-1]["videos"].append(
        {
            "ep": next_ep,
            "id": video.video_id,
            "title": short_title or clean_video_display_title(video.title),
        }
    )
    return True

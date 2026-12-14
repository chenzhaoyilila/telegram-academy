"""Automated unit tests for Telegram Academy layout builder, state sync & YouTube RSS notifier."""

from __future__ import annotations

import copy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from telegram_academy.client import (
    TelegramClient,
    check_and_notify_youtube,
    load_state,
    normalize_chat_id,
    sync_channel_layout,
)
from telegram_academy.layout import (
    build_causal_inference_card,
    build_channel_description,
    build_master_hub_card,
    build_message_link,
    build_micro_banking_card,
    build_quant_coursework_card,
    build_quiz_payload,
    count_total_videos,
    load_catalog,
    validate_telegram_html,
)
from telegram_academy.youtube import (
    YouTubeVideo,
    append_video_to_catalog,
    build_video_notification,
    classify_video,
    extract_video_id,
    format_description_drawer,
    is_raw_recording_stream,
    parse_youtube_feed_xml,
)

SAMPLE_ATOM_XML = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns:yt="http://www.youtube.com/xml/schemas/2015"
      xmlns:media="http://search.yahoo.com/mrss/"
      xmlns="http://www.w3.org/2005/Atom">
 <title>ZhaoyiCJournal</title>
 <entry>
  <yt:videoId>aBt0Ke6Yt90</yt:videoId>
  <title>Recording the courses</title>
  <published>2026-12-09T11:52:24+00:00</published>
  <media:group>
   <media:thumbnail url="https://i2.ytimg.com/vi/aBt0Ke6Yt90/hqdefault.jpg"/>
   <media:description>Recording the courses and learn new things</media:description>
  </media:group>
 </entry>
 <entry>
  <yt:videoId>NEWVID12345</yt:videoId>
  <title>Causal Inference: Synthetic Control Method (Part 1) #causalinference</title>
  <published>2026-12-14T10:00:00+00:00</published>
  <media:group>
   <media:thumbnail url="https://i1.ytimg.com/vi/NEWVID12345/hqdefault.jpg"/>
   <media:description>Timeline:
00:00 Why DiD fails with a single treated unit
07:45 Constructing the donor pool weights
18:30 Key Takeaways &amp; R/Python implementation</media:description>
  </media:group>
 </entry>
</feed>
"""


class FakeTelegramClient(TelegramClient):
    def __init__(self) -> None:
        super().__init__(token="fake-token", dry_run=False)
        self.calls: list[tuple[str, dict]] = []
        self._next_id = 500

    def call(self, method: str, payload: dict | None = None) -> dict:
        payload = payload or {}
        self.calls.append((method, payload))
        if method == "getChat":
            return {"ok": True, "result": {"id": -1001234567890, "username": "zhaoyichen_lab", "title": "Zhaoyi Lab"}}
        if method in ("sendMessage", "sendPhoto", "sendPoll"):
            self._next_id += 1
            return {"ok": True, "result": {"message_id": self._next_id}}
        if method == "editMessageText":
            return {"ok": True, "result": {"message_id": payload["message_id"]}}
        return {"ok": True, "result": True}


class TestTelegramAcademy(unittest.TestCase):
    def setUp(self) -> None:
        self.catalog = load_catalog()

    def test_catalog_contains_all_videos_and_coursework(self) -> None:
        self.assertGreaterEqual(count_total_videos(self.catalog), 23)
        ci = next(s for s in self.catalog["series"] if s["key"] == "causal_inference")
        ci_videos = [v for ch in ci["chapters"] for v in ch["videos"]]
        self.assertEqual(len(ci_videos), 22)
        coursework_keys = {c["key"] for c in self.catalog["coursework"]}
        self.assertEqual(
            coursework_keys,
            {"bankingmodel", "backtest_market", "financial_engineering", "beamer_slides"},
        )

    def test_channel_description_within_255_chars(self) -> None:
        bio = build_channel_description(self.catalog)
        self.assertLessEqual(len(bio), 255)
        self.assertIn("https://chenzhaoyilila.github.io/", bio)
        self.assertIn("@michaelchen4098", bio)

    def test_all_layout_cards_valid_telegram_html_and_under_4096(self) -> None:
        links = {
            "causal_inference": "https://t.me/zhaoyichen_lab/101",
            "micro_banking": "https://t.me/zhaoyichen_lab/102",
            "quant_coursework": "https://t.me/zhaoyichen_lab/103",
        }
        cards = [
            build_causal_inference_card(self.catalog),
            build_micro_banking_card(self.catalog),
            build_quant_coursework_card(self.catalog),
            build_master_hub_card(self.catalog, module_links=links),
        ]
        for body, markup in cards:
            vis_len = validate_telegram_html(body, max_visible_len=4096)
            self.assertGreater(vis_len, 100)
            self.assertIn("inline_keyboard", markup)
            self.assertGreaterEqual(len(markup["inline_keyboard"]), 2)

        # Ensure expandable drawers and deep links are present
        ci_body, _ = cards[0]
        self.assertIn("<blockquote expandable>", ci_body)
        self.assertIn("https://youtu.be/hsMsyKwbI6E", ci_body)
        self.assertIn("https://youtu.be/-fY8he3YSCo", ci_body)
        hub_body, _ = cards[3]
        self.assertIn("https://t.me/zhaoyichen_lab/101", hub_body)

    def test_message_link_public_and_private(self) -> None:
        self.assertEqual(
            build_message_link("@zhaoyichen_lab", 42, -100999888777),
            "https://t.me/zhaoyichen_lab/42",
        )
        self.assertEqual(
            build_message_link("-100999888777", 42, -100999888777),
            "https://t.me/c/999888777/42",
        )
        self.assertEqual(normalize_chat_id("https://t.me/zhaoyichen_lab/"), "@zhaoyichen_lab")

    def test_youtube_xml_parsing_filtering_and_timeline_deeplinks(self) -> None:
        videos = parse_youtube_feed_xml(SAMPLE_ATOM_XML)
        self.assertEqual(len(videos), 2)
        self.assertTrue(is_raw_recording_stream(videos[0].title))
        self.assertFalse(is_raw_recording_stream(videos[1].title))

        drawer = format_description_drawer(videos[1])
        self.assertIn("t=465s", drawer)  # 07:45 = 465 seconds
        self.assertIn("t=1110s", drawer)  # 18:30 = 1110 seconds

        notif = build_video_notification(videos[1], self.catalog, probe_thumbnail=False)
        self.assertLessEqual(validate_telegram_html(notif["caption"], max_visible_len=1024), 1024)
        self.assertIn("CIAndTime.tex", notif["reply_markup"]["inline_keyboard"][1][0]["url"])

        meta_micro = classify_video("Microeconomic Theory: Utility Maximization", self.catalog)
        self.assertEqual(meta_micro["series_key"], "micro_theory")

    def test_extract_video_id_formats(self) -> None:
        self.assertEqual(extract_video_id("hsMsyKwbI6E"), "hsMsyKwbI6E")
        self.assertEqual(extract_video_id("https://www.youtube.com/watch?v=hsMsyKwbI6E&t=12s"), "hsMsyKwbI6E")
        self.assertEqual(extract_video_id("https://youtu.be/hsMsyKwbI6E?si=abc"), "hsMsyKwbI6E")

    def test_idempotent_layout_sync_and_youtube_auto_update(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            state_path = Path(tmp) / "state.json"
            cat_path = Path(tmp) / "catalog.json"
            cat = copy.deepcopy(self.catalog)
            state = {
                "youtube_channel_id": "UCe4MKftKv0lpvts3PjkYcAw",
                "notified_video_ids": [],
                "last_checked_at": None,
                "layout_messages": {},
            }

            client = FakeTelegramClient()
            # 1st run creates cards & pins hub
            rc1 = sync_channel_layout(client, "@zhaoyichen_lab", cat, state, state_path=state_path)
            self.assertEqual(rc1, 0)
            saved = load_state(state_path)
            self.assertIn("hub", saved["layout_messages"]["cards"])
            send_count_1 = sum(1 for m, _ in client.calls if m == "sendMessage")
            self.assertEqual(send_count_1, 4)

            # 2nd run edits existing cards in-place (zero new sendMessage calls!)
            client2 = FakeTelegramClient()
            rc2 = sync_channel_layout(client2, "@zhaoyichen_lab", cat, saved, state_path=state_path)
            self.assertEqual(rc2, 0)
            self.assertEqual(sum(1 for m, _ in client2.calls if m == "sendMessage"), 0)
            self.assertEqual(sum(1 for m, _ in client2.calls if m == "editMessageText"), 4)

            # YouTube check announces NEWVID12345, skips 'Recording the courses', and refreshes catalog in-place!
            parsed_feed = parse_youtube_feed_xml(SAMPLE_ATOM_XML)
            client3 = FakeTelegramClient()
            with patch("telegram_academy.client.fetch_channel_rss", return_value=parsed_feed):
                rc3 = check_and_notify_youtube(
                    client3,
                    "@zhaoyichen_lab",
                    cat,
                    saved,
                    include_recordings=False,
                    state_path=state_path,
                    catalog_path=cat_path,
                )
            self.assertEqual(rc3, 0)
            self.assertEqual(sum(1 for m, _ in client3.calls if m == "sendPhoto"), 1)
            final_state = load_state(state_path)
            self.assertIn("NEWVID12345", final_state["notified_video_ids"])
            self.assertNotIn("aBt0Ke6Yt90", final_state["notified_video_ids"])

    def test_append_video_and_quiz_rotation(self) -> None:
        cat = copy.deepcopy(self.catalog)
        added = append_video_to_catalog(
            YouTubeVideo(video_id="SYNTHCTRL01", title="Causal Inference: Synthetic Control", published="2026-12-14"),
            cat,
        )
        self.assertTrue(added)
        # Adding same video again is a no-op
        self.assertFalse(
            append_video_to_catalog(
                YouTubeVideo(
                    video_id="SYNTHCTRL01", title="Causal Inference: Synthetic Control", published="2026-12-14"
                ),
                cat,
            )
        )
        for idx in range(3):
            q = build_quiz_payload(cat, index=idx)
            self.assertEqual(q["type"], "quiz")
            self.assertEqual(len(q["options"]), 3)


if __name__ == "__main__":
    unittest.main()

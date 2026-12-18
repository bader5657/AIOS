"""Pengenal jenis foto from the web page (rencana Q1d, W1a bridge). No real data here."""
import asyncio
import sys
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_telegram_photo_kind import classifier, jpeg  # noqa: E402
from core.adapters.telegram.goods_receipt import PHOTO_TASKS  # noqa: E402
from core.adapters.telegram.photo_kind import LOOKING, WAITING, handle_photo_kind  # noqa: E402
from core.adapters.web.bridge import WAIT_SECONDS, Page, WebFile, uploaded  # noqa: E402


class WebPhotoKindTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        pace = patch("core.adapters.telegram.business_members.asyncio.sleep", AsyncMock())
        pace.start()
        self.addCleanup(pace.stop)
        WAITING.clear()

    async def test_a_photo_without_words_from_the_web_is_looked_at(self):
        page = Page()
        update, _ = uploaded(page, 7, WebFile(jpeg(), "foto.jpg", "image/jpeg"), "", None)
        found, http = classifier()
        self.assertTrue(page.waiting())  # Just sent: the page reloads itself until the bot answers.
        self.assertTrue(await handle_photo_kind(update, found))
        await asyncio.gather(*list(PHOTO_TASKS))
        self.assertEqual(page.entries[-2]["text"], LOOKING)
        self.assertEqual(page.entries[-1]["text"], "📷 Foto ini sepertinya bukti transfer")
        self.assertFalse(page.waiting())
        self.assertEqual(http.post.call_args.kwargs["json"]["model"], "qwen3.5:4b")
        self.assertIn("0123456789ab", WAITING)

    async def test_a_photo_with_words_is_not_looked_at(self):
        page = Page()
        update, _ = uploaded(page, 7, WebFile(jpeg(), "foto.jpg", "image/jpeg"), "baca nota", None)
        found, http = classifier()
        self.assertFalse(await handle_photo_kind(update, found))
        http.post.assert_not_called()

    def test_waiting_ends_after_twelve_minutes(self):
        page = Page()
        entry = page.add("bot", "Membaca foto nota. Tunggu saja, tidak perlu kirim ulang.")
        self.assertTrue(page.waiting(entry["at"] + 60))
        self.assertFalse(page.waiting(entry["at"] + WAIT_SECONDS + 1))
        page.add("aku", "halo")
        self.assertTrue(page.waiting(entry["at"] + 60))  # Only the bot's newest message counts.
        page.add("bot", "Selesai.")
        self.assertFalse(page.waiting(entry["at"] + 60))
        sent = page.add("aku", "📎 foto.jpg")
        self.assertTrue(page.waiting(sent["at"] + 5))
        self.assertFalse(page.waiting(sent["at"] + 61))


if __name__ == "__main__":
    unittest.main()

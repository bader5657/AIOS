"""Telegram side of the pengenal jenis foto (rencana Q1a). Test data only."""
import asyncio
import json
import os
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch

import httpx

from core.adapters.ollama_goods_reader import OllamaDeliveryNoteReader
from core.adapters.telegram import photo_kind as adapter
from core.adapters.telegram.photo_kind import (LocalKindReader, configured_photo_kinds,
                                               handle_photo_kind_callback, start_photo_kind)
from core.app.business_members import Reply
from core.app.photo_kind import KIND_INSTRUCTIONS, KIND_SCHEMA, LOOKING, Outcome

GOODS = {"AIOS_GOODS_RECEIPT_ENABLED": "1", "AIOS_GOODS_RECEIPT_DATABASE_URL": "host=uji"}
KEYS = {"AIOS_ANTHROPIC_API_KEY": "kunci-uji", "AIOS_AI_ROUTER_API_KEY": "kunci-uji",
        "AIOS_GOODS_RECEIPT_PHOTO_ENABLED": "1"}


def photo_update(caption=None, photo=True, **extra):
    file = SimpleNamespace(download_as_bytearray=AsyncMock(return_value=bytearray(b"gambar-uji")))
    size = SimpleNamespace(file_size=1000, get_file=AsyncMock(return_value=file))
    bot = SimpleNamespace(send_message=AsyncMock())
    message = SimpleNamespace(photo=[size] if photo else None, document=None, caption=caption, text=None,
                              forward_origin=None, sender_chat=None, via_bot=None, reply_text=AsyncMock(),
                              get_bot=lambda: bot)
    for key, value in extra.items():
        setattr(message, key, value)
    update = SimpleNamespace(message=message, effective_user=SimpleNamespace(id=42, is_bot=False),
                             effective_chat=SimpleNamespace(id=42, type="private"))
    return update, bot


class TelegramPhotoKindTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        pace = patch("core.adapters.telegram.business_members.asyncio.sleep", AsyncMock())
        pace.start()
        self.addCleanup(pace.stop)

    async def finish(self):
        await asyncio.gather(*list(adapter.TASKS))

    async def test_an_uncaptioned_photo_gets_a_guess_in_the_background(self):
        update, bot = photo_update()
        kinds = Mock()
        kinds.allowed.return_value = None
        kinds.recognize.return_value = Outcome((Reply(42, "🔎 Ini po. Benar?", (("✅ Ya", "fj:ya:x"),)),))
        self.assertTrue(start_photo_kind(update, kinds))
        await self.finish()
        update.message.reply_text.assert_awaited_once_with(LOOKING, parse_mode=None)
        self.assertEqual(kinds.recognize.call_args.args[1], b"gambar-uji")
        self.assertEqual(bot.send_message.await_args.args[1], "🔎 Ini po. Benar?")

    async def test_captioned_forwarded_or_text_messages_are_left_alone(self):
        kinds = Mock()
        for update, _ in (photo_update("barang masuk"), photo_update("apa saja"),
                          photo_update(forward_origin=object()), photo_update(photo=False)):
            self.assertFalse(start_photo_kind(update, kinds))
        update, _ = photo_update()
        self.assertFalse(start_photo_kind(update, None))
        kinds.recognize.assert_not_called()

    async def test_others_get_no_guess_and_nothing_is_downloaded(self):
        update, bot = photo_update()
        kinds = Mock()
        kinds.allowed.return_value = "Akses ditolak."
        self.assertTrue(start_photo_kind(update, kinds))
        await self.finish()
        update.message.photo[0].get_file.assert_not_awaited()
        update.message.reply_text.assert_not_awaited()
        bot.send_message.assert_not_awaited()

    async def test_a_button_press_answers_and_removes_the_keyboard(self):
        bot = SimpleNamespace(send_message=AsyncMock())
        query = SimpleNamespace(data="fj:ya:0123456789abcdef", answer=AsyncMock(),
                                message=SimpleNamespace(chat=SimpleNamespace(id=42, type="private")),
                                from_user=SimpleNamespace(id=42, is_bot=False), get_bot=lambda: bot,
                                edit_message_reply_markup=AsyncMock())
        kinds = Mock()
        kinds.press.return_value = Outcome((Reply(42, "PO. balas dengan: catat po"),))
        self.assertTrue(await handle_photo_kind_callback(SimpleNamespace(callback_query=query), kinds))
        self.assertEqual(bot.send_message.await_args.args[1], "PO. balas dengan: catat po")
        query.edit_message_reply_markup.assert_awaited_once()
        query.data = "ob:jalan:0123456789abcdef"
        self.assertFalse(await handle_photo_kind_callback(SimpleNamespace(callback_query=query), kinds))


class LocalOnlyTests(unittest.TestCase):
    """ATURAN KERAS: every photo is looked at only by the local AI (Ollama)."""

    def test_off_unless_both_flags(self):
        with patch.dict(os.environ, {**GOODS}, clear=True):
            self.assertIsNone(configured_photo_kinds())
        with patch.dict(os.environ, {"AIOS_PHOTO_KIND_ENABLED": "1"}, clear=True):
            self.assertIsNone(configured_photo_kinds())

    def test_local_reader_even_with_claude_and_ai_router_keys(self):
        with patch.dict(os.environ, {**GOODS, **KEYS, "AIOS_PHOTO_KIND_ENABLED": "1"}, clear=True), \
                patch("core.adapters.claude.ClaudeDeliveryNoteReader", side_effect=AssertionError("Claude")), \
                patch("core.adapters.ai_router_goods_reader.AiRouterDeliveryNoteReader",
                      side_effect=AssertionError("AI Router")):
            kinds = configured_photo_kinds()
        reader = kinds._reader
        self.assertIsInstance(reader, LocalKindReader)
        self.assertIsInstance(reader._ollama, OllamaDeliveryNoteReader)

    def test_a_remote_address_is_refused(self):
        with patch.dict(os.environ, {**GOODS, "AIOS_PHOTO_KIND_ENABLED": "1",
                                     "AIOS_PHOTO_KIND_OLLAMA_URL": "http://example.com:11434"}, clear=True):
            with self.assertRaises(ValueError):
                configured_photo_kinds()

    def test_the_photo_goes_only_to_the_local_ollama(self):
        sent = []

        def answer(request):
            sent.append(request)
            reading = {"judul": "", "jenis": "po", "yakin": True}
            return httpx.Response(200, json={"done": True, "message": {"content": json.dumps(reading)}})

        client = httpx.Client(transport=httpx.MockTransport(answer))
        from io import BytesIO
        from PIL import Image
        picture = BytesIO()
        Image.new("RGB", (20, 20), "white").save(picture, format="PNG")
        reader = LocalKindReader(OllamaDeliveryNoteReader(client=client))
        self.assertEqual(reader.read(picture.getvalue())["jenis"], "po")
        self.assertEqual(len(sent), 1)
        self.assertEqual(sent[0].url.host, "127.0.0.1")
        body = json.loads(sent[0].content)
        self.assertEqual(body["format"], KIND_SCHEMA)
        self.assertEqual(body["messages"][0]["content"], KIND_INSTRUCTIONS)

    def test_the_recognizer_never_imports_an_outside_reader(self):
        for path in ("core/adapters/telegram/photo_kind.py", "core/app/photo_kind.py"):
            source = Path(path).read_text()
            for name in ("claude", "ai_router", "anthropic"):
                self.assertNotIn(f"import {name}", source.lower(), path)
                self.assertNotIn(f".{name}", source.lower(), path)


if __name__ == "__main__":
    unittest.main()


class MainOrderTests(unittest.IsolatedAsyncioTestCase):
    async def test_the_photo_is_still_archived_as_before(self):
        from core.adapters.telegram import main
        update, _ = photo_update()
        update.edited_message = None
        update.message.message_id = 5
        kinds = Mock()
        context = SimpleNamespace(bot_data={"photo_kinds": kinds})
        archived = SimpleNamespace(register_handoff_ready=False)
        with patch.object(main, "CAPTURE_DISPATCHER"), \
                patch.object(main, "route_business", AsyncMock(return_value=False)), \
                patch.object(main, "handle_admin_brain", AsyncMock(return_value=False)), \
                patch.object(main, "start_photo_kind") as started, \
                patch.object(main, "ingest_telegram_message", AsyncMock(return_value=archived)) as ingest:
            await main.handle_update(update, context)
        started.assert_called_once_with(update, kinds)
        ingest.assert_awaited_once()

    async def test_its_buttons_are_routed(self):
        from core.adapters.telegram import main
        context = SimpleNamespace(bot_data={"photo_kinds": "kinds"})
        with patch.object(main, "handle_admin_brain_callback", AsyncMock(return_value=False)), \
                patch.object(main, "handle_photo_kind_callback", AsyncMock(return_value=True)) as pressed, \
                patch.object(main, "handle_members_callback", AsyncMock()) as members:
            await main.handle_callback("update", context)
        self.assertEqual(pressed.await_args.args[:2], ("update", "kinds"))
        self.assertTrue(callable(pressed.await_args.args[2]))  # main's business chain for [Jalankan]
        members.assert_not_awaited()


class JalankanTests(unittest.IsolatedAsyncioTestCase):
    """Rencana Q2: [Jalankan] = the person replying to the photo with an existing command."""

    def setUp(self):
        pace = patch("core.adapters.telegram.business_members.asyncio.sleep", AsyncMock())
        pace.start()
        self.addCleanup(pace.stop)

    async def press(self, outcome):
        bot = SimpleNamespace(send_message=AsyncMock())
        query = SimpleNamespace(data="fj:jalan:0123456789abcdef:0", answer=AsyncMock(),
                                message=SimpleNamespace(chat=SimpleNamespace(id=42, type="private"), message_id=9,
                                                        text="🧠 Maksud Anda:", reply_text=AsyncMock()),
                                from_user=SimpleNamespace(id=42, is_bot=False), get_bot=lambda: bot,
                                edit_message_reply_markup=AsyncMock())
        kinds = Mock()
        kinds.press.return_value = outcome
        routed = []

        async def route(update):
            routed.append(update)
            return True

        self.assertTrue(await handle_photo_kind_callback(SimpleNamespace(callback_query=query), kinds, route))
        return routed

    async def test_jalankan_routes_the_command_as_a_reply_to_the_photo(self):
        photo, _ = photo_update()
        routed = await self.press(Outcome(run="barang masuk", photo=photo.message))
        self.assertEqual(len(routed), 1)
        message = routed[0].message
        self.assertEqual((message.text, message.caption, message.photo), ("barang masuk", None, None))
        self.assertIs(message.reply_to_message, photo.message)
        self.assertEqual(message.message_id, 9)
        self.assertEqual(routed[0].effective_user.id, 42)

    async def test_nothing_is_routed_without_jalankan(self):
        self.assertEqual(await self.press(Outcome((Reply(42, "Dibatalkan."),))), [])

    def test_the_existing_readers_take_it_unchanged(self):
        from core.adapters.telegram import goods_receipt, purchase_order, sales
        from core.adapters.telegram.photo_kind import ReplyToPhoto
        from core.app.goods_receipt_form import input_kind
        from core.app.purchase_order import input_kind as po_kind
        photo, _ = photo_update()
        pressed = SimpleNamespace(message_id=9)
        user = SimpleNamespace(id=42)
        message = ReplyToPhoto(pressed, "barang masuk", user, photo.message)
        self.assertIs(goods_receipt._photo_source(message, input_kind(message.text)), photo.message)
        message = ReplyToPhoto(pressed, "catat po", user, photo.message)
        self.assertIs(purchase_order._photo_source(message, po_kind(message.text)), photo.message)
        message = ReplyToPhoto(pressed, "jual langsung", user, photo.message)
        self.assertEqual(sales._photo_source(message), (photo.message, True))
        message = ReplyToPhoto(pressed, "baca nota", user, photo.message)
        self.assertEqual(sales._photo_source(message), (photo.message, False))

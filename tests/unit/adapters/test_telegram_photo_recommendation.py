"""Rekomendasi tindakan (rencana Q2), Telegram side, with test data only."""
import asyncio
from contextlib import contextmanager
import os
import unittest
from unittest.mock import AsyncMock, Mock, patch

from test_telegram_customer_registration import callback
from test_telegram_purchase_order import photo_event
from core.adapters.telegram.goods_receipt import PHOTO_TASKS, PhotoReaders
from core.adapters.telegram.photo_recommendation import (
    LOOKING, configured_photo_recommendation, handle_photo_recommendation_callback, handle_unlabeled_photo,
    jalankan,
)
from core.app.business_members import Reply
from core.app.goods_receipt import Answer
from core.app.goods_receipt_photo import READING_INSTRUCTIONS
from core.app.photo_recommendation import CLASSIFY_SCHEMA, Recommender
from core.app.sales_photo import SALES_READING_SCHEMA

SJ_READING = {"supplier": "PT. Contoh Kemas Uji", "document_number": "SJ-UJI-1", "date_text": "01-12-2026",
              "unclear": [], "items": [{"name": "SH EF 700x565 K125/M125/M125", "quantity_text": "100 lembar",
                                        "packing_text": ""}]}
NOTA_READING = {"customer": "Toko Uji Satu", "place": "", "date_text": "", "total_text": "", "unclear": [],
                "items": [{"name_text": "Inner Uji Merah", "quantity_text": "2 kodi", "price_text": "",
                           "total_text": "", "coli_text": "", "per_coli_text": ""}]}
PREVIEW = "Periksa barang masuk\nKirim: konfirmasi_barang " + "b" * 48


class FakeTx:
    def owner(self):
        return (7, True)

    def active_member(self, user_id):
        return None

    def sales_ready(self):
        return True

    def suppliers(self):
        return [(1, "PT. Contoh Kemas Uji"), (2, "CV Sumber Uji")]

    def find_supplier(self, name):
        return next((s for s in self.suppliers() if s[1].casefold() == name.casefold()), None)

    def customers(self):
        return [(1, "Toko Uji Satu", "Kota A"), (2, "CV Sumber Uji", "Kota C")]

    def products(self):
        return [(1, "Inner Uji Merah", None, None)]

    def stock(self):
        return [("SH EF 700x565 K125/M125/M125", 10, "sheet")]


def recommender():
    @contextmanager
    def transactions():
        yield FakeTx()
    return Recommender(transactions)


def readers(kind):
    slow, fast = Mock(), Mock()

    def local(image, instructions=READING_INSTRUCTIONS, schema=None, request=None):
        if schema == CLASSIFY_SCHEMA:
            return {"jenis": kind}
        return NOTA_READING if schema == SALES_READING_SCHEMA else SJ_READING
    slow.read.side_effect = local
    # A photo without a caption may be a bank paper guessed wrong: never the paid reader.
    fast.read.side_effect = AssertionError("an unlabeled photo never goes to the paid reader")
    return PhotoReaders(slow, fast), slow, fast


class TelegramPhotoRecommendationTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        pace = patch("core.adapters.telegram.business_members.asyncio.sleep", AsyncMock())
        pace.start()
        self.addCleanup(pace.stop)

    async def look(self, event, services):
        started = handle_unlabeled_photo(event, services)
        await asyncio.gather(*list(PHOTO_TASKS))
        return started

    def services(self, kind, **more):
        reader, slow, fast = readers(kind)
        goods = Mock()
        goods.handle.return_value = Answer(PREVIEW)
        services = {"photo_recommendation": recommender(), "goods_photo_reader": reader, "goods_receipt": goods}
        services.update(more)
        return services, slow, fast, goods

    async def test_surat_jalan_without_caption_gets_barang_masuk_with_jalankan(self):
        event, bot, _ = photo_event(caption=None)
        services, slow, fast, goods = self.services("surat_jalan")
        self.assertTrue(await self.look(event, services))
        # The kind and the paper are both read by the local AI only.
        self.assertEqual(slow.read.call_args_list[0].kwargs["schema"], CLASSIFY_SCHEMA)
        self.assertEqual(slow.read.call_count, 2)
        fast.read.assert_not_called()
        actor, message_id, form = goods.handle.call_args.args
        self.assertEqual((actor.user_id, message_id), (7, 10))
        self.assertIn("Supplier: PT. Contoh Kemas Uji", form)
        self.assertEqual(event.message.reply_text.call_args_list[0].args[0], LOOKING)
        texts = [call.args[1] for call in bot.send_message.await_args_list]
        self.assertTrue(any("Rekomendasi: catat barang masuk" in text for text in texts))
        markup = bot.send_message.await_args_list[-1].kwargs["reply_markup"]
        first = markup.inline_keyboard[0][0]
        self.assertEqual((first.text, first.callback_data), ("▶️ Jalankan", "bm:" + "b" * 48))
        self.assertIn("Tekan Jalankan untuk mencatat", texts[-1])

    async def test_bank_paper_is_never_read_further(self):
        event, bot, _ = photo_event(caption=None)
        services, slow, fast, goods = self.services("bukti_transfer")
        self.assertTrue(await self.look(event, services))
        fast.read.assert_not_called()
        self.assertEqual(slow.read.call_count, 1)
        goods.handle.assert_not_called()
        self.assertIn("bukti transfer", bot.send_message.await_args.args[1])

    async def test_nota_goes_to_the_sales_preview_with_jalankan(self):
        event, bot, _ = photo_event(caption=None)
        sales = Mock()
        sales.prepare_read.return_value = [Reply(7, "Pesanan:"), Reply(7, "Periksa pesanan dari foto:", (
            ("✅ Simpan", "jn:" + "c" * 32), ("❌ Batal", "jnx:" + "c" * 32)))]
        services, slow, fast, goods = self.services("nota", sales=sales)
        self.assertTrue(await self.look(event, services))
        actor, form, notes, written = sales.prepare_read.call_args.args
        self.assertIn("Pelanggan: Toko Uji Satu (Kota A)", form)
        buttons = bot.send_message.await_args_list[-1].kwargs["reply_markup"].inline_keyboard[0]
        self.assertEqual([(b.text, b.callback_data) for b in buttons],
                         [("▶️ Jalankan", "jn:" + "c" * 32), ("❌ Batal", "jnx:" + "c" * 32)])

    async def test_unknown_name_asks_first_and_a_press_shows_the_preview(self):
        event, bot, _ = photo_event(caption=None)
        services, slow, fast, goods = self.services("surat_jalan")
        slow.read.side_effect = lambda image, **kw: ({"jenis": "surat_jalan"} if kw.get("schema") == CLASSIFY_SCHEMA
                                                     else dict(SJ_READING, supplier="PT Contoh Kemas"))
        self.assertTrue(await self.look(event, services))
        goods.handle.assert_not_called()
        question = bot.send_message.await_args_list[-1]
        self.assertIn("tidak ada di daftar supplier", question.args[1])
        data = question.kwargs["reply_markup"].inline_keyboard[0][0].callback_data
        press, query, press_bot = callback(data, message_id=12, user_id=7)
        query.message.chat.id = 7
        self.assertTrue(await handle_photo_recommendation_callback(press, services))
        await asyncio.gather(*list(PHOTO_TASKS))
        actor, message_id, form = goods.handle.call_args.args
        self.assertEqual(message_id, 12)
        self.assertIn("Supplier: PT. Contoh Kemas Uji", form)
        query.edit_message_reply_markup.assert_awaited()

    async def test_captioned_photos_and_a_switched_off_feature_are_left_alone(self):
        event, _, _ = photo_event(caption="barang masuk")
        services, *_ = self.services("surat_jalan")
        self.assertFalse(await self.look(event, services))
        event, _, _ = photo_event(caption=None)
        self.assertFalse(await self.look(event, dict(services, photo_recommendation=None)))
        event, _, _ = photo_event(caption=None)
        event.message.forward_origin = object()
        self.assertFalse(await self.look(event, services))

    async def test_people_without_a_role_get_only_the_archive_answer(self):
        event, bot, _ = photo_event(caption=None)
        event.effective_user.id = 99
        services, slow, fast, goods = self.services("surat_jalan")
        self.assertTrue(await self.look(event, services))
        slow.read.assert_not_called()
        event.message.reply_text.assert_not_called()
        bot.send_message.assert_not_called()

    async def test_karyawan_po_is_not_read(self):
        event, bot, _ = photo_event(caption=None)
        orders = Mock()
        orders.authorized.return_value = False
        services, slow, fast, goods = self.services("po", purchase_order=orders)
        self.assertTrue(await self.look(event, services))
        self.assertEqual(slow.read.call_count, 1)  # the kind only
        orders.prepare_read.assert_not_called()
        self.assertIn("PO hanya dicatat oleh Owner dan Admin", bot.send_message.await_args.args[1])

    async def test_too_many_items_gives_the_split_advice(self):
        event, bot, _ = photo_event(caption=None)
        services, slow, fast, goods = self.services("surat_jalan")
        many = dict(SJ_READING, items=SJ_READING["items"] * 40)
        slow.read.side_effect = lambda image, **kw: ({"jenis": "surat_jalan"} if kw.get("schema") == CLASSIFY_SCHEMA
                                                     else many)
        self.assertTrue(await self.look(event, services))
        self.assertEqual(slow.read.call_count, 2)
        self.assertIn("berisi 40 barang", bot.send_message.await_args.args[1])
        goods.handle.assert_not_called()

    async def test_other_callbacks_are_not_ours(self):
        event, _, _ = callback("bm:" + "a" * 48)
        self.assertFalse(await handle_photo_recommendation_callback(event, {}))

    async def test_main_still_archives_and_answers_before_the_look(self):
        from types import SimpleNamespace
        from core.adapters.telegram import main
        event, bot, _ = photo_event(caption=None)
        services, slow, fast, goods = self.services("surat_jalan")
        ingestion = SimpleNamespace(register_handoff_ready=True, input_type=SimpleNamespace(value="image"),
                                    stored_path="/arsip/uji.jpg", manifest_path=None, metadata=None)
        context = SimpleNamespace(bot_data=services)
        with patch.object(main, "ingest_telegram_message", AsyncMock(return_value=ingestion)) as ingest, \
                patch.object(main, "route_business", AsyncMock(return_value=False)), \
                patch.object(main.CAPTURE_DISPATCHER, "submit"):
            await main.handle_update(event, context)
            await asyncio.gather(*list(PHOTO_TASKS))
        ingest.assert_awaited_once()
        texts = [call.args[0] for call in event.message.reply_text.call_args_list]
        self.assertIn("AIOS menerima input", texts[0])
        self.assertEqual(texts[1], LOOKING)
        goods.handle.assert_called_once()

    async def test_main_does_not_look_at_a_photo_that_was_not_archived(self):
        from types import SimpleNamespace
        from core.adapters.telegram import main
        event, bot, _ = photo_event(caption=None)
        services, slow, fast, goods = self.services("surat_jalan")
        ingestion = SimpleNamespace(register_handoff_ready=False, stored_path=None)
        with patch.object(main, "ingest_telegram_message", AsyncMock(return_value=ingestion)), \
                patch.object(main, "route_business", AsyncMock(return_value=False)), \
                patch.object(main.CAPTURE_DISPATCHER, "submit"):
            await main.handle_update(event, SimpleNamespace(bot_data=services))
            await asyncio.gather(*list(PHOTO_TASKS))
        slow.read.assert_not_called()

    async def test_main_without_the_feature_answers_exactly_as_before(self):
        from types import SimpleNamespace
        from core.adapters.telegram import main
        event, bot, _ = photo_event(caption=None)
        services, slow, fast, goods = self.services("surat_jalan")
        services["photo_recommendation"] = None
        ingestion = SimpleNamespace(register_handoff_ready=True, input_type=SimpleNamespace(value="image"),
                                    stored_path="/arsip/uji.jpg", manifest_path=None, metadata=None)
        with patch.object(main, "ingest_telegram_message", AsyncMock(return_value=ingestion)), \
                patch.object(main, "route_business", AsyncMock(return_value=False)), \
                patch.object(main.CAPTURE_DISPATCHER, "submit"):
            await main.handle_update(event, SimpleNamespace(bot_data=services))
            await asyncio.gather(*list(PHOTO_TASKS))
        self.assertEqual(event.message.reply_text.await_count, 1)
        slow.read.assert_not_called()
        bot.send_message.assert_not_called()

    def test_jalankan_keeps_the_button_data(self):
        reply = jalankan(Reply(7, "tetap tekan Simpan", ((("✅ Simpan", "po:x"), ("❌ Batal", "pox:x")),)))
        self.assertEqual(reply.buttons, ((("▶️ Jalankan", "po:x"), ("❌ Batal", "pox:x")),))
        self.assertEqual(reply.text, "tetap tekan Jalankan")

    def test_configuration_flag(self):
        with patch.dict(os.environ, {"AIOS_PHOTO_RECOMMENDATION_ENABLED": "0", "AIOS_GOODS_RECEIPT_ENABLED": "1"}):
            self.assertIsNone(configured_photo_recommendation())
        with patch.dict(os.environ, {"AIOS_PHOTO_RECOMMENDATION_ENABLED": "1", "AIOS_GOODS_RECEIPT_ENABLED": "1",
                                     "AIOS_GOODS_RECEIPT_DATABASE_URL": "postgresql://uji"}):
            self.assertIsInstance(configured_photo_recommendation(), Recommender)


if __name__ == "__main__":
    unittest.main()

"""Rekomendasi tindakan (rencana Q2), Telegram side, with test data only.

Photos come here from the pengenal jenis foto (Q1) after Ya, carrying the caption of the chosen kind."""
import asyncio
from contextlib import contextmanager
import os
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch

from test_telegram_customer_registration import callback
from test_telegram_purchase_order import photo_event
from core.adapters.ai_router_goods_reader import RouterUnavailable
from core.adapters.telegram.goods_receipt import PHOTO_TASKS, PhotoReaders
from core.adapters.telegram.photo_kind import CaptionedPhoto
from core.adapters.telegram.photo_recommendation import (
    configured_photo_recommendation, handle_photo_recommendation_callback, handle_recommended_photo, jalankan,
)
from core.app.business_members import Reply
from core.app.goods_receipt import Answer
from core.app.goods_receipt_photo import READING_INSTRUCTIONS
from core.app.photo_recommendation import Recommender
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
        return ("karyawan", "Uji") if user_id == 8 else None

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


def reading(image, instructions=READING_INSTRUCTIONS, schema=None, request=None):
    return NOTA_READING if schema == SALES_READING_SCHEMA else SJ_READING


def after_ya(caption, user_id=7):
    """The photo as Q1 hands it on after Ya: the original message with the chosen kind's caption."""
    event, bot, photo = photo_event(caption=None)
    event.effective_user.id = user_id
    event.effective_chat.id = user_id
    message = CaptionedPhoto(event.message, caption, event.effective_user)
    return SimpleNamespace(message=message, effective_user=event.effective_user,
                           effective_chat=event.effective_chat), bot


class TelegramPhotoRecommendationTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        pace = patch("core.adapters.telegram.business_members.asyncio.sleep", AsyncMock())
        pace.start()
        self.addCleanup(pace.stop)

    async def take(self, event, services):
        taken = await handle_recommended_photo(event, services)
        await asyncio.gather(*list(PHOTO_TASKS))
        return taken

    def services(self, **more):
        slow, fast = Mock(), Mock()
        slow.read.side_effect = reading
        fast.read.side_effect = reading
        goods = Mock()
        goods.handle.return_value = Answer(PREVIEW)
        services = {"photo_recommendation": recommender(), "goods_photo_reader": PhotoReaders(slow, fast),
                    "goods_receipt": goods}
        services.update(more)
        return services, slow, fast, goods

    async def test_surat_jalan_after_ya_gets_barang_masuk_with_jalankan(self):
        event, bot = after_ya("barang masuk")
        services, slow, fast, goods = self.services()
        self.assertTrue(await self.take(event, services))
        # The person named the paper, so it is read as with that caption: the fast reader first.
        self.assertEqual(fast.read.call_count, 1)
        slow.read.assert_not_called()
        actor, message_id, form = goods.handle.call_args.args
        self.assertEqual((actor.user_id, message_id), (7, 10))
        self.assertIn("Supplier: PT. Contoh Kemas Uji", form)
        texts = [call.args[1] for call in bot.send_message.await_args_list]
        self.assertIn("Membaca isi foto surat jalan", texts[0])
        self.assertTrue(any("Rekomendasi: catat barang masuk" in text for text in texts))
        first = bot.send_message.await_args_list[-1].kwargs["reply_markup"].inline_keyboard[0][0]
        self.assertEqual((first.text, first.callback_data), ("▶️ Jalankan", "bm:" + "b" * 48))
        self.assertIn("Tekan Jalankan untuk mencatat", texts[-1])

    async def test_nota_goes_to_the_sales_preview_with_jalankan(self):
        event, bot = after_ya("baca nota")
        sales = Mock()
        sales.prepare_read.return_value = [Reply(7, "Pesanan:"), Reply(7, "Periksa pesanan dari foto:", (
            ("✅ Simpan", "jn:" + "c" * 32), ("❌ Batal", "jnx:" + "c" * 32)))]
        services, slow, fast, goods = self.services(sales=sales)
        self.assertTrue(await self.take(event, services))
        actor, form, notes, written = sales.prepare_read.call_args.args
        self.assertIn("Pelanggan: Toko Uji Satu (Kota A)", form)
        buttons = bot.send_message.await_args_list[-1].kwargs["reply_markup"].inline_keyboard[0]
        self.assertEqual([(b.text, b.callback_data) for b in buttons],
                         [("▶️ Jalankan", "jn:" + "c" * 32), ("❌ Batal", "jnx:" + "c" * 32)])

    async def test_fast_reader_failure_falls_back_to_local_ai(self):
        event, bot = after_ya("barang masuk")
        services, slow, fast, goods = self.services()
        fast.read.side_effect = RouterUnavailable("HTTP error", status=500)
        self.assertTrue(await self.take(event, services))
        self.assertEqual(slow.read.call_count, 1)
        goods.handle.assert_called_once()

    async def test_unknown_name_asks_first_and_a_press_shows_the_preview(self):
        event, bot = after_ya("barang masuk")
        services, slow, fast, goods = self.services()
        fast.read.side_effect = lambda image, **kw: dict(SJ_READING, supplier="PT Contoh Kemas")
        self.assertTrue(await self.take(event, services))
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

    async def test_karyawan_po_is_not_read(self):
        event, bot = after_ya("catat po", user_id=8)
        orders = Mock()
        orders.authorized.return_value = False
        services, slow, fast, goods = self.services(purchase_order=orders)
        self.assertTrue(await self.take(event, services))
        fast.read.assert_not_called()
        slow.read.assert_not_called()
        orders.prepare_read.assert_not_called()
        self.assertIn("PO hanya dicatat oleh Owner dan Admin", bot.send_message.await_args.args[1])

    async def test_too_many_items_gives_the_split_advice(self):
        event, bot = after_ya("barang masuk")
        services, slow, fast, goods = self.services()
        fast.read.side_effect = lambda image, **kw: dict(SJ_READING, items=SJ_READING["items"] * 40)
        self.assertTrue(await self.take(event, services))
        slow.read.assert_not_called()  # not read again
        self.assertIn("berisi 40 barang", bot.send_message.await_args.args[1])
        goods.handle.assert_not_called()

    async def test_people_without_a_role_are_refused_before_reading(self):
        event, bot = after_ya("barang masuk", user_id=99)
        services, slow, fast, goods = self.services()
        self.assertTrue(await self.take(event, services))
        fast.read.assert_not_called()
        self.assertEqual(bot.send_message.await_args.args[1], "Akses ditolak.")

    async def test_other_photos_and_a_switched_off_feature_are_left_to_q1(self):
        services, *_ = self.services()
        event, _ = after_ya("bukti transfer")
        self.assertFalse(await self.take(event, services))
        event, _ = after_ya("barang masuk")
        self.assertFalse(await self.take(event, dict(services, photo_recommendation=None)))

    async def test_other_callbacks_are_not_ours(self):
        event, _, _ = callback("bm:" + "a" * 48)
        self.assertFalse(await handle_photo_recommendation_callback(event, {}))

    async def test_main_sends_q1_ya_here_when_on_and_to_the_reader_when_off(self):
        from core.adapters.telegram import main
        services, *_ = self.services()
        event, _ = after_ya("barang masuk")
        with patch.object(main, "handle_recommended_photo", AsyncMock(return_value=True)) as recommended, \
                patch.object(main, "route_business", AsyncMock(return_value=True)) as business:
            self.assertTrue(await main.route_photo(event, SimpleNamespace(bot_data=services)))
            recommended.assert_awaited_once()
            business.assert_not_awaited()
        with patch.object(main, "route_business", AsyncMock(return_value=True)) as business:
            self.assertTrue(await main.route_photo(event, SimpleNamespace(
                bot_data=dict(services, photo_recommendation=None))))
            business.assert_awaited_once()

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

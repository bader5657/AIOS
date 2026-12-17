import asyncio
import threading
import os
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from test_telegram_customer_registration import callback, update
from core.app.business_members import Reply
from core.adapters.ai_router_goods_reader import RouterUnavailable
from core.adapters.claude import ClaudeDeliveryNoteReader, ClaudeUnavailable
from core.adapters.telegram.customer_registration import handle_customer_callback
from core.adapters.telegram.goods_receipt import (
    CANCEL_DATA,
    PHOTO_TASKS,
    PhotoReaders,
    configured_goods_photo_reader,
    configured_goods_receipt,
    handle_goods_callback,
    handle_goods_receipt,
)

TOKEN = "cd" * 24
FORM = "Supplier: A\nBarang:\nLem; 1 kg"


class TelegramGoodsReceiptTests(unittest.IsolatedAsyncioTestCase):
    async def test_unrelated_text_is_left_for_other_routes(self):
        for text in ("halo", "catat pelanggan", "status"):
            event = update(text)
            self.assertFalse(await handle_goods_receipt(event, Mock()))
            event.message.reply_text.assert_not_called()

    async def test_disabled_is_terminal_and_does_not_open_database(self):
        for text in ("catat barang masuk", "stok", FORM):
            event = update(text)
            self.assertTrue(await handle_goods_receipt(event, None))
            self.assertIn("barang masuk belum diaktifkan", event.message.reply_text.call_args.args[0])

    async def test_transport_passes_numeric_identity_and_exact_text(self):
        event = update(FORM)
        service = Mock()
        service.handle.return_value = "ok"
        self.assertTrue(await handle_goods_receipt(event, service))
        actor, message_id, text = service.handle.call_args.args
        self.assertEqual((actor.user_id, actor.chat_id, actor.chat_type, actor.is_bot), (42, 42, "private", False))
        self.assertEqual((message_id, text), (10, FORM))
        event.message.reply_text.assert_awaited_once_with("ok", parse_mode=None)

    async def test_forwarded_and_anonymous_senders_never_reach_service(self):
        for field in ("forward_origin", "sender_chat", "via_bot"):
            event = update(FORM)
            setattr(event.message, field, object())
            service = Mock()
            await handle_goods_receipt(event, service)
            service.handle.assert_not_called()
            self.assertEqual(event.message.reply_text.call_args.args[0], "Akses ditolak.")

    async def test_preview_is_offered_as_prefixed_buttons_without_token_text(self):
        event = update(FORM)
        service = Mock()
        service.handle.return_value = "Periksa barang masuk:\nKirim: konfirmasi_barang " + TOKEN
        await handle_goods_receipt(event, service)
        call = event.message.reply_text.await_args
        self.assertNotIn(TOKEN, call.args[0])
        self.assertIn("Tekan Simpan", call.args[0])
        row = call.kwargs["reply_markup"].inline_keyboard[0]
        self.assertEqual((row[0].callback_data, row[1].callback_data), ("bm:" + TOKEN, CANCEL_DATA))
        self.assertLessEqual(len(row[0].callback_data.encode()), 64)

    async def test_failure_does_not_claim_success_or_leak_details(self):
        event = update(FORM)
        service = Mock()
        service.handle.side_effect = RuntimeError("password=secret host=db")
        await handle_goods_receipt(event, service)
        reply = event.message.reply_text.call_args.args[0]
        self.assertNotIn("secret", reply)
        self.assertIn("belum dapat dipastikan", reply)

    async def test_edit_of_a_goods_form_invalidates_only_through_goods(self):
        message = SimpleNamespace(text=FORM, message_id=10, forward_origin=None,
                                  sender_chat=None, via_bot=None, reply_text=AsyncMock())
        event = update(FORM, message=None, edited_message=message)
        service = Mock()
        service.invalidate_edit.return_value = "Edit tidak disimpan."
        self.assertTrue(await handle_goods_receipt(event, service))
        service.invalidate_edit.assert_called_once()
        service.handle.assert_not_called()
        other = SimpleNamespace(text="halo", message_id=11, reply_text=AsyncMock())
        service.invalidate_edit.return_value = None  # not a stored goods draft
        self.assertFalse(await handle_goods_receipt(update("halo", message=None, edited_message=other), service))
        self.assertEqual(service.invalidate_edit.call_args.args[1:], (11, True))
        other.reply_text.assert_not_called()

    async def test_draft_edited_into_non_form_text_is_still_cancelled(self):
        message = SimpleNamespace(text="Lem; 9 kg", message_id=10, reply_text=AsyncMock())
        service = Mock()
        service.invalidate_edit.return_value = "Edit tidak disimpan."
        self.assertTrue(await handle_goods_receipt(update("x", message=None, edited_message=message), service))
        self.assertEqual(service.invalidate_edit.call_args.args[1:], (10, True))
        message.reply_text.assert_awaited_once()
        service.handle.assert_not_called()
        # Disabled or failing goods never swallow an edit meant for customers.
        self.assertFalse(await handle_goods_receipt(update("x", message=None, edited_message=message), None))
        service.invalidate_edit.side_effect = RuntimeError("db down")
        self.assertFalse(await handle_goods_receipt(update("x", message=None, edited_message=message), service))

    async def test_save_button_maps_to_typed_confirmation_and_removes_keyboard(self):
        event, query, bot = callback("bm:" + TOKEN)
        service = Mock()
        service.handle.return_value = "Barang masuk tersimpan"
        self.assertTrue(await handle_goods_callback(event, service))
        actor, message_id, text = service.handle.call_args.args
        self.assertEqual((actor.user_id, message_id, text), (42, 11, "konfirmasi_barang " + TOKEN))
        bot.send_message.assert_awaited_once_with(42, "Barang masuk tersimpan", parse_mode=None)
        query.edit_message_reply_markup.assert_awaited_once_with(reply_markup=None)

    async def test_ganti_po_opens_choices_and_a_pick_sends_a_new_preview(self):
        from core.app.goods_receipt import Answer
        preview = Answer("Periksa barang masuk:\n1. PO\nKirim: konfirmasi_barang " + TOKEN)
        preview.choose = True
        event = update(FORM)
        service = Mock()
        service.handle.return_value = preview
        self.assertTrue(await handle_goods_receipt(event, service))
        markup = event.message.reply_text.await_args.kwargs["reply_markup"]
        self.assertEqual([[button.callback_data for button in row] for row in markup.inline_keyboard],
                         [["bm:" + TOKEN, CANCEL_DATA], ["bmpo:" + TOKEN]])
        choices = Answer("Pilih PO")
        choices.buttons = ((("✅ 1. PO 02-09-2026 · sisa 6.000 lembar", "pilih_po 0 0123456789abcdef0123456789abcdef-2"),),
                           (("1. Tanpa PO", "pilih_po 0 none"),),
                           (("➡️ Lembaran berikutnya (2 dst.)", "ganti_po " + TOKEN + " 1"),))
        service.handle.return_value = choices
        event, query, bot = callback("bmpo:" + TOKEN)
        self.assertTrue(await handle_goods_callback(event, service))
        self.assertEqual(service.handle.call_args.args[2], "ganti_po " + TOKEN)
        sent = bot.send_message.await_args.kwargs["reply_markup"]
        self.assertEqual([row[0].callback_data for row in sent.inline_keyboard],
                         ["bmp:0:0123456789abcdef0123456789abcdef-2", "bmp:0:none", "bmpo:" + TOKEN + ":1"])
        query.edit_message_reply_markup.assert_not_awaited()  # the preview keeps Simpan
        service.handle.return_value = preview
        event, query, bot = callback("bmp:0:none")
        self.assertTrue(await handle_goods_callback(event, service))
        self.assertEqual(service.handle.call_args.args[2], "pilih_po 0 none")
        self.assertIn("Tekan Simpan", bot.send_message.await_args.args[1])
        event, query, bot = callback("bmpo:" + TOKEN + ":1")
        self.assertTrue(await handle_goods_callback(event, service))
        self.assertEqual(service.handle.call_args.args[2], "ganti_po " + TOKEN + " 1")
        self.assertFalse(await handle_goods_callback(callback("bmp:0:../x")[0], service))

    async def test_member_save_sends_the_owner_notice_after_the_reply(self):
        from core.app.goods_receipt import Answer
        answer = Answer("Barang masuk tersimpan")
        answer.notices = (Reply(99, "ℹ️ Budi (Karyawan) mencatat barang masuk."),)
        event, query, bot = callback("bm:" + TOKEN)
        service = Mock()
        service.handle.return_value = answer
        self.assertTrue(await handle_goods_callback(event, service))
        self.assertEqual([c.args[:2] for c in bot.send_message.await_args_list],
                         [(42, "Barang masuk tersimpan"), (99, "ℹ️ Budi (Karyawan) mencatat barang masuk.")])
        # A failed notice never turns a committed save into an error.
        event, query, bot = callback("bm:" + TOKEN)
        bot.send_message.side_effect = [None, RuntimeError("blocked")]
        self.assertTrue(await handle_goods_callback(event, service))
        query.edit_message_reply_markup.assert_awaited_once_with(reply_markup=None)
        event = update("konfirmasi_barang " + TOKEN)
        typed_bot = SimpleNamespace(send_message=AsyncMock())
        event.message.get_bot = lambda: typed_bot
        self.assertTrue(await handle_goods_receipt(event, service))
        typed_bot.send_message.assert_awaited_once_with(
            99, answer.notices[0].text, reply_markup=None, parse_mode=None)

    async def test_start_sends_the_cara_then_the_form_as_its_own_message(self):
        from core.app.goods_receipt import Answer
        from core.app.goods_receipt_form import HELP, TEMPLATE
        answer = Answer(HELP)
        answer.notices = (Reply(42, TEMPLATE),)
        event = update("catat barang masuk")
        bot = SimpleNamespace(send_message=AsyncMock())
        event.message.get_bot = lambda: bot
        service = Mock()
        service.handle.return_value = answer
        self.assertTrue(await handle_goods_receipt(event, service))
        event.message.reply_text.assert_awaited_once_with(HELP, parse_mode=None)
        bot.send_message.assert_awaited_once_with(42, TEMPLATE, reply_markup=None, parse_mode=None)

    async def test_supplier_questions_carry_buttons_and_one_failure_spares_the_rest(self):
        from core.app.goods_receipt import Answer
        answer = Answer("Barang masuk tersimpan")
        answer.notices = (Reply(99, "ℹ️ notice"), Reply(99, "Supplier? ", (("➕ Supplier baru", "sp:baru:5"),)),
                          Reply(77, "Supplier? ", (("➕ Supplier baru", "sp:baru:5"),)))
        service = Mock()
        service.handle.return_value = answer
        event = update("konfirmasi_barang " + TOKEN)
        typed_bot = SimpleNamespace(send_message=AsyncMock(side_effect=[RuntimeError("blocked"), None, None]))
        event.message.get_bot = lambda: typed_bot
        with patch("core.adapters.telegram.goods_receipt.asyncio.sleep", AsyncMock()) as pause:
            self.assertTrue(await handle_goods_receipt(event, service))
        self.assertEqual([c.args[0] for c in typed_bot.send_message.await_args_list], [99, 99, 77])
        markup = typed_bot.send_message.await_args_list[2].kwargs["reply_markup"]
        self.assertEqual(markup.inline_keyboard[0][0].callback_data, "sp:baru:5")
        self.assertEqual(pause.await_count, 1)  # paced only between messages to one chat

    async def test_owner_is_told_even_when_the_members_reply_fails(self):
        from core.app.goods_receipt import Answer
        answer = Answer("Barang masuk tersimpan")
        answer.notices = (Reply(99, "ℹ️ Budi (Karyawan) mencatat barang masuk."),)
        service = Mock()
        service.handle.return_value = answer
        event, query, bot = callback("bm:" + TOKEN)
        bot.send_message.side_effect = [RuntimeError("member chat down"), None]
        with self.assertRaises(RuntimeError):
            await handle_goods_callback(event, service)
        self.assertEqual(bot.send_message.await_args_list[-1].args[:2], (99, answer.notices[0].text))
        event = update("konfirmasi_barang " + TOKEN)
        event.message.reply_text.side_effect = RuntimeError("member chat down")
        typed_bot = SimpleNamespace(send_message=AsyncMock())
        event.message.get_bot = lambda: typed_bot
        with self.assertRaises(RuntimeError):
            await handle_goods_receipt(event, service)
        typed_bot.send_message.assert_awaited_once_with(
            99, answer.notices[0].text, reply_markup=None, parse_mode=None)

    async def test_cancel_button_and_failed_delivery_keeps_keyboard(self):
        event, query, bot = callback(CANCEL_DATA)
        service = Mock()
        service.handle.return_value = "Draft barang masuk dibatalkan."
        await handle_goods_callback(event, service)
        self.assertEqual(service.handle.call_args.args[2], "batal barang")
        event, query, bot = callback("bm:" + TOKEN)
        bot.send_message.side_effect = RuntimeError("network")
        with self.assertRaises(RuntimeError):
            await handle_goods_callback(event, service)
        query.edit_message_reply_markup.assert_not_called()

    async def test_buttons_of_the_two_features_never_collide(self):
        customer_token = "ab" * 32
        event, query, _ = callback(customer_token)
        self.assertFalse(await handle_goods_callback(event, Mock()))
        for data in ("bm:" + TOKEN, CANCEL_DATA):
            event, query, _ = callback(data)
            self.assertFalse(await handle_customer_callback(event, Mock()))
        for data in ("bm:xyz", "bm:" + TOKEN + "0", None):
            event, _, _ = callback(data)
            self.assertFalse(await handle_goods_callback(event, Mock()))

    async def test_disabled_button_reports_disabled(self):
        event, query, bot = callback("bm:" + TOKEN)
        self.assertTrue(await handle_goods_callback(event, None))
        self.assertIn("belum diaktifkan", bot.send_message.call_args.args[1])

    def photo_update(self, caption="barang masuk", size=1000, reply=False, document=None):
        photo = SimpleNamespace(file_size=size, get_file=AsyncMock(return_value=SimpleNamespace(
            download_as_bytearray=AsyncMock(return_value=bytearray(b"jpeg")))))
        if document is not None:
            photo.mime_type = document
            event = update(None)
            event.message.photo = []
            event.message.document = photo
            event.message.caption = caption
            return event, photo
        if reply:
            source = SimpleNamespace(photo=[SimpleNamespace(file_size=1), photo])
            return self._reply_update(caption, source), photo
        event = update(None)
        event.message.photo = [SimpleNamespace(file_size=1), photo]
        event.message.caption = caption
        return event, photo

    def _reply_update(self, text, source):
        event = update(text)
        event.message.reply_to_message = source
        return event

    async def handle_photo(self, event, service, reader):
        handled = await handle_goods_receipt(event, service, reader)
        await asyncio.gather(*list(PHOTO_TASKS))
        return handled

    def reader(self):
        reader = Mock()
        reader.read.return_value = {
            "supplier": "PT A", "document_number": "SJ-1", "date_text": "19 Sep 2026",
            "items": [{"name": "SH EF 700x565", "quantity_text": "6,072 Lbr",
                       "packing_text": "(121 coly @ 50 Lbr)(1 coly @ 22 Lbr)"}]}
        return reader

    async def test_captioned_photo_is_read_then_previewed_with_buttons(self):
        event, photo = self.photo_update()
        service = Mock()
        service.authorized.return_value = True
        service.handle.return_value = "Periksa barang masuk:\n...\nKirim: konfirmasi_barang " + TOKEN
        reader = self.reader()
        self.assertTrue(await self.handle_photo(event, service, reader))
        reader.read.assert_called_once_with(b"jpeg")
        photo.get_file.assert_awaited_once()  # the largest size, listed last
        actor, message_id, form = service.handle.call_args.args
        self.assertEqual((actor.user_id, message_id), (42, 10))
        self.assertIn("SH EF 700x565; 6,072 lembar; ; 121 coli @ 50", form)
        replies = [c.args[0] for c in event.message.reply_text.call_args_list]
        self.assertIn("Membaca foto", replies[0])
        self.assertIn("dibaca AI", replies[1])
        self.assertIn("Supplier: PT A", replies[1])
        self.assertNotIn(TOKEN, replies[2])
        self.assertEqual(event.message.reply_text.call_args.kwargs["reply_markup"].inline_keyboard[0][0].callback_data,
                         "bm:" + TOKEN)

    async def test_a_remembered_word_is_asked_about_before_the_preview(self):
        # Memori pilihan (M2): "Saya ingat ... Pakai ini?" with Ya / Ubah, then the preview.
        from core.adapters.telegram import choice_memory
        from core.app.choice_memory import Found
        event, _ = self.photo_update()
        bot = SimpleNamespace(send_message=AsyncMock())
        event.message.get_bot = lambda: bot
        service = Mock()
        service.authorized.return_value = True
        service.handle.return_value = "ok"
        memory = Mock()
        memory.recall.return_value = [Found(1, "PT A", "PT Uji", "supplier")]
        await handle_goods_receipt(event, service, self.reader(), memory)
        await asyncio.gather(*list(PHOTO_TASKS))
        service.handle.assert_not_called()  # nothing before the answer
        self.assertIn("Saya ingat: \"PT A\" dibaca sebagai \"PT Uji\"", bot.send_message.await_args.args[1])
        ya = bot.send_message.await_args.kwargs["reply_markup"].inline_keyboard[0][0]
        query = SimpleNamespace(data=ya.callback_data, answer=AsyncMock(),
                                from_user=SimpleNamespace(id=42, is_bot=False),
                                message=SimpleNamespace(chat=SimpleNamespace(id=42, type="private")),
                                get_bot=lambda: bot, edit_message_reply_markup=AsyncMock())
        pressed = SimpleNamespace(callback_query=query)
        self.assertTrue(await choice_memory.handle_choice_memory_callback(pressed, memory))
        self.assertIn("Supplier: PT Uji\n", service.handle.call_args.args[2])
        memory.used.assert_called_once()

    async def test_reply_to_a_photo_with_the_start_command_reads_that_photo(self):
        event, photo = self.photo_update(reply=True)
        service = Mock()
        service.authorized.return_value = True
        service.handle.return_value = "ok"
        self.assertTrue(await self.handle_photo(event, service, self.reader()))
        photo.get_file.assert_awaited_once()
        self.assertIn("Barang:", service.handle.call_args.args[2])

    async def test_stranger_never_triggers_download_or_reading(self):
        event, photo = self.photo_update()
        service = Mock()
        service.authorized.return_value = False
        reader = self.reader()
        self.assertTrue(await self.handle_photo(event, service, reader))
        photo.get_file.assert_not_called()
        reader.read.assert_not_called()
        self.assertEqual(event.message.reply_text.call_args.args[0], "Akses ditolak.")

    async def test_photo_reading_disabled_large_and_failed(self):
        event, _ = self.photo_update()
        self.assertTrue(await self.handle_photo(event, Mock(), None))
        self.assertIn("belum diaktifkan", event.message.reply_text.call_args.args[0])
        event, photo = self.photo_update(size=10_000_000)
        service = Mock()
        service.authorized.return_value = True
        self.assertTrue(await self.handle_photo(event, service, self.reader()))
        self.assertIn("terlalu besar", event.message.reply_text.call_args.args[0])
        photo.get_file.assert_not_called()
        event, _ = self.photo_update()
        reader = Mock()
        reader.read.side_effect = RuntimeError("connect to http://127.0.0.1:11434 refused")
        self.assertTrue(await self.handle_photo(event, service, reader))
        last = event.message.reply_text.call_args.args[0]
        self.assertIn("belum bisa dibaca", last)
        self.assertNotIn("11434", last)
        service.handle.assert_not_called()

    async def test_reading_runs_in_background_and_refuses_long_notes(self):
        event, _ = self.photo_update()
        service = Mock()
        service.authorized.return_value = True
        reader = Mock()

        def slow(image):
            return {"supplier": "A", "document_number": "", "date_text": "",
                    "items": [{"name": f"B{n}", "quantity_text": "1 Kg", "packing_text": ""}
                              for n in range(21)]}
        reader.read.side_effect = slow
        self.assertTrue(await handle_goods_receipt(event, service, reader))
        self.assertEqual(len(PHOTO_TASKS), 1)  # the handler returned before reading finished
        await asyncio.gather(*list(PHOTO_TASKS))
        self.assertIn("21 barang", event.message.reply_text.call_args.args[0])
        service.handle.assert_not_called()

    async def test_readings_use_their_own_worker_not_the_shared_executor(self):
        event, _ = self.photo_update()
        service = Mock()
        service.authorized.return_value = True
        service.handle.return_value = "ok"
        reader = self.reader()
        reading, threads = reader.read.return_value, []

        def read(image):
            threads.append(threading.current_thread().name)
            return reading
        reader.read.side_effect = read
        self.assertTrue(await self.handle_photo(event, service, reader))
        self.assertEqual(len(threads), 1)
        self.assertTrue(threads[0].startswith("goods-photo"))

    async def test_image_sent_as_file_is_read_and_other_files_are_refused(self):
        service = Mock()
        service.authorized.return_value = True
        service.handle.return_value = "ok"
        event, document = self.photo_update(document="image/jpeg")
        reader = self.reader()
        self.assertTrue(await self.handle_photo(event, service, reader))
        document.get_file.assert_awaited_once()
        reader.read.assert_called_once_with(b"jpeg")
        for mime in ("image/heic", "application/pdf"):
            event, document = self.photo_update(document=mime)
            self.assertTrue(await self.handle_photo(event, service, self.reader()))
            document.get_file.assert_not_called()
            self.assertIn("belum bisa dibaca", event.message.reply_text.call_args.args[0])
        event, document = self.photo_update(caption=None, document="image/jpeg")
        self.assertFalse(await handle_goods_receipt(event, service, self.reader()))

    async def test_uncaptioned_photo_is_left_for_the_archive(self):
        for caption in (None, "foto kemarin"):
            event, photo = self.photo_update(caption=caption)
            self.assertFalse(await handle_goods_receipt(event, Mock(), self.reader()))
            photo.get_file.assert_not_called()

    def router_case(self, error=None):
        event, _ = self.photo_update()
        event.message.get_bot = Mock(return_value=SimpleNamespace(send_message=AsyncMock()))
        service = Mock()
        service.authorized.return_value = True
        service.handle.return_value = "ok"
        service.owner_chat.return_value = 7
        fast, slow = self.reader(), self.reader()
        if error is not None:
            fast.read.side_effect = error
        return event, service, PhotoReaders(slow, fast), fast, slow

    def replies(self, event):
        return [c.args[0] for c in event.message.reply_text.call_args_list]

    async def test_ai_router_reads_first_and_local_ai_is_not_used(self):
        event, service, readers, fast, slow = self.router_case()
        self.assertTrue(await self.handle_photo(event, service, readers))
        fast.read.assert_called_once_with(b"jpeg")
        slow.read.assert_not_called()
        replies = self.replies(event)
        self.assertIn("kurang dari 1 menit", replies[0])
        self.assertFalse(any("AI lokal" in reply for reply in replies))
        self.assertIn("Supplier: PT A", service.handle.call_args.args[2])

    async def test_router_refusal_falls_back_to_local_ai_and_alerts_owner_once_a_day(self):
        for attempt in range(2):
            event, service, readers2, fast, slow = self.router_case(RouterUnavailable("HTTP error", status=402))
            readers = readers if attempt else readers2
            readers.fast = fast
            readers.slow = slow
            self.assertTrue(await self.handle_photo(event, service, readers))
            slow.read.assert_called_once_with(b"jpeg")
            replies = self.replies(event)
            self.assertIn("dibaca AI lokal", replies[1])
            self.assertIn("Supplier: PT A", service.handle.call_args.args[2])
            send = event.message.get_bot.return_value.send_message
            if attempt == 0:
                owner, text = send.call_args.args
                self.assertEqual(owner, 7)
                self.assertIn("kredit habis", text)
                self.assertIn("402", text)
            else:
                send.assert_not_called()  # already told today

    async def test_router_timeout_or_bad_answer_falls_back_without_owner_alert(self):
        for error in (RouterUnavailable("ConnectTimeout"), ValueError("bad"), None):
            event, service, readers, fast, slow = self.router_case(error)
            if error is None:
                fast.read.return_value = {"items": "rusak"}
            self.assertTrue(await self.handle_photo(event, service, readers))
            slow.read.assert_called_once_with(b"jpeg")
            self.assertIn("dibaca AI lokal", self.replies(event)[1])
            event.message.get_bot.return_value.send_message.assert_not_called()

    async def test_daily_limit_alert_names_the_limit(self):
        event, service, readers, fast, slow = self.router_case(RouterUnavailable("capped", status="limit"))
        fast.daily_limit = 0
        self.assertTrue(await self.handle_photo(event, service, readers))
        slow.read.assert_called_once()
        text = event.message.get_bot.return_value.send_message.call_args.args[1]
        self.assertIn("Batas 0 foto", text)

    async def test_long_note_read_by_router_is_refused_without_local_reading(self):
        event, service, readers, fast, slow = self.router_case()
        fast.read.return_value = {"supplier": "A", "document_number": "", "date_text": "",
                                  "items": [{"name": f"B{n}", "quantity_text": "1 Kg", "packing_text": ""}
                                            for n in range(21)]}
        self.assertTrue(await self.handle_photo(event, service, readers))
        slow.read.assert_not_called()
        self.assertIn("21 barang", self.replies(event)[-1])

    def test_router_reader_needs_its_key_and_reads_the_daily_limit(self):
        base = {"AIOS_GOODS_RECEIPT_PHOTO_ENABLED": "1", "AIOS_AI_ROUTER_API_KEY": "",
                "AIOS_AI_ROUTER_DAILY_LIMIT": ""}
        with patch.dict(os.environ, base):
            self.assertIsNone(configured_goods_photo_reader().fast)
        for value, limit in (("", 30), ("12", 12), ("0", 0), ("abc", 30), ("-1", 30)):
            with patch.dict(os.environ, dict(base, AIOS_AI_ROUTER_API_KEY="k", AIOS_AI_ROUTER_DAILY_LIMIT=value)):
                readers = configured_goods_photo_reader()
                self.assertEqual(readers.fast.daily_limit, limit)
                self.assertIsNotNone(readers.slow)

    def test_an_anthropic_key_puts_claude_in_the_fast_place(self):
        base = {"AIOS_GOODS_RECEIPT_PHOTO_ENABLED": "1", "AIOS_AI_ROUTER_API_KEY": "router",
                "AIOS_ANTHROPIC_API_KEY": "sk-ant-x", "AIOS_ANTHROPIC_DAILY_LIMIT": "", "AIOS_ANTHROPIC_MODEL": ""}
        with patch.dict(os.environ, base):
            readers = configured_goods_photo_reader()
        self.assertIsInstance(readers.fast, ClaudeDeliveryNoteReader)
        self.assertEqual((readers.fast.name, readers.fast.daily_limit), ("Claude", 30))
        self.assertIsNotNone(readers.slow)
        with patch.dict(os.environ, dict(base, AIOS_ANTHROPIC_DAILY_LIMIT="50")):
            self.assertEqual(configured_goods_photo_reader().fast.daily_limit, 50)
        with patch.dict(os.environ, dict(base, AIOS_ANTHROPIC_API_KEY="")):
            self.assertEqual(configured_goods_photo_reader().fast.name, "AI Router")

    async def test_claude_refusal_alert_names_claude_and_its_console(self):
        event, service, readers, fast, slow = self.router_case(ClaudeUnavailable("HTTP error", status=402))
        fast.name, fast.topup = "Claude", "Claude Console (platform.claude.com)"
        self.assertTrue(await self.handle_photo(event, service, readers))
        slow.read.assert_called_once_with(b"jpeg")
        text = event.message.get_bot.return_value.send_message.call_args.args[1]
        self.assertIn("Claude menolak membaca foto (kode 402)", text)
        self.assertIn("platform.claude.com", text)
        self.assertNotIn("AI Router", text)

    def test_configuration_requires_explicit_enable(self):
        with patch.dict(os.environ, {"AIOS_GOODS_RECEIPT_ENABLED": "0"}):
            self.assertIsNone(configured_goods_receipt())
        with patch.dict(os.environ, {"AIOS_GOODS_RECEIPT_ENABLED": "1",
                                     "AIOS_GOODS_RECEIPT_DATABASE_URL": ""}):
            with self.assertRaises(ValueError):
                configured_goods_receipt()

    def test_photo_reader_requires_flag_and_a_local_ollama(self):
        with patch.dict(os.environ, {"AIOS_GOODS_RECEIPT_PHOTO_ENABLED": "0"}):
            self.assertIsNone(configured_goods_photo_reader())
        with patch.dict(os.environ, {"AIOS_GOODS_RECEIPT_PHOTO_ENABLED": "1"}):
            os.environ.pop("AIOS_GOODS_RECEIPT_PHOTO_OLLAMA_URL", None)
            self.assertIsNotNone(configured_goods_photo_reader())
        with patch.dict(os.environ, {"AIOS_GOODS_RECEIPT_PHOTO_ENABLED": "1",
                                     "AIOS_GOODS_RECEIPT_PHOTO_OLLAMA_URL": "http://ollama.example.com:11434"}):
            with self.assertRaises(ValueError):
                configured_goods_photo_reader()

if __name__ == "__main__":
    unittest.main()

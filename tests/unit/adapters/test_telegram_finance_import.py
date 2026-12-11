import os
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch

from test_telegram_business_members import members_update
from test_telegram_customer_registration import callback
from core.adapters.telegram.finance_import import (
    configured_finance_import,
    handle_finance_import,
    handle_finance_import_callback,
)
from core.app.business_members import Reply


def pdf_update(caption=None, mime="application/pdf", name="estatement.pdf", size=1000):
    event, bot = members_update(None)
    file = SimpleNamespace(download_as_bytearray=AsyncMock(return_value=bytearray(b"%PDF-1.4 x")))
    event.message.document = SimpleNamespace(mime_type=mime, file_name=name, file_size=size,
                                             get_file=AsyncMock(return_value=file))
    event.message.caption = caption
    event.message.from_user = SimpleNamespace(id=7)
    return event, bot


def service(waiting=False):
    found = Mock()
    found.waiting.return_value = waiting
    found.authorized.return_value = None
    found.preview.return_value = [Reply(7, "📄 e-Statement BCA Januari 2026")]
    found.handle.return_value = [Reply(7, "Silakan kirim PDF")]
    return found


class TelegramFinanceImportTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        pace = patch("core.adapters.telegram.business_members.asyncio.sleep", AsyncMock())
        pace.start()
        self.addCleanup(pace.stop)

    async def test_captioned_pdf_is_read_in_memory(self):
        event, bot = pdf_update("impor bca")
        found = service()
        self.assertTrue(await handle_finance_import(event, found))
        actor, data, caption = found.preview.call_args.args
        self.assertEqual((actor.user_id, data, caption), (7, b"%PDF-1.4 x", "impor bca"))
        self.assertEqual(bot.send_message.await_args.args[1], "📄 e-Statement BCA Januari 2026")

    async def test_pdf_without_caption_only_while_waiting(self):
        event, _ = pdf_update()
        self.assertFalse(await handle_finance_import(event, service(waiting=False)))
        event, _ = pdf_update()
        found = service(waiting=True)
        self.assertTrue(await handle_finance_import(event, found))
        found.preview.assert_called_once()
        # Other files and captions are left to the other handlers.
        for caption, mime, name in (("baca nota", "application/pdf", "a.pdf"), (None, "image/jpeg", "a.jpg")):
            event, _ = pdf_update(caption, mime, name)
            self.assertFalse(await handle_finance_import(event, service(waiting=True)))

    async def test_reply_with_the_command_to_a_pdf(self):
        event, _ = members_update("impor bca")
        replied, _ = pdf_update()
        event.message.reply_to_message = replied.message
        found = service()
        self.assertTrue(await handle_finance_import(event, found))
        found.preview.assert_called_once()

    async def test_refused_before_download_and_too_large(self):
        event, _ = pdf_update("impor bca")
        found = service()
        found.authorized.return_value = "Hanya Owner"
        self.assertTrue(await handle_finance_import(event, found))
        event.message.document.get_file.assert_not_awaited()
        self.assertEqual(event.message.reply_text.call_args.args[0], "Hanya Owner")
        event, _ = pdf_update("impor bca", size=6 * 1024 * 1024)
        found = service()
        self.assertTrue(await handle_finance_import(event, found))
        event.message.document.get_file.assert_not_awaited()
        self.assertIn("terlalu besar", event.message.reply_text.call_args.args[0])

    async def test_commands_disabled_forwarded_and_failure(self):
        event, bot = members_update("daftar impor")
        found = service()
        self.assertTrue(await handle_finance_import(event, found))
        self.assertEqual(found.handle.call_args.args[1], "daftar impor")
        for text in ("dompet", None, "impor barang"):
            event, _ = members_update(text)
            self.assertFalse(await handle_finance_import(event, service()))
        event, _ = members_update("impor bca")
        self.assertTrue(await handle_finance_import(event, None))
        self.assertIn("belum aktif", event.message.reply_text.call_args.args[0])
        event, _ = pdf_update("impor bca")
        event.message.forward_origin = object()
        found = service()
        self.assertTrue(await handle_finance_import(event, found))
        found.preview.assert_not_called()
        event, _ = pdf_update("impor bca")
        found = service()
        found.preview.side_effect = RuntimeError("host=db saldo 12.000.000")
        self.assertTrue(await handle_finance_import(event, found))
        self.assertNotIn("12.000.000", event.message.reply_text.call_args.args[0])

    async def test_buttons(self):
        event, query, bot = callback("fimp:0123456789ab:s", user_id=7)
        found = service()
        found.press.return_value = [Reply(7, "✅ Januari 2026 diimpor")]
        self.assertTrue(await handle_finance_import_callback(event, found))
        self.assertEqual(found.press.call_args.args[1], "fimp:0123456789ab:s")
        event, _, _ = callback("sales:x", user_id=7)
        self.assertFalse(await handle_finance_import_callback(event, found))

    def test_follows_the_goods_receipt_flag(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertIsNone(configured_finance_import())


if __name__ == "__main__":
    unittest.main()

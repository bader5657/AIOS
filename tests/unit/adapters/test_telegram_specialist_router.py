"""Telegram transport of the Specialist Router (rencana R1b). Made-up data only."""
import io
import os
from contextlib import redirect_stdout
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch

from test_telegram_business_members import members_update
from core.adapters.claude import ClaudeAdminBrainModel
from core.adapters.ollama_admin_brain import OllamaAdminBrainModel
from core.adapters.telegram import main
from core.adapters.telegram.specialist_router import (
    configured_specialist_router, handle_router, handle_router_callback, router_owner,
)
from core.app.admin_brain import ModelChain
from core.app.business_members import Reply
from core.app.specialist_router import ADMIN, COMBINED, KEUANGAN, THINKING, Outcome, SpecialistRouter

ON = {"AIOS_ROUTER_ENABLED": "1", "AIOS_BRAIN_ENABLED": "1", "AIOS_GOODS_RECEIPT_ENABLED": "1",
      "AIOS_GOODS_RECEIPT_DATABASE_URL": "x"}


def owner_update(text="stok"):
    event, bot = members_update(text)
    event.effective_user = SimpleNamespace(id=42, is_bot=False)
    event.effective_chat = SimpleNamespace(id=42, type="private")
    return event, bot


class NeverClaude:
    """A router whose model must never be asked (bukti transfer, mutasi)."""

    def owner(self, actor):
        return True

    def think(self, actor, text):
        raise AssertionError("sent to the Router's model (Claude)")


class ConfigurationTests(unittest.TestCase):
    def test_off_unless_enabled_with_the_otak(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertIsNone(configured_specialist_router())
        for missing in ON:
            if missing == "AIOS_GOODS_RECEIPT_DATABASE_URL":
                continue
            with patch.dict(os.environ, {k: v for k, v in ON.items() if k != missing}, clear=True):
                self.assertIsNone(configured_specialist_router(), missing)
        with patch.dict(os.environ, ON, clear=True):
            router = configured_specialist_router(memory="m2")
        self.assertIsInstance(router, SpecialistRouter)
        self.assertIsInstance(router._model, OllamaAdminBrainModel)
        self.assertEqual(router._memory, "m2")

    def test_owner_decision_4_claude_first_then_local_and_money_stays_local(self):
        with patch.dict(os.environ, dict(ON, AIOS_ANTHROPIC_API_KEY="sk-ant-x"), clear=True):
            chain = configured_specialist_router()._model
        self.assertIsInstance(chain, ModelChain)
        claude, local = chain._models
        self.assertIsInstance(claude, ClaudeAdminBrainModel)
        self.assertIsInstance(local, OllamaAdminBrainModel)
        self.assertTrue(chain._keep_local("bukti transfer dari rekening contoh"))
        self.assertTrue(chain._keep_local("mutasi bank bulan ini"))
        self.assertFalse(chain._keep_local("stok bahan sekarang"))


class TransportTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        pace = patch("core.adapters.telegram.business_members.asyncio.sleep", AsyncMock())
        pace.start()
        self.addCleanup(pace.stop)
        self.routed = []
        self.log = io.StringIO()
        quiet = redirect_stdout(self.log)
        quiet.__enter__()
        self.addCleanup(quiet.__exit__, None, None, None)

    async def business_off(self, update):
        self.routed.append(update.message.text)
        return False

    async def photo_off(self, update):
        return False

    async def test_router_owner_only_when_on_and_owner(self):
        event, _ = owner_update()
        self.assertFalse(await router_owner(event, None))
        router = Mock()
        router.owner.return_value = False
        self.assertFalse(await router_owner(event, router))
        router.owner.side_effect = RuntimeError("host=db")
        self.assertFalse(await router_owner(event, router))
        router.owner.side_effect, router.owner.return_value = None, True
        self.assertTrue(await router_owner(event, router))

    async def test_a_typed_command_goes_through_the_business_chain_as_today(self):
        event, _ = owner_update("dompet")
        business = AsyncMock(return_value=True)
        router = Mock()
        self.assertTrue(await handle_router(event, router, business, self.photo_off))
        business.assert_awaited_once_with(event)
        router.think.assert_not_called()
        self.assertIn("Specialist router: input=teks agent=keuangan", self.log.getvalue())

    async def test_a_photo_without_caption_goes_to_q1(self):
        event, _ = owner_update(None)
        event.message.photo = [SimpleNamespace(file_size=10)]
        event.message.caption = None
        photo = AsyncMock(return_value=True)
        self.assertTrue(await handle_router(event, NeverClaude(), self.business_off, photo))
        photo.assert_awaited_once_with(event)
        self.assertIn("input=foto agent=pengenal_foto", self.log.getvalue())

    async def test_a_transfer_receipt_and_a_bank_pdf_go_to_keuangan_and_never_to_claude(self):
        event, _ = owner_update(None)
        event.message.photo = [SimpleNamespace(file_size=10)]
        event.message.caption = "bukti transfer"
        business = AsyncMock(return_value=True)
        self.assertTrue(await handle_router(event, NeverClaude(), business, self.photo_off))
        self.assertIn("input=mutasi agent=keuangan", self.log.getvalue())
        pdf, _ = owner_update(None)
        pdf.message.document = SimpleNamespace(mime_type="application/pdf", file_name="e.pdf")
        pdf.message.caption = "impor bca"
        self.assertTrue(await handle_router(pdf, NeverClaude(), business, self.photo_off))
        # Keuangan off: still never to the Router's model; archived as today.
        self.assertFalse(await handle_router(event, NeverClaude(), self.business_off, self.photo_off))
        self.assertFalse(await handle_router(pdf, NeverClaude(), self.business_off, self.photo_off))

    async def test_a_sentence_goes_to_the_router_then_through_the_business_chain(self):
        event, bot = owner_update("stok bahan masih berapa")
        router = Mock()
        router.think.return_value = Outcome((Reply(42, "🧠 Saya jalankan: stok"),), runs=("stok",), agents=(ADMIN,))
        business = AsyncMock(side_effect=[False, True])
        self.assertTrue(await handle_router(event, router, business, self.photo_off))
        self.assertEqual(event.message.reply_text.call_args_list[0].args[0], THINKING)
        self.assertEqual(bot.send_message.await_args.args[:2], (42, "🧠 Saya jalankan: stok"))
        ran = business.await_args_list[1].args[0]
        self.assertEqual((ran.message.text, ran.effective_user.id), ("stok", 42))

    async def test_owner_decision_1_two_parts_are_sent_as_one_message(self):
        event, bot = owner_update("stok dan dompet")
        router = Mock()
        router.think.return_value = Outcome((Reply(42, "🧠 Saya jalankan: stok dan dompet"),),
                                            runs=("stok", "dompet"), combine=True, agents=(ADMIN, KEUANGAN))

        async def business(update):
            if update.message.text == "stok":
                await update.message.reply_text("stok contoh A")
                return True
            if update.message.text == "dompet":
                await update.message.get_bot().send_message(42, "dompet contoh B", reply_markup=None)
                return True
            return False

        self.assertTrue(await handle_router(event, router, business, self.photo_off))
        sent = [call.args[1] for call in bot.send_message.await_args_list]
        self.assertEqual(len(sent), 2)
        combined = sent[1]
        self.assertTrue(combined.startswith(COMBINED))
        self.assertIn("stok contoh A", combined)
        self.assertIn("dompet contoh B", combined)
        self.assertEqual(event.message.reply_text.await_count, 1)  # only THINKING went out directly

    async def test_a_failure_says_nothing_inside(self):
        event, _ = owner_update("stok bahan")
        router = Mock()
        router.think.side_effect = RuntimeError("host=db password=x")
        self.assertTrue(await handle_router(event, router, self.business_off, self.photo_off))
        self.assertNotIn("host", event.message.reply_text.call_args.args[0])

    async def test_a_button_press_runs_the_command(self):
        bot = SimpleNamespace(send_message=AsyncMock())
        chat = SimpleNamespace(id=42, type="private")
        message = SimpleNamespace(chat=chat, text="lama", reply_text=AsyncMock(), get_bot=lambda: bot)
        query = SimpleNamespace(data="sr:0:0123456789abcdef", answer=AsyncMock(), message=message,
                                from_user=SimpleNamespace(id=42, is_bot=False), get_bot=lambda: bot,
                                edit_message_reply_markup=AsyncMock())
        router = Mock()
        router.press.return_value = Outcome(runs=("batal pesanan P-1",), agents=(ADMIN,))
        business = AsyncMock(return_value=True)
        self.assertTrue(await handle_router_callback(SimpleNamespace(callback_query=query), router, business))
        self.assertEqual(business.await_args.args[0].message.text, "batal pesanan P-1")
        query.data = "ob:jalan:0123456789abcdef"
        self.assertFalse(await handle_router_callback(SimpleNamespace(callback_query=query), router, business))


class MainRoutingTests(unittest.IsolatedAsyncioTestCase):
    """The existing path is unchanged for everyone the Router does not serve."""

    def context(self, router):
        return SimpleNamespace(bot_data={"specialist_router": router, "admin_brain": "brain"})

    def patches(self, **values):
        names = {"handle_menu": AsyncMock(return_value=False), "route_business": AsyncMock(return_value=False),
                 "handle_photo_kind": AsyncMock(return_value=False), "offer_choices": AsyncMock(),
                 "handle_admin_brain": AsyncMock(return_value=True), "handle_router": AsyncMock(return_value=True),
                 "ingest_telegram_message": AsyncMock()}
        names.update(values)
        for name, value in names.items():
            patcher = patch.object(main, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        submit = patch.object(main.CAPTURE_DISPATCHER, "submit")
        submit.start()
        self.addCleanup(submit.stop)
        return names

    async def test_others_keep_the_otak_as_today(self):
        mocks = self.patches()
        router = Mock()
        router.owner.return_value = False  # an Admin
        event, _ = members_update("siapa yang masih utang?")
        await main.handle_update(event, self.context(router))
        mocks["handle_admin_brain"].assert_awaited_once()
        mocks["handle_router"].assert_not_awaited()
        router.think.assert_not_called()

    async def test_router_off_is_exactly_today(self):
        mocks = self.patches()
        event, _ = owner_update("siapa yang masih utang?")
        await main.handle_update(event, self.context(None))
        mocks["handle_admin_brain"].assert_awaited_once()
        mocks["handle_router"].assert_not_awaited()

    async def test_the_owner_goes_through_the_router(self):
        mocks = self.patches()
        router = Mock()
        router.owner.return_value = True
        event, _ = owner_update("siapa yang masih utang?")
        await main.handle_update(event, self.context(router))
        mocks["handle_router"].assert_awaited_once()
        mocks["handle_admin_brain"].assert_not_awaited()
        mocks["route_business"].assert_not_awaited()  # the Router calls it itself
        mocks["ingest_telegram_message"].assert_not_awaited()

    async def test_what_the_router_leaves_is_archived_as_today(self):
        mocks = self.patches(handle_router=AsyncMock(return_value=False))
        mocks["ingest_telegram_message"].return_value = SimpleNamespace(register_handoff_ready=False)
        router = Mock()
        router.owner.return_value = True
        event, _ = owner_update(None)
        await main.handle_update(event, self.context(router))
        mocks["ingest_telegram_message"].assert_awaited_once()
        mocks["handle_admin_brain"].assert_not_awaited()


if __name__ == "__main__":
    unittest.main()

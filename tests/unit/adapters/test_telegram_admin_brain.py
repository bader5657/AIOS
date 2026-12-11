import json
import os
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch

from test_telegram_business_members import members_update
from core.adapters.ollama_admin_brain import OllamaAdminBrainModel
from core.adapters.telegram.admin_brain import (configured_admin_brain, handle_admin_brain,
                                                handle_admin_brain_callback)
from core.adapters.claude import ClaudeAdminBrainModel
from core.app.admin_brain import THINKING, ModelChain, Outcome
from core.app.business_members import Reply


class TelegramAdminBrainTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        pace = patch("core.adapters.telegram.business_members.asyncio.sleep", AsyncMock())
        pace.start()
        self.addCleanup(pace.stop)
        self.routed = []

    async def route(self, update):
        self.routed.append((update.message.text, update.effective_user.id, update.message.caption,
                            update.message.reply_to_message))
        return True

    async def test_a_read_command_goes_through_the_normal_handlers(self):
        event, bot = members_update("siapa yang masih utang?")
        event.message.caption = "lama"
        brain = Mock()
        brain.allowed.return_value = None
        brain.think.return_value = Outcome((Reply(7, "🧠 Saya jalankan: piutang"),), run="piutang")
        self.assertTrue(await handle_admin_brain(event, brain, self.route))
        self.assertEqual(event.message.reply_text.call_args_list[0].args[0], THINKING)
        self.assertEqual(bot.send_message.await_args.args[1], "🧠 Saya jalankan: piutang")
        self.assertEqual(self.routed, [("piutang", 7, None, None)])

    async def test_others_keep_todays_answer(self):
        brain = Mock()
        brain.allowed.return_value = "Otak hanya untuk Owner dan Admin."
        event, _ = members_update("siapa yang masih utang?")
        self.assertFalse(await handle_admin_brain(event, brain, self.route))
        brain.think.assert_not_called()
        for text in ("/start", None, "  "):
            event, _ = members_update(text)
            self.assertFalse(await handle_admin_brain(event, brain, self.route))
        event, _ = members_update("piutang?")
        event.message.forward_origin = object()
        self.assertFalse(await handle_admin_brain(event, brain, self.route))
        event, _ = members_update("piutang?")
        self.assertFalse(await handle_admin_brain(event, None, self.route))
        brain.allowed.side_effect = RuntimeError("host=db")
        self.assertFalse(await handle_admin_brain(event, brain, self.route))
        self.assertEqual(self.routed, [])

    async def test_a_failure_says_nothing_inside(self):
        event, _ = members_update("piutang?")
        brain = Mock()
        brain.allowed.return_value = None
        brain.think.side_effect = RuntimeError("host=db password=secret")
        self.assertTrue(await handle_admin_brain(event, brain, self.route))
        self.assertNotIn("secret", event.message.reply_text.call_args.args[0])
        self.assertEqual(self.routed, [])

    def callback(self, data):
        bot = SimpleNamespace(send_message=AsyncMock())
        message = SimpleNamespace(chat=SimpleNamespace(id=7, type="private"), text="🧠 Maksud Anda:",
                                  reply_to_message=None, caption=None)
        query = SimpleNamespace(data=data, answer=AsyncMock(), message=message,
                                from_user=SimpleNamespace(id=7, is_bot=False), get_bot=lambda: bot,
                                edit_message_reply_markup=AsyncMock())
        return SimpleNamespace(callback_query=query), bot

    async def test_the_button_runs_the_kept_command(self):
        event, bot = self.callback("ob:jalan:0123456789abcdef")
        brain = Mock()
        brain.press.return_value = Outcome(run="batal pesanan P-1")
        self.assertTrue(await handle_admin_brain_callback(event, brain, self.route))
        self.assertEqual(self.routed, [("batal pesanan P-1", 7, None, None)])
        event.callback_query.edit_message_reply_markup.assert_awaited()
        event, bot = self.callback("ob:batal:0123456789abcdef")
        brain.press.return_value = Outcome((Reply(7, "Dibatalkan."),))
        self.assertTrue(await handle_admin_brain_callback(event, brain, self.route))
        self.assertEqual(bot.send_message.await_args.args[1], "Dibatalkan.")
        self.assertEqual(len(self.routed), 1)

    async def test_other_buttons_and_disabled(self):
        event, _ = self.callback("pg:admin:1:2")
        self.assertFalse(await handle_admin_brain_callback(event, Mock(), self.route))
        event, bot = self.callback("ob:jalan:0123456789abcdef")
        self.assertTrue(await handle_admin_brain_callback(event, None, self.route))
        self.assertIn("belum aktif", bot.send_message.await_args.args[1])

    def test_on_with_goods_receipt(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertIsNone(configured_admin_brain())
        with patch.dict(os.environ, {"AIOS_BRAIN_ENABLED": "1"}, clear=True):
            self.assertIsNone(configured_admin_brain())
        with patch.dict(os.environ, {"AIOS_BRAIN_ENABLED": "1", "AIOS_GOODS_RECEIPT_ENABLED": "1",
                                     "AIOS_GOODS_RECEIPT_DATABASE_URL": "x"}, clear=True):
            self.assertIsInstance(configured_admin_brain()._model, OllamaAdminBrainModel)

    def test_an_anthropic_key_puts_claude_first(self):
        on = {"AIOS_BRAIN_ENABLED": "1", "AIOS_GOODS_RECEIPT_ENABLED": "1",
              "AIOS_GOODS_RECEIPT_DATABASE_URL": "x", "AIOS_ANTHROPIC_API_KEY": "sk-ant-x"}
        with patch.dict(os.environ, on, clear=True):
            chain = configured_admin_brain()._model
        self.assertIsInstance(chain, ModelChain)
        claude, local = chain._models
        self.assertIsInstance(claude, ClaudeAdminBrainModel)
        self.assertIsInstance(local, OllamaAdminBrainModel)
        self.assertEqual(claude._model, "claude-haiku-5-5")
        self.assertTrue(chain._keep_local("saldo dompet BCA berapa"))  # money talk stays here
        with patch.dict(os.environ, dict(on, AIOS_ANTHROPIC_MODEL="claude-sonnet-5-5"), clear=True):
            self.assertEqual(configured_admin_brain()._model._models[0]._model, "claude-sonnet-5-5")


class OllamaAdminBrainModelTests(unittest.TestCase):
    def test_asks_the_local_model_for_json(self):
        client = Mock()
        client.post.return_value.json.return_value = {
            "done": True, "done_reason": "stop", "message": {"content": json.dumps({"perintah": "piutang"})}}
        model = OllamaAdminBrainModel(client=client)
        self.assertEqual(model.answer("aturan", "utang?", {"type": "object"}), {"perintah": "piutang"})
        url, body = client.post.call_args.args[0], client.post.call_args.kwargs["json"]
        self.assertEqual(url, "http://127.0.0.1:11434/api/chat")
        self.assertEqual(body["model"], "qwen3.5:4b")
        self.assertIs(body["think"], False)
        self.assertEqual(body["keep_alive"], "60m")
        OllamaAdminBrainModel(client=client, keep_alive="2h").answer("a", "b", {})
        self.assertEqual(client.post.call_args.kwargs["json"]["keep_alive"], "2h")
        with self.assertRaises(ValueError):
            OllamaAdminBrainModel(client=client, keep_alive="-1")
        self.assertEqual([m["role"] for m in body["messages"]], ["system", "user"])

    def test_only_a_local_server(self):
        with self.assertRaises(ValueError):
            OllamaAdminBrainModel("http://8.8.8.8:11434", client=Mock())

    def test_an_unfinished_answer_fails(self):
        client = Mock()
        client.post.return_value.json.return_value = {"done": True, "done_reason": "length", "message": {}}
        with self.assertRaises(Exception):
            OllamaAdminBrainModel(client=client).answer("a", "b", {})


if __name__ == "__main__":
    unittest.main()

from datetime import datetime, timedelta
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[3] / "scripts/admin/aios_health_check.py"
spec = importlib.util.spec_from_file_location("aios_health_check", SCRIPT)
health = importlib.util.module_from_spec(spec)
spec.loader.exec_module(health)

NOW = datetime(2026, 12, 5, 14, 0, tzinfo=health.ZONE)


def runner(**overrides):
    answers = {
        "is-active": (0, "active"), "Health": (0, "healthy"), "Running": (0, "true"),
        "Result": (0, "success"), "psql": (0, "123456"),
    }
    answers.update(overrides)

    def run(*command):
        joined = " ".join(command)
        for key, answer in answers.items():
            if key in joined:
                return answer
        raise AssertionError(joined)
    return run


def check(env=None, backup_age=timedelta(hours=12), disk=40, **overrides):
    env = {"AIOS_GOODS_RECEIPT_PHOTO_ENABLED": "1"} if env is None else env
    return health.problems(NOW, env, runner(**overrides),
                           backup=lambda: None if backup_age is None else NOW - backup_age,
                           disk=lambda: disk)


class HealthChecksTests(unittest.TestCase):
    def test_healthy_server_has_no_problems(self):
        self.assertEqual(check(), {})

    def test_each_problem_is_named(self):
        self.assertIn("bot", check(**{"is-active": (3, "failed")}))
        self.assertIn("database", check(Health=(1, "")))
        self.assertIn("ollama", check(Running=(0, "false")))
        self.assertIn("GAGAL", check(Result=(0, "exit-code"))["backup"])
        self.assertIn("26 jam", check(backup_age=timedelta(hours=30))["backup"])
        self.assertIn("belum ada", check(backup_age=None)["backup"])
        self.assertIn("90%", check(disk=90)["disk"])

    def test_ollama_is_checked_only_when_photo_reading_is_on(self):
        self.assertEqual(check(env={}, Running=(1, "")), {})

    def test_owner_chat_comes_from_the_database(self):
        self.assertEqual(health.owner_chat(runner()), 123456)
        self.assertIsNone(health.owner_chat(runner(psql=(1, ""))))
        self.assertIs(health.owner_chat(runner(psql=(0, ""))), health.NO_OWNER)

    def test_latest_backup_ignores_other_folders(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertIsNone(health.latest_backup(root))
            for name in ("20261204-021700", "20261205-021712", ".partial-20261206-021700", "x"):
                (root / name).mkdir()
            self.assertEqual(health.latest_backup(root), datetime(2026, 12, 5, 2, 17, 12).astimezone(health.ZONE))
            self.assertIsNone(health.latest_backup(root / "missing"))


class HealthMessagesTests(unittest.TestCase):
    def send(self, found, state, now=NOW):
        return health.messages(now, found, state, 40, NOW - timedelta(hours=12))

    def test_first_run_announces_itself(self):
        texts, state = self.send({}, {})
        self.assertIn("Pemantauan AIOS aktif", texts[0])
        self.assertIn("started", state)

    def test_alert_once_then_repeat_after_six_hours_then_recovery(self):
        base = {"started": "x", "last_report": NOW.date().isoformat()}
        texts, state = self.send({"bot": "Bot mati."}, base)
        self.assertEqual(len(texts), 1)
        self.assertIn("PERLU DICEK", texts[0])
        self.assertIn("- Bot mati.", texts[0])
        texts, state = self.send({"bot": "Bot mati."}, state, NOW + timedelta(hours=1))
        self.assertEqual(texts, [])
        texts, state = self.send({"bot": "Bot mati."}, state, NOW + timedelta(hours=6))
        self.assertIn("MASIH BERMASALAH", texts[0])
        texts, state = self.send({}, state, NOW + timedelta(hours=7))
        self.assertEqual(texts, ["✅ AIOS normal kembali (05-12-2026 21:00 WIB): bot."])
        self.assertIsNone(state["last_alert"])
        self.assertEqual(state["problems"], {})

    def test_a_new_problem_alerts_even_while_another_continues(self):
        base = {"started": "x", "last_report": NOW.date().isoformat()}
        _, state = self.send({"bot": "Bot mati."}, base)
        texts, _ = self.send({"bot": "Bot mati.", "disk": "Disk penuh."}, state, NOW + timedelta(minutes=10))
        self.assertIn("- Disk penuh.", texts[0])

    def test_one_morning_report_per_day_from_seven(self):
        base = {"started": "x"}
        early = NOW.replace(hour=6, minute=50)
        self.assertEqual(self.send({}, base, early)[0], [])
        texts, state = self.send({}, base, NOW.replace(hour=7, minute=0))
        self.assertEqual(len(texts), 1)
        self.assertIn("Laporan pagi AIOS: semua normal. Disk terpakai 40%", texts[0])
        self.assertEqual(self.send({}, state, NOW.replace(hour=7, minute=10))[0], [])


class HealthMainTests(unittest.TestCase):
    def test_main_sends_and_saves_state_without_printing_secrets(self):
        with tempfile.TemporaryDirectory() as tmp:
            state_file = Path(tmp) / "state.json"
            sent = []
            with patch.object(health, "STATE_FILE", state_file), \
                    patch.object(health, "problems", lambda now, env: {"disk": "Disk penuh."}), \
                    patch.object(health, "owner_chat", lambda: 777), \
                    patch.object(health, "disk_used_percent", lambda: 90), \
                    patch.object(health, "latest_backup", lambda: None), \
                    patch.object(health, "send", lambda token, chat, text: sent.append((chat, text))), \
                    patch.dict(health.os.environ, {"TELEGRAM_BOT_TOKEN": "secret-token"}), \
                    patch("builtins.print") as printed:
                self.assertEqual(health.main(), 0)
            self.assertTrue(sent)
            self.assertTrue(all(chat == 777 for chat, _ in sent))
            self.assertEqual(json.loads(state_file.read_text())["chat"], 777)
            self.assertNotIn("secret-token", str(printed.call_args_list))
            self.assertIn("HEALTH PROBLEM disk", printed.call_args.args[0])

    def run_main(self, state_file, owner):
        sent = []
        with patch.object(health, "STATE_FILE", state_file), \
                patch.object(health, "problems", lambda now, env: {}), \
                patch.object(health, "owner_chat", lambda: owner), \
                patch.object(health, "disk_used_percent", lambda: 40), \
                patch.object(health, "latest_backup", lambda: None), \
                patch.object(health, "send", lambda token, chat, text: sent.append(chat)), \
                patch.dict(health.os.environ, {"TELEGRAM_BOT_TOKEN": "t"}), \
                patch("builtins.print"):
            return health.main(), sent

    def test_revoked_owner_gets_nothing_and_the_cache_is_dropped(self):
        with tempfile.TemporaryDirectory() as tmp:
            state_file = Path(tmp) / "state.json"
            state_file.write_text(json.dumps({"chat": 777, "started": "x"}))
            code, sent = self.run_main(state_file, health.NO_OWNER)
            self.assertEqual((code, sent), (2, []))
            self.assertNotIn("chat", json.loads(state_file.read_text()))

    def test_unreachable_database_falls_back_to_the_last_owner(self):
        with tempfile.TemporaryDirectory() as tmp:
            state_file = Path(tmp) / "state.json"
            state_file.write_text(json.dumps({"chat": 777}))
            code, sent = self.run_main(state_file, None)
            self.assertEqual(code, 0)
            self.assertTrue(sent and all(chat == 777 for chat in sent))
            state_file.write_text("{}")
            self.assertEqual(self.run_main(state_file, None), (2, []))

    def test_main_refuses_without_token(self):
        with patch.dict(health.os.environ, {}, clear=True), patch("builtins.print"):
            self.assertEqual(health.main(), 2)


if __name__ == "__main__":
    unittest.main()

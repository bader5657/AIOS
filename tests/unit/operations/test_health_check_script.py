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
                    patch.object(health, "technical", lambda now, found, env: {"disk": 90}), \
                    patch.object(health, "write_status", lambda summary: None), \
                    patch.object(health, "problems", lambda now, env: {"disk": "Disk penuh."}), \
                    patch.object(health, "owner_chat", lambda: 777), \
                    patch.object(health, "disk_used_percent", lambda: 90), \
                    patch.object(health, "latest_backup", lambda: None), \
                    patch.object(health, "send", lambda token, chat, text: sent.append((chat, text))), \
                    patch.dict(health.os.environ, {"TELEGRAM_BOT_TOKEN": "secret-token"}), \
                    patch("builtins.print") as printed:
                self.assertEqual(health.main([]), 0)
            self.assertTrue(sent)
            self.assertTrue(all(chat == 777 for chat, _ in sent))
            self.assertEqual(json.loads(state_file.read_text())["chat"], 777)
            self.assertNotIn("secret-token", str(printed.call_args_list))
            self.assertIn("HEALTH PROBLEM disk", printed.call_args.args[0])

    def run_main(self, state_file, owner):
        sent = []
        with patch.object(health, "STATE_FILE", state_file), \
                patch.object(health, "technical", lambda now, found, env: {"disk": 40}), \
                patch.object(health, "write_status", lambda summary: None), \
                patch.object(health, "problems", lambda now, env: {}), \
                patch.object(health, "owner_chat", lambda: owner), \
                patch.object(health, "disk_used_percent", lambda: 40), \
                patch.object(health, "latest_backup", lambda: None), \
                patch.object(health, "send", lambda token, chat, text: sent.append(chat)), \
                patch.dict(health.os.environ, {"TELEGRAM_BOT_TOKEN": "t"}), \
                patch("builtins.print"):
            return health.main([]), sent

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
            self.assertEqual(health.main([]), 2)


MONDAY = datetime(2026, 12, 21, 7, 0, tzinfo=health.ZONE)
GOOD = {"disk": 41, "memory": 50, "backup": {"ok": True}, "restore": {"at": "2026-12-20T10:00:00+07:00", "same": True},
        "migrations": {"latest": "0041", "missing": []}, "grants": [], "errors": {"count": 0, "kinds": []},
        "reboot": False}


def fake_repo(root):
    folder = root / "migrations/postgres"
    folder.mkdir(parents=True)
    (folder / "0001_a.up.sql").write_text("CREATE TABLE IF NOT EXISTS public.alpha (id int);\n-- CREATE TABLE ghost\n")
    (folder / "0002_b.up.sql").write_text("ALTER TABLE alpha ADD COLUMN note text, ADD CONSTRAINT c CHECK (true);")
    (folder / "0002_b.down.sql").write_text("CREATE TABLE never (id int);")
    (folder / "0003_c.up.sql").write_text("CREATE TABLE beta (id int); CREATE TABLE gamma (id int); DROP TABLE gamma;")
    admin = root / "scripts/admin"
    admin.mkdir(parents=True)
    (admin / "alpha_runtime_role.sql").write_text(
        "GRANT USAGE ON SCHEMA public TO app_role;\nGRANT SELECT, UPDATE (note) ON public.alpha, beta\n TO app_role;\n")


class TechnicalSummaryTests(unittest.TestCase):
    def test_migrations_tables_columns_and_drops(self):
        with tempfile.TemporaryDirectory() as tmp:
            fake_repo(Path(tmp))
            migrations = health.migration_tables(Path(tmp))
            checks = health.grant_checks(Path(tmp))
        self.assertEqual([number for number, _, _ in migrations], ["0001", "0002", "0003"])
        self.assertEqual(health.missing_migrations({"alpha", "alpha.note", "beta"}, migrations), [])
        self.assertEqual(health.missing_migrations({"alpha", "beta"}, migrations), ["0002"])
        self.assertEqual(health.missing_migrations({"alpha.note"}, migrations), ["0001", "0003"])
        self.assertEqual(checks, [
            ("alpha_runtime_role.sql", "app_role", "alpha", "", "SELECT"),
            ("alpha_runtime_role.sql", "app_role", "beta", "", "SELECT"),
            ("alpha_runtime_role.sql", "app_role", "alpha", "note", "UPDATE"),
            ("alpha_runtime_role.sql", "app_role", "beta", "note", "UPDATE")])

    def test_missing_grants_reads_the_failing_rows(self):
        checks = [("a.sql", "r", "t", "", "SELECT"), ("b.sql", "r", "t", "c", "UPDATE")]
        seen = []

        def run(*command):
            seen.append(command)
            return 0, "1"
        self.assertEqual(health.missing_grants(checks, run), ["b.sql"])
        self.assertEqual(seen[0][-1].count("has_column_privilege"), 1)
        self.assertEqual(health.missing_grants(checks, lambda *c: (1, "")), None)
        self.assertEqual(health.missing_grants([], run), [])

    def test_log_errors_keeps_names_never_messages(self):
        lines = ["Web: enabled on 127.0.0.1:8080", "Traceback (most recent call last):",
                 '  File "x.py", line 1', "KeyError: 'Toko Uji'", "",
                 "During handling of the above exception, another exception occurred:", "",
                 "Traceback (most recent call last):", '  File "y.py", line 2',
                 "telegram.error.TimedOut: Timed out", "Traceback (most recent call last):",
                 "  File", "something odd: secret text"]
        found = health.log_errors(lines)
        self.assertEqual(found["count"], 2)
        self.assertEqual(found["kinds"], [("KeyError", 1), ("TimedOut", 1), ("lainnya", 1)])
        self.assertNotIn("Toko Uji", str(found))
        self.assertNotIn("secret", str(found))
        self.assertEqual(health.features(["Web: enabled on x", "Campaigns: DISABLED", "Campaigns: DISABLED",
                                          "Content maker: enabled (claude)", "random: enabled"]),
                         {"on": ["Web", "Content maker"], "off": ["Campaigns"]})

    def test_advice_in_plain_words(self):
        self.assertEqual(health.advice(MONDAY, GOOD), [])
        tips = health.advice(MONDAY, {**GOOD, "disk": 80, "restore": None, "reboot": True,
                                      "migrations": {"missing": ["0041"]}, "grants": ["x.sql"],
                                      "errors": {"count": 3}})
        self.assertEqual(len(tips), 6)
        self.assertIn("Disk sudah 80%", tips[0])
        self.assertIn("Disk naik 6%", health.advice(MONDAY, {**GOOD, "disk": 47}, disk_before=41)[0])

    def test_write_status_is_readable_by_the_bot(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "status"
            health.write_status({"disk": 40, "advice": ["Tidak ada"]}, folder)
            path = folder / "teknis.json"
            self.assertEqual(json.loads(path.read_text())["disk"], 40)
            self.assertEqual(path.stat().st_mode & 0o777, 0o644)
            self.assertEqual(list(folder.glob("*.tmp")), [])

    def test_technical_summary_has_no_log_text(self):
        def run(*command):
            joined = " ".join(command)
            if "ActiveEnterTimestamp" in joined:
                return 0, "ActiveEnterTimestamp=@1766275200"
            if "journalctl" in joined:
                return 0, "Campaigns: enabled\nTraceback (most recent call last):\nValueError: Toko Uji"
            if "pg_tables" in joined:
                return 0, "alpha"
            if "has_table_privilege" in joined:
                return 0, ""
            if "git" in joined:
                return 0, "554f7f4\t1766275200\tMerge pull request #549 from x/y"
            return 127, ""
        found = health.technical(NOW, {}, {}, run, backup=lambda: NOW - timedelta(hours=3), disk=lambda: 40)
        self.assertEqual(found["code"]["pr"], "549")
        self.assertEqual(found["errors"], {"count": 1, "kinds": [("ValueError", 1)]})
        self.assertEqual(found["features"], {"on": ["Campaigns"], "off": []})
        self.assertIsNone(found["photo_ai"])
        self.assertTrue(found["backup"]["ok"])
        self.assertNotIn("Toko Uji", json.dumps(found))


class WeeklyReportTests(unittest.TestCase):
    def week(self, problems=None):
        state = {}
        for n in range(7, 0, -1):
            day = MONDAY - timedelta(days=n)
            state = health.track_day(state, day, (problems or {}).get(n, {}), 35 + (7 - n))
        return state

    def test_monday_report_once_with_advice(self):
        state = self.week({3: {"bot": "x"}, 2: {"backup": "y"}})
        text, state = health.weekly(MONDAY, state, GOOD)
        self.assertIn("Laporan teknis mingguan AIOS (14-12 s.d. 20-12-2026)", text)
        self.assertIn("Sehat penuh: 5 dari 7 hari tercatat", text)
        self.assertIn("Backup baik: 6 dari 7 hari", text)
        self.assertIn("Gangguan: backup 1 hari, bot 1 hari", text)
        self.assertIn("Disk terpakai: 41% (awal minggu 35%)", text)
        self.assertIn("Disk naik 6%", text)
        self.assertIn("Backup tidak lengkap", text)
        self.assertEqual(health.weekly(MONDAY.replace(hour=8), state, GOOD)[0], None)

    def test_not_on_other_days_or_before_seven(self):
        self.assertEqual(health.weekly(MONDAY.replace(hour=6), {}, GOOD)[0], None)
        self.assertEqual(health.weekly(MONDAY + timedelta(days=1), {}, GOOD)[0], None)

    def test_quiet_week_and_new_install(self):
        text, _ = health.weekly(MONDAY, self.week(), {**GOOD, "disk": 36})
        self.assertIn("Tidak ada yang perlu dilakukan", text)
        self.assertIn("Minggu lalu belum tercatat", health.weekly(MONDAY, {}, GOOD)[0])

    def test_days_are_kept_two_weeks(self):
        state = {"days": {"2026-11-01": {"p": [], "disk": 1}}}
        state = health.track_day(state, MONDAY, {"disk": "x"}, 40)
        state = health.track_day(state, MONDAY, {}, 41)
        self.assertEqual(state["days"], {"2026-12-21": {"p": ["disk"], "disk": 41}})


class DeployCheckTests(unittest.TestCase):
    def check(self, head="abc", origin="abc", active="active", start=200, moved=100, tables="alpha\nalpha.note\nbeta",
              grants="", journal="Web: enabled on x\nCampaigns: DISABLED"):
        def run(*command):
            joined = " ".join(command)
            if "rev-parse HEAD" in joined:
                return 0, head
            if "rev-parse origin/main" in joined:
                return 0, origin
            if "log -1" in joined:
                return 0, "abc1234\t1766275200\tMerge pull request #550 from x/y"
            if "is-active" in joined:
                return 0, active
            if "ActiveEnterTimestamp" in joined:
                return 0, f"ActiveEnterTimestamp=@{start}"
            if "pg_tables" in joined:
                return (1, "") if tables is None else (0, tables)
            if "has_table_privilege" in joined:
                return 0, grants
            if "journalctl" in joined:
                return 0, journal
            raise AssertionError(joined)
        with tempfile.TemporaryDirectory() as tmp:
            fake_repo(Path(tmp))
            return health.deploy_check(run, Path(tmp), moved=lambda root: moved)

    def test_all_good(self):
        ok, lines = self.check()
        self.assertTrue(ok)
        self.assertEqual(lines[-1], "PASANG OK")
        self.assertIn("✅ Kode terbaru: abc1234 (PR #550).", lines)
        self.assertIn("✅ Migrasi database lengkap (terakhir 0003).", lines)
        self.assertIn("ℹ️ Nonaktif: Campaigns.", lines)

    def test_each_gap_is_named(self):
        cases = {
            "❌ Kode belum sama dengan GitHub; jalankan kotak pasang lagi.": {"origin": "def"},
            "❌ Bot belum dinyalakan ulang sesudah kode baru.": {"moved": 300},
            "❌ Bot tidak berjalan (status: failed).": {"active": "failed"},
            "❌ Migrasi belum terpasang: 0002.": {"tables": "alpha\nbeta"},
            "❌ Hak akses belum diberikan: alpha_runtime_role.sql.": {"grants": "0"},
            "❌ Database tidak terbaca.": {"tables": None},
            "❌ 1 kesalahan sejak bot dinyalakan (KeyError 1).": {
                "journal": "Traceback (most recent call last):\nKeyError: 'x'"},
        }
        for line, changes in cases.items():
            ok, lines = self.check(**changes)
            self.assertFalse(ok, line)
            self.assertIn(line, lines)
            self.assertEqual(lines[-1], "PASANG BELUM OK")

    def test_main_pasang_prints_and_needs_no_token(self):
        with patch.object(health, "deploy_check", lambda: (False, ["❌ x", "PASANG BELUM OK"])), \
                patch.dict(health.os.environ, {}, clear=True), patch("builtins.print") as printed:
            self.assertEqual(health.main(["--pasang"]), 1)
        self.assertIn("PASANG BELUM OK", printed.call_args.args[0])


if __name__ == "__main__":
    unittest.main()


class SecurityUpdatesTest(unittest.TestCase):
    """CT4: the pending updates are counted from a simulation, and the Owner is told."""

    SIMULATION = "\n".join([
        "Reading package lists...",
        "Inst libuji1 [1.0-1] (1.0-2 Ubuntu:24.04/noble-updates [amd64])",
        "Inst libuji2 [2.0-1] (2.0-1ubuntu0.1 Ubuntu:24.04/noble-security [amd64])",
        "Conf libuji1 (1.0-2 Ubuntu:24.04/noble-updates [amd64])",
    ])

    def test_counting(self):
        self.assertEqual(health.count_updates(self.SIMULATION), {"all": 2, "security": 1})
        self.assertEqual(health.count_updates(""), {"all": 0, "security": 0})

    def test_unreadable(self):
        self.assertIsNone(health.updates(lambda *command: (100, "")))
        self.assertEqual(health.updates(lambda *command: (0, self.SIMULATION))["security"], 1)

    def test_the_owner_is_told(self):
        tips = health.advice(MONDAY, {**GOOD, "updates": {"all": 5, "security": 2}})
        self.assertTrue(any("2 pembaruan keamanan" in tip for tip in tips))
        tips = health.advice(MONDAY, {**GOOD, "updates": {"all": 5, "security": 0}})
        self.assertFalse(any("pembaruan keamanan" in tip for tip in tips))

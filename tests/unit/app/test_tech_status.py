from datetime import datetime, timedelta
import json
from pathlib import Path
import tempfile
import unittest
from zoneinfo import ZoneInfo

from core.app import tech_status

NOW = datetime(2026, 12, 21, 9, 0, tzinfo=ZoneInfo("Asia/Jakarta"))


def summary(**changes):
    data = {
        "checked_at": (NOW - timedelta(minutes=5)).isoformat(), "problems": {},
        "started_at": "2026-12-21T08:00+07:00", "photo_ai": True, "background_model": True,
        "backup": {"at": "2026-12-21T02:17+07:00", "ok": True},
        "restore": {"at": "2026-12-20T10:00:00+07:00", "same": True},
        "disk": 40, "memory": 50, "uptime_days": 12, "reboot": False, "updates": {"all": 3, "security": 0},
        "code": {"commit": "554f7f4", "at": "2026-12-21T08:00+07:00", "pr": "549"},
        "migrations": {"latest": "0041", "missing": []}, "grants": [],
        "errors": {"count": 0, "kinds": []}, "features": {"on": ["Web", "Campaigns"], "off": []},
    }
    data.update(changes)
    return data


def lamps(data):
    return {row.label: (row.lamp, row.text) for row in tech_status.rows(data, NOW)}


class TechStatusTests(unittest.TestCase):
    def test_a_healthy_server_is_all_green(self):
        found = lamps(summary())
        self.assertEqual({lamp for lamp, _ in found.values()}, {tech_status.GREEN})
        self.assertEqual(found["Versi kode"][1], "554f7f4 (PR #549), 21-12-2026")
        self.assertEqual(found["Migrasi database"][1], "Lengkap (terakhir 0041)")
        self.assertEqual(found["Uji pemulihan backup"][1], "Terakhir 20-12-2026 10:00: isi sama")
        self.assertEqual(tech_status.attention(tech_status.rows(summary(), NOW)), 0)

    def test_problems_turn_red_or_yellow(self):
        found = lamps(summary(
            checked_at=(NOW - timedelta(hours=2)).isoformat(), problems={"bot": "Bot AIOS tidak berjalan."},
            disk=88, memory=86, reboot=True, migrations={"latest": "0041", "missing": ["0041"]},
            grants=["campaign_plans_runtime_role.sql"], errors={"count": 2, "kinds": [["TimeoutError", 2]]},
            restore=None, background_model=False, photo_ai=None, updates={"all": 9, "security": 2}))
        self.assertEqual(found["Pembaruan server"],
                         (tech_status.YELLOW, "2 pembaruan keamanan dari 9 paket; jalankan kotak CT4 (cto.md)"))
        self.assertEqual(found["Pemeriksaan otomatis"][0], tech_status.RED)
        self.assertEqual(found["Bot"], (tech_status.RED, "Bot AIOS tidak berjalan."))
        self.assertEqual(found["Disk"][0], tech_status.RED)
        self.assertEqual(found["Memori"][0], tech_status.YELLOW)
        self.assertIn("dinyalakan ulang", found["Server"][1])
        self.assertEqual(found["Migrasi database"], (tech_status.RED, "Belum terpasang: 0041"))
        self.assertEqual(found["Hak akses database"][0], tech_status.RED)
        self.assertEqual(found["Kesalahan bot 24 jam"], (tech_status.YELLOW, "2 kali (TimeoutError 2)"))
        self.assertEqual(found["Uji pemulihan backup"][0], tech_status.YELLOW)
        self.assertEqual(found["Hapus latar belakang"][0], tech_status.YELLOW)
        self.assertEqual(found["AI baca foto"], (tech_status.GREY, "Tidak dipakai"))

    def test_missing_parts_show_grey_instead_of_failing(self):
        found = lamps({"checked_at": NOW.isoformat()})
        self.assertEqual(found["Migrasi database"], (tech_status.GREY, "Tidak terbaca"))
        self.assertEqual(found["Fitur"], (tech_status.GREY, "Tidak terbaca"))

    def test_load_and_advice(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "teknis.json"
            self.assertIsNone(tech_status.load(path))
            path.write_text("[1]")
            self.assertIsNone(tech_status.load(path))
            path.write_text(json.dumps(summary(advice=["Disk naik 6% dalam seminggu."])))
            data = tech_status.load(path)
        self.assertEqual(tech_status.advice(data), ["Disk naik 6% dalam seminggu."])
        self.assertEqual(tech_status.advice({}), [])


if __name__ == "__main__":
    unittest.main()

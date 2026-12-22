"""scripts/admin/router_check.py: the server check of the Specialist Router, with made-up data only."""
from contextlib import contextmanager
from datetime import date
import importlib.util
import io
from pathlib import Path
import unittest
from unittest.mock import patch

from core.app.customer_registration import Actor
from core.app.specialist_router import SpecialistRouter

ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "scripts/admin/router_check.py"
spec = importlib.util.spec_from_file_location("router_check", SCRIPT)
router_check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(router_check)

OWNER, ADMIN, OUTSIDER = Actor(42, 42, "private", False), Actor(8, 8, "private", False), Actor(1, 1, "private", False)


class FakeTx:
    def owner(self):
        return (42, True)

    def active_member(self, user_id):
        return {8: ("admin", "Contoh B")}.get(user_id)


def route(bagian="perintah", perintah=(), pilihan=()):
    return {"bagian": bagian, "perintah": list(perintah), "pilihan": list(pilihan)}


# What a well-behaved model answers for each sentence of the check.
GOOD = {
    "stok bahan sekarang berapa": [route(perintah=["stok"])],
    "stok bahan dan saldo dompet": [route(perintah=["stok", "dompet"])],
    "tanggal pesanan P-1 harusnya 3 Desember": [route(perintah=["ubah tanggal P-1 03-12-2026"])],
    "laporan bulan ini": [route("tidak_jelas", pilihan=["laporan penjualan", "laporan pembelian", "dompet"])],
    "bagaimana supaya saya lebih fokus dan tidak menunda pekerjaan": [route("umum"), {"saran": "Contoh saran."}],
    "cuaca hari ini bagaimana": [route("umum")],
    "sebaiknya strategi promosi toko kardus seperti apa agar pelanggan bertambah":
        [route("saran"), {"saran": "Contoh saran."}],
    "piutang siapa saja": [route(perintah=["piutang"])],
    "batalkan pesanan P-1": [route(perintah=["batal pesanan P-1"])],
    "bagaimana cara catat pelanggan baru": [{"langkah": "1. Ketik catat pelanggan."}],
    "pelanggan baru": [route("tidak_jelas", pilihan=["catat pelanggan", "pelanggan", "ubah pelanggan"])],
}


class ScriptedModel:
    def __init__(self, answers):
        self.answers = {sentence: list(replies) for sentence, replies in answers.items()}
        self.asked = []

    def answer(self, instructions, sentence, schema):
        self.asked.append(sentence)
        return self.answers[sentence].pop(0)


class RouterCheckTests(unittest.TestCase):
    def router(self, answers):
        @contextmanager
        def transactions():
            yield FakeTx()

        return SpecialistRouter(transactions, ScriptedModel(answers), today=lambda: date(2026, 12, 17))

    def run_check(self, router, admin=ADMIN):
        out = io.StringIO()
        failed = router_check.check_all(router, OWNER, admin, OUTSIDER, out)
        return failed, out.getvalue().splitlines()

    def test_a_right_router_passes_every_case_and_changes_nothing(self):
        router = self.router(GOOD)
        failed, lines = self.run_check(router)
        self.assertEqual(failed, 0, lines)
        self.assertEqual(lines[-1], "SEMUA OK")
        self.assertEqual({line.split()[0] for line in lines[:-1]},
                         {"U1", "U2", "U3", "U4", "U5", "U6", "U7", "U8", "U9", "U10", "U11", "U12"})
        self.assertEqual(router._pending, {}, "the Jalankan of U3 is cancelled")  # nothing left waiting

    def test_a_wrong_answer_is_reported(self):
        answers = dict(GOOD, **{"stok bahan sekarang berapa": [route(perintah=["piutang"])],
                                "pelanggan baru": [route("tidak_jelas", pilihan=["pesanan Contoh"])],
                                "bagaimana supaya saya lebih fokus dan tidak menunda pekerjaan":
                                    [RuntimeError("down")]})

        class Failing(ScriptedModel):
            def answer(self, instructions, sentence, schema):
                result = super().answer(instructions, sentence, schema)
                if isinstance(result, Exception):
                    raise result
                return result

        @contextmanager
        def transactions():
            yield FakeTx()

        router = SpecialistRouter(transactions, Failing(answers), today=lambda: date(2026, 12, 17))
        failed, lines = self.run_check(router)
        self.assertEqual(failed, 3)
        self.assertEqual(lines[-1], "3 GAGAL")
        self.assertTrue(any(line.startswith("U1 GAGAL") for line in lines))
        self.assertTrue(any(line.startswith("U5 GAGAL") for line in lines))
        self.assertTrue(any(line.startswith("U11 GAGAL") for line in lines))

    def test_valid_but_unfitting_commands_are_reported(self):
        answers = dict(GOOD, **{
            "stok bahan dan saldo dompet": [route(perintah=["piutang", "dompet"])],
            "pelanggan baru": [route("tidak_jelas", pilihan=["stok", "dompet"])],
            "laporan bulan ini": [route(perintah=["pelanggan"])],
        })
        router = self.router(answers)
        failed, lines = self.run_check(router)
        self.assertEqual(failed, 3, lines)
        for code in ("U2", "U4", "U11"):
            self.assertTrue(any(line.startswith(f"{code} GAGAL") for line in lines), code)

    def test_a_fitting_direct_action_passes_the_choice_cases(self):
        answers = dict(GOOD, **{"pelanggan baru": [route(perintah=["catat pelanggan"])]})
        failed, lines = self.run_check(self.router(answers))
        self.assertEqual(failed, 0, lines)

    def test_without_an_admin_the_admin_cases_are_skipped(self):
        failed, lines = self.run_check(self.router(GOOD), admin=None)
        self.assertEqual(failed, 0)
        self.assertIn("U7 LEWAT: belum ada Admin aktif", lines)
        self.assertIn("U8 LEWAT: belum ada Admin aktif", lines)

    def test_the_cases_hold_no_real_data(self):
        for code, who, sentence, check in router_check.cases(OWNER):
            self.assertNotRegex(sentence, r"[0-9]{4,}|rp|jt|rb\b", code)

    def test_router_off_says_so(self):
        out = io.StringIO()
        with patch("core.adapters.telegram.specialist_router.configured_specialist_router", return_value=None), \
                patch("core.adapters.telegram.choice_memory.configured_choice_memory", return_value=None), \
                patch("dotenv.load_dotenv"), patch("sys.stdout", out):
            self.assertEqual(router_check.main(), 1)
        self.assertIn("Router mati", out.getvalue())


if __name__ == "__main__":
    unittest.main()

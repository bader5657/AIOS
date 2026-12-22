from contextlib import contextmanager, redirect_stdout
from datetime import date
import io
import unittest

from core.app.admin_brain import (BUSY, CANCELLED, FAILED, ONLY_DECIDERS, STALE, UNKNOWN, AdminBrain, ModelChain,
                                  by_name,
                                  classify, command_from, instructions)
from core.app.business_members import DENIED
from core.app.customer_registration import Actor

OWNER = Actor(42, 42, "private", False)
ADMIN = Actor(8, 8, "private", False)
KARYAWAN = Actor(7, 7, "private", False)
TODAY = date(2026, 12, 11)


class FakeTx:
    def owner(self):
        return (42, True)

    def active_member(self, user_id):
        return {7: ("karyawan", "Budi"), 8: ("admin", "Ani")}.get(user_id)


class FakeModel:
    def __init__(self, answer):
        self.result, self.asked = answer, []

    def answer(self, instructions, sentence, schema):
        self.asked.append((instructions, sentence))
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


class AdminBrainTests(unittest.TestCase):
    def setUp(self):
        self.now = [1000.0]

        @contextmanager
        def transactions():
            yield FakeTx()

        self.transactions = transactions

    def brain(self, answer):
        model = FakeModel(answer)
        return AdminBrain(self.transactions, model, today=lambda: TODAY, clock=lambda: self.now[0]), model

    def test_only_known_one_line_commands_pass(self):
        for command in ("piutang", "Laporan penjualan bulan lalu", "laporan penjualan 11-2026", "pesanan",
                        "pesanan P-12", "pesanan Irfan", "pelanggan", "ubah pelanggan Irfan", "stok",
                        "stok barang", "sisa po", "harga", "harga SH EF 600x1000", "pemakaian 11-2026",
                        "laporan pembelian", "ekspor po 11-2026", "nota pdf P-3", "produk", "hpp", "status"):
            self.assertEqual(classify(command), "read", command)
        for command in ("ubah tanggal P-1 03-12-2026", "ubah tanggal N-5 03-12-2026",
                        "ubah tanggal bayar P-1 07-12-2026", "bayar P-1 1.500.000 transfer",
                        "nota P-1 kirim", "nota P-1 ambil 03-12-2026", "batal pesanan P-1"):
            self.assertEqual(classify(command), "write", command)
        for command in ("", "hapus semua data", "Pesanan:\nPelanggan: Irfan", "daftar", "pengguna",
                        "koreksi barang masuk", "update stok", "biaya 1.000.000 per bulan", "x" * 300,
                        "piutang\nbatal pesanan P-1", None, "ubah tanggal"):
            self.assertIsNone(classify(command), command)

    def test_creative_commands_read_only(self):
        for command in ("buat kampanye bulan depan", "kampanye", "kampanye K-3", "ide video Produk Uji A"):
            self.assertEqual(classify(command), "read", command)

    def test_knowledge_commands(self):
        for command in ("pengetahuan", "pengetahuan P-3", "tanya: gramatur kardus makanan"):
            self.assertEqual(classify(command), "read", command)
        self.assertEqual(classify("sembunyikan pengetahuan P-3"), "write")

    def test_the_answer_is_checked(self):
        self.assertEqual(command_from({"perintah": "  `piutang` "}), "piutang")
        self.assertEqual(command_from('{"perintah": "laporan   penjualan"}'), "laporan penjualan")
        for answer in ({"perintah": ""}, {"perintah": "rm -rf /"}, {}, "bukan json", None, {"perintah": 5}):
            self.assertIsNone(command_from(answer))

    def test_instructions_carry_today_and_the_catalog_only(self):
        text = instructions(TODAY)
        self.assertIn("Hari ini 11-12-2026", text)
        self.assertIn("batal pesanan P-12", text)

    def test_owner_and_admin_only(self):
        brain, _ = self.brain({"perintah": "piutang"})
        self.assertIsNone(brain.allowed(OWNER))
        self.assertIsNone(brain.allowed(ADMIN))
        self.assertEqual(brain.allowed(KARYAWAN), ONLY_DECIDERS)
        self.assertEqual(brain.allowed(Actor(99, 99, "private", False)), DENIED)
        self.assertEqual(brain.allowed(Actor(42, -5, "group", False)), DENIED)

    def test_a_read_command_runs_at_once_and_is_named(self):
        brain, model = self.brain({"perintah": "piutang"})
        outcome = brain.think(OWNER, "  siapa saja yang masih\nutang? ")
        self.assertEqual(outcome.run, "piutang")
        self.assertEqual(outcome.replies[0].text, "🧠 Saya jalankan: piutang")
        self.assertEqual(model.asked[0][1], "siapa saja yang masih utang?")

    def test_unknown_and_failure(self):
        for answer in ({"perintah": ""}, {"perintah": "hapus data"}):
            brain, _ = self.brain(answer)
            outcome = brain.think(OWNER, "cuaca hari ini")
            self.assertIsNone(outcome.run)
            self.assertEqual(outcome.replies[0].text, UNKNOWN)
        brain, _ = self.brain(RuntimeError("connection refused"))
        self.assertEqual(brain.think(OWNER, "piutang?").replies[0].text, FAILED)
        brain, model = self.brain({"perintah": "piutang"})
        self.assertEqual(brain.think(OWNER, "   ").replies[0].text, UNKNOWN)
        self.assertEqual(model.asked, [])

    def test_a_change_by_customer_name_shows_the_orders(self):
        for command in ("ubah tanggal Irfan 04-12-2026", "ubah tanggal pesanan Irfan 4-12-2026",
                        "ubah tanggal bayar Irfan 07-12-2026", "bayar Irfan 2.000.000 transfer",
                        "nota Irfan kirim", "batal pesanan Irfan"):
            self.assertEqual(by_name(command), "pesanan Irfan", command)
        for command in ("ubah tanggal P-1 04-12-2026", "piutang", "bayar 2.000.000", None, "batal pesanan p3",
                        "ubah tanggal " + "x" * 80 + " 04-12-2026"):
            self.assertIsNone(by_name(command), command)
        brain, _ = self.brain({"perintah": "ubah tanggal Irfan 04-12-2026"})
        outcome = brain.think(OWNER, "tanggal pesanan Irfan salah, harusnya 4 Desember")
        self.assertEqual(outcome.run, "pesanan Irfan")
        self.assertIn("Kirim lagi kalimatnya dengan nomor pesanan", outcome.replies[0].text)
        self.assertEqual(brain._pending, {})

    def test_examples_teach_the_name_case(self):
        self.assertIn('"tanggal pesanan Irfan salah, harusnya 4 Desember" -> {"perintah": "pesanan Irfan"}',
                      instructions(TODAY))
        self.assertIn("ubah tanggal P-1 03-12-2026", instructions(TODAY))
        later = instructions(date(2027, 3, 1))
        self.assertIn("ubah tanggal P-1 03-12-2027", later)
        self.assertNotIn("2026", later)
        self.assertNotIn("{year}", later)

    def test_one_sentence_at_a_time(self):
        brain, _ = self.brain({"perintah": "piutang"})
        brain._thinking.acquire()
        self.assertEqual(brain.think(OWNER, "piutang?").replies[0].text, BUSY)
        brain._thinking.release()
        self.assertEqual(brain.think(OWNER, "piutang?").run, "piutang")

    def test_a_write_command_waits_for_the_button(self):
        brain, _ = self.brain({"perintah": "ubah tanggal P-1 03-12-2026"})
        outcome = brain.think(OWNER, "tanggal pesanan P-1 harusnya 3 Desember")
        self.assertIsNone(outcome.run)
        reply = outcome.replies[0]
        self.assertIn("ubah tanggal P-1 03-12-2026", reply.text)
        (run, cancel), = reply.buttons
        self.assertEqual(run[0], "✅ Jalankan")
        # Someone else, another chat, or an unknown token: nothing runs.
        self.assertEqual(brain.press(ADMIN, run[1]).replies[0].text, STALE)
        self.assertEqual(brain.press(Actor(42, 43, "private", False), run[1]).replies[0].text, STALE)
        self.assertIsNone(brain.press(OWNER, "pg:admin:1:2"))
        outcome = brain.press(OWNER, run[1])
        self.assertEqual(outcome.run, "ubah tanggal P-1 03-12-2026")
        # Used once.
        self.assertEqual(brain.press(OWNER, run[1]).replies[0].text, STALE)

    def test_cancel_expiry_and_role_at_press_time(self):
        brain, _ = self.brain({"perintah": "batal pesanan P-1"})
        (_, cancel), = brain.think(OWNER, "batalkan pesanan P-1").replies[0].buttons
        outcome = brain.press(OWNER, cancel[1])
        self.assertEqual(outcome.replies[0].text, CANCELLED)
        self.assertIsNone(outcome.run)
        (run, _), = brain.think(OWNER, "batalkan pesanan P-1").replies[0].buttons
        self.now[0] += 601
        self.assertEqual(brain.press(OWNER, run[1]).replies[0].text, STALE)
        # The Owner no longer allowed when pressing: refused.
        brain, _ = self.brain({"perintah": "batal pesanan P-1"})
        (run, _), = brain.think(OWNER, "batalkan pesanan P-1").replies[0].buttons
        brain._transactions = self.demoted
        self.assertEqual(brain.press(OWNER, run[1]).replies[0].text, DENIED)

    def test_an_admin_gets_no_jalankan_for_a_change(self):
        # Decision Engine O10: a change on the AI's suggestion is for the Owner only.
        brain, _ = self.brain({"perintah": "batal pesanan P-1"})
        reply = brain.think(ADMIN, "batalkan pesanan P-1").replies[0]
        self.assertEqual(reply.buttons, ())
        self.assertIn("Tidak dijalankan lewat Otak", reply.text)
        self.assertIn("batal pesanan P-1", reply.text)

    @staticmethod
    @contextmanager
    def demoted():
        tx = FakeTx()
        tx.active_member = lambda user_id: None
        tx.owner = lambda: (99, True)  # someone else is the Owner now
        yield tx

    def test_pending_buttons_are_bounded(self):
        brain, _ = self.brain({"perintah": "batal pesanan P-1"})
        for _ in range(60):
            brain.think(OWNER, "batalkan P-1")
        self.assertLessEqual(len(brain._pending), 50)


class ModelChainTests(unittest.TestCase):
    def test_claude_first_and_the_local_model_only_when_it_fails(self):
        claude, local = FakeModel({"perintah": "piutang"}), FakeModel({"perintah": "stok"})
        self.assertEqual(ModelChain(claude, local).answer("a", "utang?", {}), {"perintah": "piutang"})
        self.assertEqual(local.asked, [])
        claude.result = TimeoutError("http://secret@example")
        claude.name = "Claude"
        log = io.StringIO()
        with redirect_stdout(log):
            self.assertEqual(ModelChain(claude, local).answer("a", "rahasia pelanggan", {}), {"perintah": "stok"})
        self.assertEqual(local.asked, [("a", "rahasia pelanggan")])
        self.assertIn("Admin brain: Claude unavailable (TimeoutError)", log.getvalue())
        self.assertNotIn("rahasia", log.getvalue())
        self.assertNotIn("secret", log.getvalue())

    def test_money_talk_never_reaches_claude(self):
        from core.app.finance import private_sentence
        claude, local = FakeModel({"perintah": "piutang"}), FakeModel({"perintah": "dompet"})
        chain = ModelChain(claude, local, keep_local=private_sentence)
        self.assertEqual(chain.answer("a", "berapa saldo BCA saya", {}), {"perintah": "dompet"})
        self.assertEqual(claude.asked, [])
        self.assertEqual(chain.answer("a", "stok kardus berapa", {}), {"perintah": "piutang"})
        self.assertEqual(claude.asked, [("a", "stok kardus berapa")])

    def test_when_every_model_fails_the_brain_says_so(self):
        brain = AdminBrain(lambda: _tx(), ModelChain(FakeModel(OSError()), FakeModel(OSError())), today=lambda: TODAY)
        with redirect_stdout(io.StringIO()):
            self.assertEqual(brain.think(OWNER, "utang?").replies[0].text, FAILED)


@contextmanager
def _tx():
    yield FakeTx()


if __name__ == "__main__":
    unittest.main()

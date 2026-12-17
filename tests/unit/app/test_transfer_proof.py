"""Bukti transfer dari foto. Every name and amount here is made-up test data."""
from contextlib import contextmanager
from datetime import date
from decimal import Decimal
import unittest
from unittest.mock import Mock, patch

from core.app.business_members import Reply
from core.app.choice_memory import ChoiceMemory, key
from core.app.customer_registration import Actor
from core.app.transfer_proof import (
    HOW, NOT_READY, ONLY_DECIDERS, TransferProofs, caption_direction, command_kind, is_callback, is_photo_request, money,
    proof_from_reading, same_name,
)

OWNER = Actor(42, 42, "private", False)
ADMIN = Actor(8, 8, "private", False)
KARYAWAN = Actor(7, 7, "private", False)
TODAY = date(2026, 12, 14)
CATEGORIES = [(1, "bahan baku", "usaha"), (2, "listrik", "usaha"), (3, "lain-lain", "usaha"),
              (4, "penjualan", "usaha"), (5, "modal", "usaha"), (6, "ongkir", "usaha")]


def reading(**changes):
    base = {"direction_text": "", "amount_text": "Rp 123.456,00", "date_text": "12 Des 2026",
            "sender_name": "", "recipient_name": "", "note_text": "", "status_text": "Berhasil", "unclear": []}
    base.update(changes)
    return base


class FakeTx:
    def __init__(self, s):
        self.s = s

    def owner(self):
        return (42, True)

    def active_member(self, user_id):
        return {8: ("admin", "Admin Uji"), 7: ("karyawan", "Karyawan Uji")}.get(user_id)

    def finance_ready(self):
        return self.s.get("ready", True)

    def sales_ready(self):
        return True

    def finance_wallets(self, include_closed=False):
        return self.s["wallets"]

    def finance_categories(self):
        return CATEGORIES

    def customers(self):
        return [("c1", "Toko Contoh Satu", "Kota Uji"), ("c2", "Pelanggan Dua", "Kota Uji")] + self.s.get("more", [])

    def finance_same_entries(self, kind, amount, day):
        return [n for n, k, a, d in self.s.get("entries", []) if (k, a, d) == (kind, amount, day)]

    def finance_sales_payments(self, start, end):
        return [(d, a, m) for d, a, m in self.s.get("payments", []) if start <= d < end]

    def suppliers(self):
        return [(1, "CV Karton Uji"), (2, "PT Kertas Contoh")]

    def sales_summaries(self, customer_id=None, limit=2000):
        return [s for s in self.s.get("orders", []) if customer_id is None or s["customer_id"] == customer_id]

    # Memori pilihan (migration 0031), the same table as Admin usaha.

    def choice_memory_ready(self):
        return self.s.get("memories") is not None

    def choice_memories(self):
        return list(self.s["memories"])

    def add_choice_memory(self, read, read_key, chosen, kind, actor_reference):
        old = next((r for r in self.s["memories"] if r[2] == read_key and r[4] == kind), None)
        self.s["memories"] = [r for r in self.s["memories"] if r is not old]
        self.s["memories"].append((len(self.s["memories"]) + 10, read, read_key, chosen, kind, None, 0))
        return None if old is None else old[3]

    def use_choice_memories(self, memory_ids):
        self.s["used"] = self.s.get("used", []) + list(memory_ids)


def order(number, customer_id="c1", total=500_000, paid=0, city="Kota Uji"):
    return {"number": number, "customer": "Toko Contoh Satu", "city": city, "customer_id": customer_id,
            "order_date": date(2026, 12, min(number, 28)), "tempo_days": 0, "direct": False, "total": Decimal(total),
            "paid": Decimal(paid), "ordered": 1, "delivered": 1}


WALLETS = [(1, "Kas Toko", "usaha", Decimal(0), date(2026, 1, 1), "tunai"),
           (2, "BCA", "campuran", Decimal(0), date(2026, 1, 1), "transfer")]


def service(orders=(), wallets=WALLETS, own=(), ready=True, sales=True, more=(), entries=(), payments=(),
            clock=lambda: 0.0, memories=None, with_state=False):
    state = {"wallets": list(wallets), "orders": list(orders), "ready": ready, "more": list(more),
             "entries": list(entries), "payments": list(payments),
             "memories": None if memories is None else list(memories)}

    @contextmanager
    def transactions():
        yield FakeTx(state)

    finance, sales_service = Mock(), Mock()
    finance.handle.return_value = [Reply(42, "✅ K-1 tercatat")]
    sales_service.handle.return_value = [Reply(42, "✅ Pembayaran tercatat.")]
    memory = ChoiceMemory(transactions) if memories is not None else None
    found = TransferProofs(transactions, finance, sales_service if sales else None, own_names=own,
                           today=lambda: TODAY, clock=clock, memory=memory)
    if with_state:
        return found, finance, sales_service, memory, state
    return found, finance, sales_service


def memory_row(memory_id, read, chosen, kind):
    return (memory_id, read, key(read), chosen, kind, None, 0)


def token_of(reply):
    rows = reply.buttons
    return rows[0][0][1].split(":")[1]


def labels(reply):
    return [label for row in reply.buttons for label, _ in row]


class ParsingTests(unittest.TestCase):
    def test_amounts(self):
        for text, value in (("Rp 123.456,00", 123456), ("IDR 123,456.00", 123456), ("Rp123.456", 123456),
                            ("123456", 123456), ("Rp 1.000.000", 1000000), ("Rp 10.000,50", 10001),
                            ("Rp 10.000,-", 10000), ("123456.00", 123456)):
            self.assertEqual(money(text), Decimal(value), text)
        for text in ("", "Rp", "saldo", "1.23.4", "0", "Rp 0,00", None, 12):
            self.assertIsNone(money(text), text)

    def test_reading(self):
        proof = proof_from_reading(reading(direction_text="Transfer Masuk", sender_name="TOKO CONTOH SATU",
                                           unclear=["jumlah", ""]))
        self.assertEqual((proof.amount, proof.day, proof.direction, proof.sender, proof.unclear),
                         (Decimal(123456), date(2026, 12, 12), "IN", "TOKO CONTOH SATU", ("jumlah",)))
        self.assertEqual(proof_from_reading(reading(direction_text="DB")).direction, "OUT")
        self.assertIsNone(proof_from_reading(reading(direction_text="Transfer Berhasil")).direction)
        self.assertTrue(proof_from_reading(reading(status_text="Gagal")).failed)
        self.assertIsNone(proof_from_reading(reading(date_text="kemarin")).day)
        with self.assertRaises(ValueError):
            proof_from_reading(["not", "a", "reading"])

    def test_names(self):
        self.assertTrue(same_name("TOKO CONTOH SATU", "Toko Contoh Satu"))
        self.assertTrue(same_name("CV. KARTON UJI", "CV Karton Uji"))
        self.assertTrue(same_name("BPK KARTON UJI", "Karton Uji"))
        # Banks cut long names: two whole words and the start of the registered name.
        self.assertTrue(same_name("PELANGGAN DU", "Pelanggan Dua"))
        self.assertFalse(same_name("PELANGGAN", "Pelanggan Dua"))
        self.assertTrue(same_name("KERTAS CONTOH JAYA", "PT Kertas Contoh"))
        self.assertTrue(same_name("CONTOH SATU", "Toko Contoh Satu"))  # "Toko" is a form word
        self.assertFalse(same_name("CONTOH DUA", "Toko Contoh Satu"))
        self.assertFalse(same_name("", "Toko Contoh Satu"))
        self.assertFalse(same_name("ABC", "ABC"))

    def test_commands(self):
        for text in ("bukti transfer", " Bukti  Transfer ", "bukti tf", "catat transfer"):
            self.assertTrue(is_photo_request(text))
            self.assertEqual(command_kind(text), "help")
        for text in ("transfer", "masuk 1jt modal", None, "bukti transfer 1jt"):
            self.assertFalse(is_photo_request(text))
        for text, direction in (("pemasukan", "IN"), (" Pengeluaran ", "OUT"), ("bukti transfer", None)):
            self.assertTrue(is_photo_request(text))
            self.assertEqual(caption_direction(text), direction)
        # Typed alone they are not this command: they stay with the other handlers.
        self.assertIsNone(command_kind("pemasukan"))
        self.assertIsNone(command_kind("pengeluaran"))
        self.assertTrue(is_callback("fbt:0123456789ab:y"))
        self.assertTrue(is_callback("fbt:0123456789ab:12"))
        self.assertFalse(is_callback("fbt:0123456789ab:x"))
        self.assertFalse(is_callback("fimp:0123456789ab:s"))


class RecommendationTests(unittest.TestCase):
    def test_money_in_from_a_customer_with_one_open_order(self):
        found, finance, sales = service(orders=[order(7), order(3, paid=500_000)])
        [reply] = found.prepare(OWNER, reading(direction_text="masuk", sender_name="TOKO CONTOH SATU",
                                               recipient_name="PEMILIK UJI"))
        self.assertIn("Usulan: PEMASUKAN · pembayaran pesanan P-0007", reply.text)
        self.assertIn("pengirim cocok dengan pelanggan Toko Contoh Satu", reply.text)
        self.assertEqual(labels(reply), ["✅ Ya", "✏️ Ubah", "❌ Batal"])
        # Nothing is saved before Ya.
        finance.handle.assert_not_called()
        sales.handle.assert_not_called()
        replies = found.press(OWNER, f"fbt:{token_of(reply)}:y")
        sales.handle.assert_called_once_with(OWNER, "bayar P-0007 123456 transfer 12-12-2026")
        self.assertEqual(replies[0].text, "Dicatat dengan perintah: bayar P-0007 123456 transfer 12-12-2026")
        self.assertEqual(replies[1].text, "✅ Pembayaran tercatat.")
        # A preview is used once.
        self.assertIn("sudah tidak berlaku", found.press(OWNER, f"fbt:{token_of(reply)}:y")[0].text)

    def test_money_out_to_a_supplier_is_bahan_baku(self):
        found, finance, _ = service()
        [reply] = found.prepare(OWNER, reading(direction_text="keluar", recipient_name="CV KARTON UJI"))
        self.assertIn("Usulan: PENGELUARAN · bahan baku · dompet BCA", reply.text)
        found.press(OWNER, f"fbt:{token_of(reply)}:y")
        finance.handle.assert_called_once_with(
            OWNER, "keluar 123456 bahan baku bukti transfer dari BCA tgl 12-12-2026")

    def test_own_names_tell_the_direction(self):
        found, finance, _ = service(own=["Pemilik Uji"])
        [reply] = found.prepare(OWNER, reading(sender_name="PEMILIK UJI", recipient_name="CV KARTON UJI"))
        self.assertIn("Usulan: PENGELUARAN · bahan baku", reply.text)
        [reply] = found.prepare(OWNER, reading(sender_name="TOKO CONTOH SATU", recipient_name="PEMILIK UJI"))
        # Money in from a customer without an open order: the bot asks.
        self.assertIn("tidak ada pesanan yang masih punya sisa bayar", reply.text)
        self.assertNotIn("✅ Ya", labels(reply))

    def test_other_money_out_asks_with_costs_first(self):
        found, finance, _ = service()
        [reply] = found.prepare(OWNER, reading(direction_text="keluar", recipient_name="ORANG LAIN UJI"))
        self.assertIn("Bot belum bisa mengusulkan: penerima tidak cocok dengan supplier terdaftar", reply.text)
        names = labels(reply)
        self.assertNotIn("✅ Ya", names)
        self.assertEqual(names[:4], ["⬆️ Bahan baku", "⬆️ Listrik", "⬆️ Ongkir", "⬆️ Lain-lain"])
        self.assertIn("⬇️ Penjualan", names)  # a misread direction can still be fixed
        index = reply.buttons[0][1][1]  # Listrik
        found.press(OWNER, index)
        finance.handle.assert_called_once_with(OWNER, "keluar 123456 listrik bukti transfer dari BCA tgl 12-12-2026")

    def test_unknown_direction_or_conflict_asks(self):
        found, _, _ = service()
        [reply] = found.prepare(OWNER, reading(sender_name="SIAPA UJI", recipient_name="SIAPA LAIN"))
        self.assertIn("arah transfer (masuk atau keluar) tidak terbaca", reply.text)
        [reply] = found.prepare(OWNER, reading(direction_text="masuk", recipient_name="CV KARTON UJI"))
        self.assertIn("tidak sama dengan nama pengirim / penerima", reply.text)
        self.assertNotIn("✅ Ya", labels(reply))

    def test_several_open_orders_are_offered(self):
        found, _, sales = service(orders=[order(7), order(9)])
        [reply] = found.prepare(OWNER, reading(direction_text="masuk", sender_name="TOKO CONTOH SATU"))
        self.assertIn("ada 2 pesanan yang masih punya sisa bayar", reply.text)
        self.assertEqual(labels(reply)[:2], ["⬇️ Bayar P-0007", "⬇️ Bayar P-0009"])
        found.press(OWNER, reply.buttons[0][1][1])
        sales.handle.assert_called_once_with(OWNER, "bayar P-0009 123456 transfer 12-12-2026")

    def test_same_name_in_two_towns_stays_a_question(self):
        found, _, sales = service(orders=[order(7), order(9, customer_id="c3", paid=500_000, city="Kota Lain")],
                                  more=[("c3", "Toko Contoh Satu", "Kota Lain")])
        [reply] = found.prepare(OWNER, reading(direction_text="masuk", sender_name="TOKO CONTOH SATU"))
        self.assertNotIn("✅ Ya", labels(reply))
        self.assertIn("ada 2 pelanggan dengan nama itu", reply.text)
        self.assertIn("Toko Contoh Satu (Kota Lain)", reply.text)
        found, _, _ = service(orders=[order(7), order(9, customer_id="c3", city="Kota Lain")],
                              more=[("c3", "Toko Contoh Satu", "Kota Lain")])
        [reply] = found.prepare(OWNER, reading(direction_text="masuk", sender_name="TOKO CONTOH SATU"))
        self.assertEqual(labels(reply)[:2], ["⬇️ Bayar P-0007 Kota Uji", "⬇️ Bayar P-0009 Kota Lain"])

    def test_every_open_order_is_reachable(self):
        found, _, _ = service(orders=[order(n) for n in range(1, 24)])
        [reply] = found.prepare(OWNER, reading(direction_text="masuk", sender_name="TOKO CONTOH SATU"))
        names = labels(reply)
        self.assertEqual(sum(name.startswith("⬇️ Bayar") for name in names), 20)
        self.assertIn("3 pesanan lain tidak muncul sebagai tombol, ketik sendiri", reply.text)
        found, _, _ = service(orders=[order(n) for n in range(1, 6)])
        [reply] = found.prepare(OWNER, reading(direction_text="masuk", sender_name="TOKO CONTOH SATU"))
        self.assertEqual(sum(name.startswith("⬇️ Bayar") for name in labels(reply)), 5)

    def test_a_refused_command_is_not_called_recorded(self):
        found, _, sales = service(orders=[order(7)])
        sales.handle.return_value = [Reply(42, "P-0007 sudah dibatalkan.")]
        [reply] = found.prepare(OWNER, reading(direction_text="masuk", sender_name="TOKO CONTOH SATU"))
        token = token_of(reply)
        replies = found.press(OWNER, f"fbt:{token}:y")
        self.assertTrue(replies[0].text.startswith("Belum tercatat."))
        self.assertNotIn("Dicatat", " ".join(r.text for r in replies))
        self.assertEqual(replies[1].text, "P-0007 sudah dibatalkan.")
        self.assertIn("Pilih yang benar:", replies[2].text)
        # The preview stays usable: another choice still works.
        sales.handle.return_value = [Reply(42, "✅ Pembayaran tercatat.")]
        self.assertTrue(found.press(OWNER, f"fbt:{token}:y")[0].text.startswith("Dicatat"))

    def test_the_caption_sets_the_direction(self):
        found, finance, _ = service()
        # Nothing on the paper says the direction; the caption does.
        [reply] = found.prepare(OWNER, reading(recipient_name="CV KARTON UJI"), "pengeluaran")
        self.assertIn("Usulan: PENGELUARAN · bahan baku", reply.text)
        # The caption wins over a direction word read from the paper.
        found, _, _ = service()
        [reply] = found.prepare(OWNER, reading(direction_text="masuk", recipient_name="CV KARTON UJI"),
                                "Pengeluaran")
        self.assertIn("Usulan: PENGELUARAN · bahan baku", reply.text)
        found, _, sales = service(orders=[order(7)])
        [reply] = found.prepare(OWNER, reading(sender_name="TOKO CONTOH SATU"), "pemasukan")
        self.assertIn("Usulan: PEMASUKAN · pembayaran pesanan P-0007", reply.text)
        # Money in from someone unknown: still a question, income choices first.
        found, _, _ = service(orders=[order(7)])
        [reply] = found.prepare(OWNER, reading(sender_name="ORANG LAIN UJI"), "pemasukan")
        self.assertIn("pengirim tidak cocok dengan pelanggan terdaftar", reply.text)
        self.assertTrue(labels(reply)[0].startswith("⬇️"))
        # A supplier name in a pemasukan is not taken as money out.
        found, _, _ = service()
        [reply] = found.prepare(OWNER, reading(sender_name="CV KARTON UJI"), "pemasukan")
        self.assertNotIn("✅ Ya", labels(reply))

    def test_a_possible_double_is_shown_and_never_one_tap(self):
        found, finance, _ = service(entries=[(12, "OUT", Decimal(123456), date(2026, 12, 12))])
        [reply] = found.prepare(OWNER, reading(direction_text="keluar", recipient_name="CV KARTON UJI"))
        self.assertIn("Mungkin dobel: sudah ada catatan K-12 (keluar, jumlah dan tanggal sama).", reply.text)
        self.assertIn("mungkin sudah tercatat, periksa dulu", reply.text)
        self.assertNotIn("✅ Ya", labels(reply))
        # Another day or direction is no double.
        found, _, _ = service(entries=[(12, "IN", Decimal(123456), date(2026, 12, 12)),
                                       (13, "OUT", Decimal(123456), date(2026, 12, 11))])
        [reply] = found.prepare(OWNER, reading(direction_text="keluar", recipient_name="CV KARTON UJI"))
        self.assertNotIn("dobel", reply.text)
        self.assertIn("✅ Ya", labels(reply))

    def test_doubles_with_order_payments_and_waiting_photos(self):
        found, _, _ = service(orders=[order(7)], payments=[(date(2026, 12, 12), Decimal(123456), "transfer")])
        [reply] = found.prepare(OWNER, reading(direction_text="masuk", sender_name="TOKO CONTOH SATU"))
        self.assertIn("sudah ada 1 pembayaran pesanan dengan jumlah dan tanggal sama", reply.text)
        self.assertNotIn("✅ Ya", labels(reply))
        now = [0.0]
        found, _, _ = service(clock=lambda: now[0])
        found.prepare(OWNER, reading(direction_text="keluar", recipient_name="CV KARTON UJI"))
        now[0] = 180.0
        [reply] = found.prepare(OWNER, reading(direction_text="keluar", recipient_name="CV KARTON UJI"))
        self.assertIn("foto dengan jumlah dan tanggal yang sama sedang menunggu jawaban (dikirim 3 menit lalu)",
                      reply.text)
        # From another person, and with an unreadable date that means today.
        now[0] = 0.0
        found, _, _ = service(clock=lambda: now[0])
        found.prepare(ADMIN, reading(direction_text="keluar", recipient_name="CV KARTON UJI", date_text="14/12/2026"))
        [reply] = found.prepare(OWNER, reading(direction_text="keluar", recipient_name="CV KARTON UJI", date_text=""))
        self.assertIn("sedang menunggu jawaban", reply.text)
        self.assertNotIn("✅ Ya", labels(reply))
        # Unknown direction: both directions are checked.
        found, _, _ = service(entries=[(12, "IN", Decimal(123456), date(2026, 12, 12))])
        [reply] = found.prepare(OWNER, reading())
        self.assertIn("K-12 (masuk", reply.text)

    def test_ubah_wallet_and_batal(self):
        found, finance, _ = service()
        [reply] = found.prepare(OWNER, reading(direction_text="keluar", recipient_name="CV KARTON UJI"))
        token = token_of(reply)
        [choose] = found.press(OWNER, f"fbt:{token}:u")
        self.assertIn("Pilih yang benar:", choose.text)
        self.assertIn("🔁 Dompet lain", labels(choose))
        [moved] = found.press(OWNER, f"fbt:{token}:w")
        self.assertIn("Dompet: Kas Toko", moved.text)
        found.press(OWNER, f"fbt:{token}:0")
        finance.handle.assert_called_once_with(
            OWNER, "keluar 123456 bahan baku bukti transfer dari Kas Toko tgl 12-12-2026")
        [reply] = found.prepare(OWNER, reading(direction_text="keluar", recipient_name="CV KARTON UJI"))
        self.assertEqual(found.press(OWNER, f"fbt:{token_of(reply)}:b")[0].text,
                         "Dibatalkan. Tidak ada yang dicatat.")
        self.assertEqual(finance.handle.call_count, 1)

    def test_only_the_sender_may_press_and_a_failure_keeps_the_buttons(self):
        found, finance, _ = service()
        [reply] = found.prepare(OWNER, reading(direction_text="keluar", recipient_name="CV KARTON UJI"))
        token = token_of(reply)
        self.assertIn("sudah tidak berlaku", found.press(ADMIN, f"fbt:{token}:y")[0].text)
        finance.handle.side_effect = RuntimeError("db down")
        with self.assertRaises(RuntimeError):
            found.press(OWNER, f"fbt:{token}:y")
        finance.handle.side_effect = None
        found.press(OWNER, f"fbt:{token}:y")
        self.assertEqual(finance.handle.call_count, 2)

    def test_admin_sees_usaha_wallets_only(self):
        found, finance, _ = service()
        [reply] = found.prepare(ADMIN, reading(direction_text="keluar", recipient_name="CV KARTON UJI"))
        self.assertIn("dompet Kas Toko", reply.text)
        found.press(ADMIN, f"fbt:{token_of(reply)}:y")
        self.assertIn("dari Kas Toko", finance.handle.call_args.args[1])

    def test_access_and_unreadable_amount(self):
        found, finance, _ = service()
        self.assertEqual(found.authorized(KARYAWAN), ONLY_DECIDERS)
        self.assertIsNone(found.authorized(OWNER))
        self.assertIn("Akses", found.authorized(Actor(99, 99, "private", False)))
        self.assertIn("Akses", found.authorized(Actor(42, -5, "group", False)))
        self.assertEqual(service(ready=False)[0].authorized(OWNER), NOT_READY)
        [reply] = found.prepare(OWNER, reading(amount_text="saldo"))
        self.assertIn("Jumlah transfer tidak terbaca", reply.text)
        self.assertEqual(reply.buttons, ())
        self.assertEqual(found.handle(OWNER, "bukti transfer")[0].text, HOW)
        self.assertIsNone(found.handle(OWNER, "dompet"))

    def test_failed_status_unclear_and_no_date_are_shown(self):
        found, _, _ = service()
        [reply] = found.prepare(OWNER, reading(direction_text="keluar", recipient_name="CV KARTON UJI",
                                               status_text="Gagal", unclear=["jumlah"], date_text=""))
        self.assertIn("gagal / tertunda", reply.text)
        self.assertIn("Kurang jelas di foto: jumlah", reply.text)
        self.assertIn("tidak terbaca, dipakai hari ini (14-12-2026)", reply.text)
        self.assertIn("tgl 14-12-2026", found._previews[token_of(reply)].options[0].command)

    def test_without_sales_no_order_options(self):
        found, _, _ = service(sales=False, orders=[order(7)])
        [reply] = found.prepare(OWNER, reading(direction_text="masuk", sender_name="TOKO CONTOH SATU"))
        self.assertNotIn("Bayar P-", reply.text)
        self.assertIn("pengirim tidak cocok dengan pelanggan terdaftar", reply.text)


if __name__ == "__main__":
    unittest.main()


class NameMemoryTests(unittest.TestCase):
    """Memori pilihan for transfer names (Owner 2026-12-16). Every name here is made up."""

    def test_a_name_is_remembered_only_after_ya_and_only_the_name(self):
        found, finance, _, memory, state = service(memories=[], with_state=True)
        [reply] = found.prepare(OWNER, reading(direction_text="masuk", sender_name="PEMBELI UJI"))
        self.assertNotIn("✅ Ya", labels(reply))  # not registered: the bot asks
        penjualan = next(data for row in reply.buttons for label, data in row if label == "⬇️ Penjualan")
        replies = found.press(OWNER, penjualan)
        finance.handle.assert_called_once_with(OWNER, "masuk 123456 penjualan bukti transfer ke BCA tgl 12-12-2026")
        offer = replies[-1]
        self.assertEqual(offer.text, "Ingat nama ini? \"PEMBELI UJI\" adalah pelanggan. Lain kali bot bertanya "
                                     "dulu sebelum memakainya. Hanya nama yang disimpan.")
        self.assertEqual(state["memories"], [])  # nothing remembered before Ya
        done = memory.press(OWNER, offer.buttons[0][1])
        self.assertIn("✅ Diingat: \"PEMBELI UJI\" adalah pelanggan", done[0].text)
        [(_, read, read_key, chosen, kind, _, _)] = state["memories"]
        self.assertEqual((read, read_key, chosen, kind), ("PEMBELI UJI", "pembeli uji", "PEMBELI UJI", "pelanggan"))
        for text in (read, chosen):  # no amount, date, account or wallet in the memory
            self.assertNotIn("123", text)

    def test_tidak_remembers_nothing(self):
        found, _, _, memory, state = service(memories=[], with_state=True)
        [reply] = found.prepare(OWNER, reading(direction_text="keluar", recipient_name="PENJUAL BOKS UJI"))
        bahan = next(data for row in reply.buttons for label, data in row if label == "⬆️ Bahan baku")
        offer = found.press(OWNER, bahan)[-1]
        self.assertIn("\"PENJUAL BOKS UJI\" adalah supplier", offer.text)
        self.assertIn("tidak diingat", memory.press(OWNER, offer.buttons[1][1])[0].text)
        self.assertEqual(state["memories"], [])

    def test_saya_ingat_ya_uses_the_memory(self):
        found, finance, _, _, state = service(memories=[memory_row(3, "PEMBELI UJI", "PEMBELI UJI", "pelanggan")],
                                              with_state=True)
        [ask] = found.prepare(OWNER, reading(sender_name="PEMBELI UJI"))
        self.assertEqual(ask.text, "Saya ingat: \"PEMBELI UJI\" adalah pelanggan. Pakai ini?")
        self.assertEqual(labels(ask), ["✅ Ya", "✏️ Ubah"])
        self.assertTrue(is_callback(ask.buttons[0][0][1]))
        finance.handle.assert_not_called()
        [reply] = found.press(OWNER, ask.buttons[0][0][1])
        self.assertEqual(state["used"], [3])
        self.assertIn("🧠 Diingat: \"PEMBELI UJI\" adalah pelanggan", reply.text)
        self.assertIn("Usulan: PEMASUKAN · penjualan · dompet BCA", reply.text)
        self.assertIn("pengirim diingat sebagai pelanggan", reply.text)
        replies = found.press(OWNER, f"fbt:{token_of(reply)}:y")
        finance.handle.assert_called_once_with(OWNER, "masuk 123456 penjualan bukti transfer ke BCA tgl 12-12-2026")
        self.assertFalse(any(r.text.startswith("Ingat nama ini?") for r in replies))  # already remembered
        self.assertIn("sudah tidak berlaku", found.press(OWNER, ask.buttons[0][0][1])[0].text)

    def test_a_failure_after_ya_or_ubah_keeps_the_buttons(self):
        found, _, _, _, state = service(memories=[memory_row(3, "PEMBELI UJI", "PEMBELI UJI", "pelanggan")],
                                        with_state=True)
        [ask] = found.prepare(OWNER, reading(sender_name="PEMBELI UJI"))
        for button in (ask.buttons[0][0][1], ask.buttons[0][1][1]):
            with patch.object(found, "_propose", side_effect=RuntimeError("database")):
                with self.assertRaises(RuntimeError):
                    found.press(OWNER, button)
            self.assertNotIn("used", state)  # not counted when nothing was shown
        [reply] = found.press(OWNER, ask.buttons[0][0][1])  # the same Ya works after the failure
        self.assertIn("Usulan: PEMASUKAN · penjualan", reply.text)
        self.assertEqual(state["used"], [3])

    def test_saya_ingat_ubah_keeps_the_reading(self):
        found, _, _, _, state = service(memories=[memory_row(3, "PEMBELI UJI", "PEMBELI UJI", "pelanggan")],
                                        with_state=True)
        [ask] = found.prepare(OWNER, reading(sender_name="PEMBELI UJI"))
        kept, reply = found.press(OWNER, ask.buttons[0][1][1])
        self.assertIn("ingatan tidak dipakai", kept.text)
        self.assertIn("arah transfer (masuk atau keluar) tidak terbaca", reply.text)
        self.assertNotIn("🧠", reply.text)
        self.assertNotIn("used", state)

    def test_a_remembered_registered_customer_gets_the_order(self):
        rows = [memory_row(4, "TOKO CNTH", "Toko Contoh Satu", "pelanggan")]
        found, _, sales = service(orders=[order(7)], memories=rows)
        [ask] = found.prepare(OWNER, reading(direction_text="masuk", sender_name="TOKO CNTH"))
        self.assertEqual(ask.text, "Saya ingat: \"TOKO CNTH\" adalah pelanggan \"Toko Contoh Satu\". Pakai ini?")
        [reply] = found.press(OWNER, ask.buttons[0][0][1])
        self.assertIn("Usulan: PEMASUKAN · pembayaran pesanan P-0007", reply.text)
        self.assertIn("Pengirim: TOKO CNTH", reply.text)  # the reading is shown as read
        replies = found.press(OWNER, f"fbt:{token_of(reply)}:y")
        sales.handle.assert_called_once_with(OWNER, "bayar P-0007 123456 transfer 12-12-2026")
        self.assertFalse(any(r.text.startswith("Ingat nama ini?") for r in replies))

    def test_a_name_that_matches_a_registered_one_by_itself_is_not_offered(self):
        found, _, _, _, state = service(orders=[order(7)], memories=[], with_state=True)
        [reply] = found.prepare(OWNER, reading(direction_text="masuk", sender_name="CONTOH SATU"))
        # "CONTOH SATU" matches "Toko Contoh Satu" by itself: nothing to remember.
        replies = found.press(OWNER, f"fbt:{token_of(reply)}:y")
        self.assertFalse(any(r.text.startswith("Ingat nama ini?") for r in replies))
        self.assertEqual(state["memories"], [])

    def test_a_remembered_supplier_is_bahan_baku_and_the_caption_wins(self):
        rows = [memory_row(5, "PENJUAL BOKS UJI", "PENJUAL BOKS UJI", "supplier"),
                memory_row(6, "PEMBELI UJI", "PEMBELI UJI", "pelanggan")]
        found, finance, _ = service(memories=rows)
        [ask] = found.prepare(OWNER, reading(recipient_name="PENJUAL BOKS UJI"))
        self.assertEqual(ask.text, "Saya ingat: \"PENJUAL BOKS UJI\" adalah supplier. Pakai ini?")
        [reply] = found.press(OWNER, ask.buttons[0][0][1])
        self.assertIn("Usulan: PENGELUARAN · bahan baku", reply.text)
        # Caption pemasukan: only the sender is looked up, never the recipient as a supplier.
        [reply] = found.prepare(OWNER, reading(sender_name="ORANG UJI", recipient_name="PENJUAL BOKS UJI"),
                                "pemasukan")
        self.assertNotIn("Saya ingat", reply.text)
        # Both remembered and no caption: one question for both; Ya makes the direction unclear, so the bot asks.
        [ask] = found.prepare(OWNER, reading(sender_name="PEMBELI UJI", recipient_name="PENJUAL BOKS UJI"))
        self.assertIn("- \"PEMBELI UJI\" adalah pelanggan\n- \"PENJUAL BOKS UJI\" adalah supplier", ask.text)
        [reply] = found.press(OWNER, ask.buttons[0][0][1])
        self.assertNotIn("✅ Ya", labels(reply))
        finance.handle.assert_not_called()

    def test_admin_sees_the_question_but_is_never_offered_to_remember(self):
        rows = [memory_row(3, "PEMBELI UJI", "PEMBELI UJI", "pelanggan")]
        found, _, _ = service(memories=rows)
        [ask] = found.prepare(ADMIN, reading(sender_name="PEMBELI UJI"))
        self.assertIn("Saya ingat", ask.text)
        self.assertIn("sudah tidak berlaku", found.press(OWNER, ask.buttons[0][0][1])[0].text)  # sender only
        found, finance, _ = service(memories=[])
        [reply] = found.prepare(ADMIN, reading(direction_text="keluar", recipient_name="PENJUAL BOKS UJI"))
        bahan = next(data for row in reply.buttons for label, data in row if label == "⬆️ Bahan baku")
        replies = found.press(ADMIN, bahan)
        self.assertFalse(any(r.text.startswith("Ingat nama ini?") for r in replies))

    def test_no_offer_for_other_categories_own_names_or_unsafe_names(self):
        found, _, _ = service(memories=[], own=["Pemilik Uji"])
        [reply] = found.prepare(OWNER, reading(direction_text="keluar", recipient_name="TUKANG UJI"))
        listrik = next(data for row in reply.buttons for label, data in row if label == "⬆️ Listrik")
        self.assertFalse(any(r.text.startswith("Ingat nama ini?") for r in found.press(OWNER, listrik)))
        [reply] = found.prepare(OWNER, reading(direction_text="keluar", recipient_name="TOKO 12345 UJI"))
        bahan = next(data for row in reply.buttons for label, data in row if label == "⬆️ Bahan baku")
        self.assertFalse(any(r.text.startswith("Ingat nama ini?") for r in found.press(OWNER, bahan)))
        [reply] = found.prepare(OWNER, reading(sender_name="PEMILIK UJI", recipient_name="CV KARTON UJI"))
        # A registered supplier matched by itself: nothing to remember.
        self.assertFalse(any(r.text.startswith("Ingat nama ini?")
                             for r in found.press(OWNER, f"fbt:{token_of(reply)}:y")))

    def test_before_migration_0031_nothing_changes(self):
        found, _, _ = service()  # no choice_memories table
        [reply] = found.prepare(OWNER, reading(direction_text="masuk", sender_name="PEMBELI UJI"))
        self.assertNotIn("Saya ingat", reply.text)
        penjualan = next(data for row in reply.buttons for label, data in row if label == "⬇️ Penjualan")
        self.assertFalse(any(r.text.startswith("Ingat nama ini?") for r in found.press(OWNER, penjualan)))

    def test_ingatan_lists_a_transfer_name_plainly(self):
        found, _, _, memory, _ = service(memories=[(3, "PEMBELI UJI", "pembeli uji", "PEMBELI UJI", "pelanggan",
                                                    __import__("datetime").datetime(2026, 12, 16,
                                                    tzinfo=__import__("datetime").timezone.utc), 2)],
                                         with_state=True)
        [listing] = memory.handle(OWNER, "ingatan")
        self.assertIn("1. \"PEMBELI UJI\" adalah pelanggan · 16-12-2026 · dipakai 2x", listing.text)

"""Memori pilihan (rencana M2) with made-up words and a fake database."""
from contextlib import contextmanager
from datetime import datetime, timezone
import unittest

from core.app.choice_memory import (
    NOT_READY, OWNER_ONLY, STALE, ChoiceMemory, Found, apply, command_kind, differences, find, key, question,
    refusal,
)
from core.app.customer_registration import Actor
from core.app.goods_receipt import operator_reference

OWNER = Actor(42, 42, "private", False)
ADMIN = Actor(8, 8, "private", False)
KARYAWAN = Actor(7, 7, "private", False)
GROUP = Actor(42, -100, "group", False)
MADE = datetime(2026, 12, 16, 3, 0, tzinfo=timezone.utc)
GOODS_FORM = ("Supplier: Contoh Jya\nNo. Surat Jalan: SJ-01\nTanggal: 01-12-2026\nBarang:\n"
              "Lme Contoh; 20 kg; 31.000\nInner EF Batlle EF; 500 lembar")


def row(memory_id, read, chosen, kind, used=0):
    return (memory_id, read, key(read), chosen, kind, MADE, used)


class FakeTx:
    def __init__(self, state):
        self.s = state

    def owner(self):
        return (42, True)

    def active_member(self, user_id):
        return {8: ("admin", "Admin Uji"), 7: ("karyawan", "Karyawan Uji")}.get(user_id)

    def choice_memory_ready(self):
        return self.s["ready"]

    def choice_memories(self):
        return list(self.s["rows"])

    def choice_memories_by_key(self, read_key):
        return [r for r in self.s["rows"] if r[2] == read_key]

    def add_choice_memory(self, read, read_key, chosen, kind, actor_reference):
        old = next((r for r in self.s["rows"] if r[2] == read_key and r[4] == kind), None)
        self.s["rows"] = [r for r in self.s["rows"] if r is not old]
        self.s["rows"].append((len(self.s["rows"]) + 10, read, read_key, chosen, kind, MADE, 0))
        self.s["by"] = actor_reference
        return None if old is None else old[3]

    def forget_choice_memory(self, memory_id):
        self.s["rows"] = [r for r in self.s["rows"] if r[0] != memory_id]

    def use_choice_memories(self, memory_ids):
        self.s["used"] = list(memory_ids)


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def service(rows=(), ready=True):
    state = {"ready": ready, "rows": list(rows)}

    @contextmanager
    def transactions():
        yield FakeTx(state)

    clock = Clock()
    return ChoiceMemory(transactions, clock=clock), state, clock


def texts(replies):
    return [reply.text for reply in replies]


class RulesTests(unittest.TestCase):
    def test_amounts_accounts_addresses_and_phones_are_never_kept(self):
        for text in ("Rp 50.000", "1.000.000", "12345", "0812-3456-7890", "+62 812", "rek BCA", "no rek 77",
                     "Jl. Contoh", "Gg Mawar", "RT 02", "Kp. Contoh", "Kampung Uji", "dua puluh ribu",
                     "seratus rupiah", "2 juta", "a" * 61, "", "Contoh\x00"):
            self.assertIsNotNone(refusal(text), text)
        for text in ("Battle EF", "Inner EF Jumbo 31", "EF 700x565", "Contoh Jaya"):
            self.assertIsNone(refusal(text), text)

    def test_command_kinds(self):
        self.assertEqual(command_kind("Ingatan"), "list")
        self.assertEqual(command_kind("lupa Batlle EF"), "forget")
        self.assertEqual(command_kind("ingat Batlle EF = Battle EF"), "teach")
        self.assertEqual(command_kind("ingat"), "teach")
        self.assertEqual(command_kind("lupa"), "forget_pick")
        self.assertEqual(command_kind("Hapus  ingatan"), "forget_pick")
        self.assertEqual(command_kind("ubah ingatan"), "change_pick")
        for text in ("ingat stok", "stok", None, "ingatan\nlagi"):
            self.assertIsNone(command_kind(text), text)

    def test_found_words_follow_their_line_and_replace_only_values(self):
        memories = [row(1, "Batlle EF", "Battle EF", "ejaan"), row(2, "Contoh Jya", "Contoh Jaya", "supplier"),
                    row(3, "Lme", "Lem", "bahan"), row(4, "Tanggal", "Tgl", "ejaan"),
                    row(5, "SJ", "Surat", "pelanggan")]
        found = find(GOODS_FORM, memories)
        self.assertEqual([item.memory_id for item in found], [2, 3, 1])
        self.assertEqual(apply(GOODS_FORM, found),
                         "Supplier: Contoh Jaya\nNo. Surat Jalan: SJ-01\nTanggal: 01-12-2026\nBarang:\n"
                         "Lem Contoh; 20 kg; 31.000\nInner EF Battle EF; 500 lembar")
        self.assertEqual(find("Supplier: Lme\nBarang:\nContoh Jya; 1 kg", memories), [])  # kind and line differ
        # One word, two kinds: each line gets the meaning of its own kind.
        both = [row(6, "Uji", "Uji Supplier", "supplier"), row(7, "Uji", "Uji Bahan", "bahan")]
        form = "Supplier: Uji\nBarang:\nUji; 1 kg"
        found = find(form, both)
        self.assertEqual([item.memory_id for item in found], [6, 7])
        self.assertEqual(apply(form, found), "Supplier: Uji Supplier\nBarang:\nUji Bahan; 1 kg")
        self.assertEqual(find("Barang:\nLmeX; 1 kg\nBatlle EFF; 1 kg", memories), [])  # whole words only

    def test_the_question_names_each_memory(self):
        one = [Found(1, "Batlle EF", "Battle EF", "ejaan")]
        self.assertEqual(question(one), "Saya ingat: \"Batlle EF\" dibaca sebagai \"Battle EF\". Pakai ini?")
        two = one + [Found(2, "Lme", "Lem", "bahan")]
        self.assertIn("- \"Lme\" dibaca sebagai \"Lem\"\nPakai ini?", question(two))

    def test_differences_of_a_corrected_reading(self):
        typed = GOODS_FORM.replace("Contoh Jya", "Contoh Jaya").replace("Batlle", "Battle").replace("500", "600")
        self.assertEqual(differences(GOODS_FORM, typed),
                         [("Contoh Jya", "Contoh Jaya", "supplier"), ("Batlle", "Battle", "bahan")])
        nota = "Pesanan:\nPelanggan: Toko Uji\nBarang:\nInner EF Batlle; 40 kodi; 30.000"
        self.assertEqual(differences(nota, nota.replace("Batlle", "Battle").replace("Uji", "Uji Coba")),
                         [("Toko Uji", "Toko Uji Coba", "pelanggan"), ("Batlle", "Battle", "ejaan")])
        # Dates, sizes, amounts and unrelated words are never offered.
        self.assertEqual(differences(GOODS_FORM, GOODS_FORM.replace("01-12-2026", "02-12-2026")
                                     .replace("Lme", "Kertas")), [])
        self.assertEqual(differences(GOODS_FORM, "Supplier: Lain\nBarang:\nSesuatu; 1 kg"), [])


class ChoiceMemoryTests(unittest.TestCase):
    def test_owner_teaches_only_after_ya(self):
        memory, state, _ = service()
        (ask,) = memory.handle(OWNER, "ingat Batlle EF = Battle EF")
        self.assertEqual(ask.text, "\"Batlle EF\" dibaca sebagai \"Battle EF\" (ejaan). Ingat ini?")
        self.assertEqual(state["rows"], [])
        yes, no = ask.buttons
        self.assertEqual(texts(memory.press(OWNER, no[1])), ["Baik, \"Batlle EF\" tidak diingat."])
        self.assertEqual(texts(memory.press(OWNER, yes[1])), [STALE])  # one answer per question
        (ask,) = memory.handle(OWNER, "ingat supplier Contoh Jya = Contoh Jaya")
        self.assertEqual(texts(memory.press(ADMIN, ask.buttons[0][1])), [STALE])  # not the Owner's press
        (done,) = memory.press(OWNER, ask.buttons[0][1])
        self.assertIn("✅ Diingat: \"Contoh Jya\" dibaca sebagai \"Contoh Jaya\" (supplier)", done.text)
        self.assertEqual([r[1:5] for r in state["rows"]], [("Contoh Jya", "contoh jya", "Contoh Jaya", "supplier")])
        self.assertEqual(state["by"], operator_reference(42))

    def test_a_new_choice_replaces_the_old_one(self):
        memory, state, _ = service([row(1, "Batlle EF", "Battel EF", "ejaan")])
        (ask,) = memory.handle(OWNER, "ingat batlle  ef = Battle EF")
        self.assertIn("(sebelumnya \"Battel EF\")", memory.press(OWNER, ask.buttons[0][1])[0].text)
        self.assertEqual([r[3] for r in state["rows"]], ["Battle EF"])

    def test_refused_texts_and_roles(self):
        memory, state, _ = service()
        self.assertIn("nominal", memory.handle(OWNER, "ingat Contoh = Rp 1.500.000")[0].text)
        self.assertIn("alamat", memory.handle(OWNER, "ingat Contoh = Jl. Uji")[0].text)
        self.assertIn("sama", memory.handle(OWNER, "ingat Uji = uji")[0].text)
        self.assertIn("ingat <kata hasil baca>", memory.handle(OWNER, "ingat")[0].text)
        self.assertEqual(texts(memory.handle(ADMIN, "ingat A = B")), [OWNER_ONLY])
        self.assertEqual(texts(memory.handle(ADMIN, "lupa A")), [OWNER_ONLY])
        self.assertEqual(texts(memory.handle(KARYAWAN, "ingatan")), ["Daftar ingatan hanya untuk Owner dan Admin."])
        self.assertEqual(texts(memory.handle(GROUP, "ingatan")), ["Akses ditolak."])
        self.assertEqual(texts(memory.handle(Actor(99, 99, "private", False), "ingatan")), ["Akses ditolak."])
        memory, state, _ = service(ready=False)
        self.assertEqual(texts(memory.handle(OWNER, "ingatan")), [NOT_READY])

    def test_list_and_forget(self):
        memory, state, _ = service([row(1, "Batlle EF", "Battle EF", "ejaan", used=3),
                                    row(2, "Uji", "Uji Coba", "supplier"), row(3, "Uji", "Uji Satu", "pelanggan")])
        (listed,) = memory.handle(ADMIN, "ingatan")
        self.assertIn("1. \"Batlle EF\" → \"Battle EF\" · ejaan · 16-12-2026 · dipakai 3x", listed.text)
        self.assertIn("Hanya Owner yang bisa mengubah.", listed.text)
        self.assertIn("beberapa jenis: supplier, pelanggan", memory.handle(OWNER, "lupa uji")[0].text)
        self.assertIn("✅ Dilupakan: \"Uji\" → \"Uji Satu\" (pelanggan)",
                      memory.handle(OWNER, "lupa pelanggan Uji")[0].text)
        self.assertIn("✅ Dilupakan", memory.handle(OWNER, "lupa BATLLE ef")[0].text)
        self.assertIn("Tidak ada ingatan", memory.handle(OWNER, "lupa Batlle EF")[0].text)
        self.assertEqual([r[0] for r in state["rows"]], [2])
        memory, _, _ = service()
        self.assertIn("Belum ada ingatan", memory.handle(OWNER, "ingatan")[0].text)

    def test_recall_used_and_offer(self):
        memory, state, clock = service([row(1, "Batlle EF", "Battle EF", "ejaan")])
        found = memory.recall(KARYAWAN, GOODS_FORM)
        self.assertEqual([item.memory_id for item in found], [1])
        memory.used(KARYAWAN, found)
        self.assertEqual(state["used"], [1])
        self.assertEqual(memory.recall(Actor(99, 99, "private", False), GOODS_FORM), [])
        typed = GOODS_FORM.replace("Lme", "Lem").replace("Batlle", "Battle")
        self.assertEqual(memory.offer(ADMIN, GOODS_FORM, typed), [])  # only the Owner is asked
        offers = memory.offer(OWNER, GOODS_FORM, typed)
        self.assertEqual(texts(offers), ["Anda memperbaiki hasil baca: \"Lme\" dibaca sebagai \"Lem\" (bahan). "
                                         "Ingat ini?",
                                         "Anda memperbaiki hasil baca: \"Batlle\" dibaca sebagai \"Battle\" (bahan). "
                                         "Ingat ini?"])
        clock.now += 25 * 3600  # an old question no longer saves
        self.assertEqual(texts(memory.press(OWNER, offers[0].buttons[0][1])), [STALE])
        self.assertEqual(len(state["rows"]), 1)



class MenuButtonsTests(unittest.TestCase):
    """🧠 Ingatan → ✏️ Ubah / 🗑️ Hapus (rencana M1b-3)."""

    def setUp(self):
        self.memory, self.state, _ = service([row(3, "Batlle EF", "Battle EF", "ejaan"),
                                              row(4, "Contoh Jya", "Contoh Jaya", "supplier")])

    def test_hapus_picks_asks_then_forgets(self):
        (pick,) = self.memory.handle(OWNER, "hapus ingatan")
        self.assertEqual([r[0][1] for r in pick.buttons], ["mi:f:3", "mi:f:4"])
        (ask,) = self.memory.press(OWNER, "mi:f:3")
        self.assertEqual(ask.buttons, (("🗑️ Ya, hapus", "mi:c:3"), ("❌ Batal", "mi:x:3")))
        self.assertEqual(texts(self.memory.press(OWNER, "mi:x:3")), ["Tidak ada yang dihapus."])
        self.assertEqual(len(self.state["rows"]), 2)
        self.assertIn("Dilupakan", self.memory.press(OWNER, "mi:c:3")[0].text)
        self.assertEqual([r[0] for r in self.state["rows"]], [4])
        self.assertEqual(texts(self.memory.press(OWNER, "mi:c:3")), [STALE])

    def test_ubah_sends_the_command_to_copy(self):
        (pick,) = self.memory.handle(OWNER, "ubah ingatan")
        self.assertEqual(pick.buttons[1][0][1], "mi:u:4")
        replies = self.memory.press(OWNER, "mi:u:4")
        self.assertEqual(replies[1].text, "ingat supplier Contoh Jya = Contoh Jaya")
        self.assertEqual(command_kind(replies[1].text), "teach")

    def test_only_the_owner_in_private(self):
        self.assertEqual(texts(self.memory.handle(ADMIN, "lupa")), [OWNER_ONLY])
        self.assertEqual(texts(self.memory.press(ADMIN, "mi:c:3")), [OWNER_ONLY])
        self.assertEqual(texts(self.memory.press(GROUP, "mi:c:3")), ["Akses ditolak."])
        self.assertEqual(len(self.state["rows"]), 2)
        empty, _, _ = service()
        self.assertIn("Belum ada ingatan", empty.handle(OWNER, "lupa")[0].text)

if __name__ == "__main__":
    unittest.main()

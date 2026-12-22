"""Specialist Router (rencana R1b): one test group per Owner decision 2026-12-17. Made-up data only."""
from contextlib import contextmanager, redirect_stdout
from datetime import date
import io
import unittest

from core.app import advisor
from core.app.admin_brain import ModelChain
from core.app.choice_memory import Found, apply_to_sentence, find_in_sentence
from core.app.customer_registration import Actor
from core.app.finance import private_sentence
from core.app.specialist_router import (
    ACTIONS, ADMIN, ADMIN_CHANGE, ADVICE_INSTRUCTIONS, ADVICE_LEAD, BUSY, CANCELLED, CHOOSE, COMBINED, FAILED, FOTO,
    GENERAL, HIDDEN, HIDDEN_NOTE, HOWTO_LEAD, KEUANGAN, MUTASI, NO_ANSWER, ONLY_OWNER, ONLY_USERS, SCHEMA, STALE,
    TEKS, UNKNOWN, SpecialistRouter, action_label, agent_for, check, combined_messages, hide, howto_instructions,
    hide_private, input_kind, instructions, is_howto, parse, PRIVATE_NOTE,
)

OWNER = Actor(42, 42, "private", False)
ADMIN_ACTOR = Actor(8, 8, "private", False)
KARYAWAN = Actor(7, 7, "private", False)
TODAY = date(2026, 12, 17)


class FakeTx:
    owner_id = 42

    def __init__(self):
        self.members = {7: ("karyawan", "Contoh A"), 8: ("admin", "Contoh B")}

    def owner(self):
        return (self.owner_id, True)

    def active_member(self, user_id):
        return self.members.get(user_id)


class FakeModel:
    name = "fake"

    def __init__(self, answer):
        self.result, self.asked = answer, []

    def answer(self, instructions, sentence, schema):
        self.asked.append(sentence)
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


class SequenceModel(FakeModel):
    """Answers in turn: the routing answer, then the advice."""

    def __init__(self, *answers):
        super().__init__(None)
        self.answers, self.instructions = list(answers), []

    def answer(self, instructions, sentence, schema):
        self.asked.append(sentence)
        self.instructions.append(instructions)
        result = self.answers.pop(0)
        if isinstance(result, Exception):
            raise result
        return result


class FakeMemory:
    def __init__(self, found, order=None):
        self.found, self.order = found, order

    def recall_sentence(self, actor, text):
        if self.order is not None:
            self.order.append("ingatan")
        return list(self.found)


def answer(bagian="perintah", perintah=(), pilihan=()):
    return {"bagian": bagian, "perintah": list(perintah), "pilihan": list(pilihan)}


def buttons(reply):
    return [button for row in reply.buttons for button in row]


class RouterTestCase(unittest.TestCase):
    def setUp(self):
        self.now = [1000.0]
        self.tx = FakeTx()

        @contextmanager
        def transactions():
            yield self.tx

        self.transactions = transactions

    def router(self, result, memory=None, model=None):
        model = model or FakeModel(result)
        return SpecialistRouter(self.transactions, model, memory=memory, today=lambda: TODAY,
                                clock=lambda: self.now[0]), model

    def think(self, router, text, actor=OWNER):
        out = io.StringIO()
        with redirect_stdout(out):
            outcome = router.think(actor, text)
        return outcome, out.getvalue()


class DecisionTests(RouterTestCase):
    def test_commands_are_checked_against_both_agents(self):
        self.assertEqual(check("piutang"), (ADMIN, "read"))
        self.assertEqual(check("batal pesanan P-1"), (ADMIN, "write"))
        self.assertEqual(check("dompet"), (KEUANGAN, "read"))
        self.assertEqual(check("laporan keuangan 2026"), (KEUANGAN, "read"))
        self.assertEqual(check("batal uang K-1"), (KEUANGAN, "write"))
        for command in ("buat dompet Contoh usaha", "hapus semua data", "piutang\ndompet", "", None, "x" * 300):
            self.assertIsNone(check(command), command)
        self.assertEqual(agent_for("dompet"), KEUANGAN)
        self.assertEqual(agent_for("stok"), ADMIN)

    def test_input_kinds(self):
        self.assertEqual(input_kind(text="stok"), TEKS)
        self.assertEqual(input_kind(picture=True), FOTO)
        self.assertEqual(input_kind(picture=True, transfer_caption=True), MUTASI)
        self.assertEqual(input_kind(pdf=True), MUTASI)

    def test_the_answer_is_parsed_and_checked(self):
        self.assertEqual(parse(answer(perintah=["`stok`", "dompet", "piutang"])),
                         ("perintah", ["stok", "dompet"], [], "`stok`"))
        self.assertEqual(parse('{"bagian": "umum", "perintah": [], "pilihan": []}')[0], "umum")
        for bad in ("bukan json", None, {}, {"bagian": "lain", "perintah": []}, {"perintah": ["stok"]}):
            self.assertIsNone(parse(bad)[0])
        self.assertEqual(parse(answer(perintah=["rm -rf /", 5]))[1], [])

    def test_instructions_hold_both_catalogs_and_no_data(self):
        text = instructions(TODAY)
        self.assertIn("Hari ini 17-12-2026", text)
        self.assertIn("batal pesanan P-12", text)
        self.assertIn("laporan keuangan 2026", text)
        self.assertEqual(set(SCHEMA["required"]), {"bagian", "perintah", "pilihan"})


class OwnerDecision1CombinedAnswer(RouterTestCase):
    def test_two_parts_give_one_combined_run(self):
        router, _ = self.router(answer(perintah=["stok", "dompet"]))
        outcome, _ = self.think(router, "stok bahan dan saldo dompet sekarang")
        self.assertTrue(outcome.combine)
        self.assertEqual(outcome.runs, ("stok", "dompet"))
        self.assertEqual(outcome.agents, (ADMIN, KEUANGAN))
        self.assertEqual(len(outcome.replies), 1)

    def test_the_combined_text_is_one_message_per_part(self):
        messages = combined_messages([(ADMIN, "stok", ["stok contoh"]), (KEUANGAN, "dompet", [])])
        self.assertEqual(len(messages), 1)
        self.assertTrue(messages[0].startswith(COMBINED))
        self.assertIn("📦 Admin usaha (stok):\nstok contoh", messages[0])
        self.assertIn("💰 Keuangan (dompet):\n" + NO_ANSWER, messages[0])

    def test_a_long_combined_answer_is_split_never_cut(self):
        stok, dompet = "s" * 3900, "d" * 9000
        messages = combined_messages([(ADMIN, "stok", [stok]), (KEUANGAN, "dompet", [dompet])])
        self.assertTrue(all(len(message) <= 4000 for message in messages))
        joined = "".join(messages)
        self.assertIn(stok, joined)
        self.assertIn(dompet, joined)
        self.assertTrue(messages[0].startswith(COMBINED))


class OwnerDecision2OnlyOwnerChanges(RouterTestCase):
    def test_a_change_waits_for_jalankan_and_then_runs(self):
        router, _ = self.router(answer(perintah=["batal pesanan P-1"]))
        outcome, _ = self.think(router, "pesanan P-1 dibatalkan saja")
        self.assertEqual(outcome.runs, ())
        reply = outcome.replies[0]
        self.assertIn("Maksud Anda:\nbatal pesanan P-1", reply.text)
        run, cancel = buttons(reply)
        with redirect_stdout(io.StringIO()):
            self.assertEqual(router.press(OWNER, run[1]).runs, ("batal pesanan P-1",))
        self.assertEqual(router.press(OWNER, run[1]).replies[0].text, STALE)  # used once

    def test_owner_and_admin_use_the_router_only_the_owner_changes(self):
        router, _ = self.router(answer())
        self.assertTrue(router.serves(OWNER))
        self.assertTrue(router.serves(ADMIN_ACTOR))
        self.assertFalse(router.serves(KARYAWAN))
        self.assertFalse(router.serves(Actor(42, -5, "group", False)))
        self.assertTrue(router.owner(OWNER))
        self.assertFalse(router.owner(ADMIN_ACTOR))

    def test_an_admin_reads_but_gets_no_jalankan(self):
        router, _ = self.router(answer(perintah=["piutang"]))
        self.assertEqual(self.think(router, "siapa yang belum bayar", ADMIN_ACTOR)[0].runs, ("piutang",))
        router, _ = self.router(answer(perintah=["batal pesanan P-1"]))
        outcome, log = self.think(router, "batalkan P-1", ADMIN_ACTOR)
        self.assertEqual(outcome.runs, ())
        self.assertEqual(outcome.replies[0].text, ADMIN_CHANGE.format(command="batal pesanan P-1"))
        self.assertEqual(outcome.replies[0].buttons, ())
        self.assertEqual(outcome.replies[0].chat_id, ADMIN_ACTOR.chat_id)

    def test_an_admin_choosing_a_change_is_refused(self):
        router, _ = self.router(answer(perintah=["batal uang K-1", "dompet"]))
        outcome, _ = self.think(router, "uang K-1", ADMIN_ACTOR)
        change, look, _ = buttons(outcome.replies[0])
        pressed = router.press(ADMIN_ACTOR, change[1])
        self.assertEqual((pressed.replies[0].text, pressed.runs), (ONLY_OWNER, ()))
        outcome, _ = self.think(router, "uang K-1", ADMIN_ACTOR)
        with redirect_stdout(io.StringIO()):
            self.assertEqual(router.press(ADMIN_ACTOR, buttons(outcome.replies[0])[1][1]).runs, ("dompet",))

    def test_someone_else_cannot_press_the_owners_button(self):
        router, _ = self.router(answer(perintah=["batal uang K-2"]))
        outcome, _ = self.think(router, "catat keluar contoh")
        run = buttons(outcome.replies[0])[0][1]
        self.assertEqual(router.press(ADMIN_ACTOR, run).replies[0].text, STALE)
        self.assertEqual(router.press(ADMIN_ACTOR, run).runs, ())

    def test_the_owner_is_checked_again_at_the_press(self):
        router, _ = self.router(answer(perintah=["batal uang K-1"]))
        outcome, _ = self.think(router, "batalkan catatan uang satu")
        run = buttons(outcome.replies[0])[0][1]
        self.tx.owner_id = 99  # no longer the Owner: now an Admin
        self.tx.members[42] = ("admin", "Contoh C")
        pressed = router.press(OWNER, run)
        self.assertEqual(pressed.replies[0].text, ONLY_OWNER)
        self.assertEqual(pressed.runs, ())
        outcome, _ = self.think(router, "lihat dompet")
        del self.tx.members[42]  # no longer anyone
        self.assertEqual(router.press(OWNER, "sr:0:" + "0" * 16).replies[0].text, STALE)

    def test_batal_changes_nothing_and_old_buttons_expire(self):
        router, _ = self.router(answer(perintah=["batal pesanan P-1"]))
        outcome, _ = self.think(router, "batalkan P-1")
        _, cancel = buttons(outcome.replies[0])
        self.assertEqual(router.press(OWNER, cancel[1]).replies[0].text, CANCELLED)
        outcome, _ = self.think(router, "batalkan P-1")
        run = buttons(outcome.replies[0])[0][1]
        self.now[0] += 601
        self.assertEqual(router.press(OWNER, run).replies[0].text, STALE)
        self.assertIsNone(router.press(OWNER, "ob:jalan:0123456789abcdef"))


class OwnerDecision3AtMostFourButtons(RouterTestCase):
    def test_an_unclear_sentence_asks_with_at_most_four_buttons(self):
        router, _ = self.router(answer("tidak_jelas", pilihan=["laporan penjualan", "laporan pembelian", "dompet",
                                                                "pemakaian", "stok"]))
        outcome, log = self.think(router, "laporan bulan ini")
        reply = outcome.replies[0]
        self.assertIn(CHOOSE, reply.text)
        self.assertLessEqual(len(buttons(reply)), 4)
        self.assertEqual(buttons(reply)[-1][0], "❌ Batal")
        self.assertEqual(outcome.runs, ())
        self.assertIn("agent=tidak_yakin", log)
        with redirect_stdout(io.StringIO()):
            self.assertEqual(router.press(OWNER, buttons(reply)[2][1]).runs, ("dompet",))

    def test_a_change_mixed_with_another_command_is_asked_and_still_needs_jalankan(self):
        router, _ = self.router(answer(perintah=["batal pesanan P-1", "piutang"]))
        outcome, _ = self.think(router, "batalkan P-1 lalu lihat piutang")
        self.assertEqual(outcome.runs, ())
        choice = buttons(outcome.replies[0])
        self.assertEqual([label for label, _ in choice], ["❌ Batalkan pesanan", "💸 Lihat piutang", "❌ Batal"])
        with redirect_stdout(io.StringIO()):
            pressed = router.press(OWNER, choice[0][1])
        self.assertEqual(pressed.runs, ())
        self.assertIn("Maksud Anda", pressed.replies[0].text)

    def test_unknown_answers_do_not_guess(self):
        router, _ = self.router(answer(perintah=["hapus semua"]))
        outcome, _ = self.think(router, "hapus semuanya")
        self.assertEqual(outcome.replies[0].text, UNKNOWN)
        self.assertEqual(outcome.runs, ())


class OwnerDecision4ClaudeFirstLocalFallback(RouterTestCase):
    def chain(self, claude_result):
        claude, local = FakeModel(claude_result), FakeModel(answer(perintah=["stok"]))
        return ModelChain(claude, local, keep_local=private_sentence), claude, local

    def test_claude_answers_first(self):
        chain, claude, local = self.chain(answer(perintah=["piutang"]))
        router, _ = self.router(None, model=chain)
        outcome, _ = self.think(router, "pesanan yang masih berjalan apa saja")
        self.assertEqual(outcome.runs, ("piutang",))
        self.assertEqual(len(claude.asked), 1)
        self.assertEqual(local.asked, [])

    def test_the_local_ai_answers_when_claude_fails(self):
        chain, claude, local = self.chain(RuntimeError("down"))
        router, _ = self.router(None, model=chain)
        outcome, _ = self.think(router, "stok bahan sekarang")
        self.assertEqual(outcome.runs, ("stok",))
        self.assertEqual(len(local.asked), 1)

    def test_money_talk_never_reaches_claude(self):
        chain, claude, local = self.chain(answer(perintah=["piutang"]))
        router, _ = self.router(None, model=chain)
        self.think(router, "bukti transfer masuk dari rekening contoh")
        self.think(router, "saldo dompet berapa")
        self.assertEqual(claude.asked, [])
        self.assertEqual(len(local.asked), 2)

    def test_money_talk_stays_local_even_when_a_memory_changes_the_word(self):
        chain, claude, local = self.chain(answer(perintah=["piutang"]))
        memory = FakeMemory([Found(1, "saldo", "jumlah tersimpan", "ejaan")])
        router, _ = self.router(None, model=chain, memory=memory)
        self.assertFalse(private_sentence("jumlah tersimpan contoh"))  # the changed sentence alone looks safe
        self.think(router, "saldo contoh")
        self.assertEqual(claude.asked, [])
        self.assertEqual(local.asked, ["jumlah tersimpan contoh"])

    def test_a_number_without_a_money_word_never_reaches_claude(self):
        # Owner 2026-12-17: amounts are shown in "Maksud Anda" only because they are read on this server.
        chain, claude, local = self.chain(answer(perintah=["piutang"]))
        router, _ = self.router(None, model=chain)
        for sentence in ("pesanan P-1 dp 9.999", "P-1 tambah 99999", "P-1 sudah 9999", "P-1 dp 500",
                         "P-1 diskon 50", "P-2 panjar: 75", "P-1 totalnya 500", "diskonnya 50"):
            self.assertFalse(private_sentence(sentence), sentence)  # no money word: the old check missed it
            self.think(router, sentence)
        self.assertEqual(claude.asked, [])
        self.assertEqual(len(local.asked), 8)

    def test_a_date_alone_still_goes_to_claude(self):
        chain, claude, local = self.chain(answer(perintah=["piutang"]))
        router, _ = self.router(None, model=chain)
        self.think(router, "tanggal pesanan P-1 harusnya 03-12-2026")
        self.assertEqual(len(claude.asked), 1)
        self.assertEqual(local.asked, [])

    def test_a_number_from_a_memory_stays_local(self):
        chain, claude, local = self.chain(answer(perintah=["piutang"]))
        memory = FakeMemory([Found(1, "biasa", "99999", "ejaan")])
        router, _ = self.router(None, model=chain, memory=memory)
        self.think(router, "pesanan biasa")
        self.assertEqual(claude.asked, [])
        self.assertEqual(len(local.asked), 1)

    def test_a_model_failure_and_a_busy_router_say_so(self):
        router, _ = self.router(RuntimeError("down"))
        outcome, log = self.think(router, "stok")
        self.assertEqual(outcome.replies[0].text, FAILED)
        self.assertNotIn("down", log)
        router, _ = self.router(answer(perintah=["stok"]))
        router._thinking.acquire()
        self.assertEqual(self.think(router, "stok")[0].replies[0].text, BUSY)


class OwnerDecision5BusinessOnly(RouterTestCase):
    def test_a_general_question_is_for_the_owner_only(self):
        # Advisor O12 (2026-12-22): the Owner's general question is discussed; an Admin gets one sentence.
        model = SequenceModel(answer("umum"), {"saran": "Mulai dari satu tugas penting setiap pagi."})
        router, _ = self.router(None, model=model)
        outcome, log = self.think(router, "bagaimana supaya saya lebih fokus")
        self.assertEqual([reply.text for reply in outcome.replies],
                         [advisor.LEAD + "Mulai dari satu tugas penting setiap pagi."])
        self.assertTrue(model.instructions[1].endswith(advisor.GENERAL))
        self.assertEqual(outcome.runs, ())
        self.assertIn("agent=advisor", log)
        router, _ = self.router(answer("umum"))
        outcome, log = self.think(router, "cuaca hari ini bagaimana", ADMIN_ACTOR)
        self.assertEqual([reply.text for reply in outcome.replies], [advisor.ONLY_OWNER])
        self.assertEqual(outcome.runs, ())
        self.assertIn("agent=umum", log)

    def test_business_advice_is_answered(self):
        model = SequenceModel(answer("saran"), {"saran": "Contoh saran singkat."})
        router, _ = self.router(None, model=model)
        outcome, log = self.think(router, "bagaimana produk contoh dipromosikan?")
        self.assertEqual([reply.text for reply in outcome.replies], [ADVICE_LEAD + "Contoh saran singkat."])
        self.assertEqual(outcome.runs, ())
        self.assertTrue(model.instructions[1].endswith(ADVICE_INSTRUCTIONS))
        self.assertEqual(model.asked, ["bagaimana produk contoh dipromosikan?"] * 2)
        self.assertIn("agent=penasihat", log)

    def test_a_decision_is_weighed_in_order(self):
        model = SequenceModel(answer("saran"), {"saran": "Pilihan: mesin atau karyawan."})
        router, _ = self.router(None, model=model)
        self.think(router, "sebaiknya saya beli mesin baru atau tambah karyawan?")
        self.assertIn("Pemilik sedang menimbang keputusan", model.instructions[1])
        self.assertIn("Langkah pertama", model.instructions[1])

    def test_saved_knowledge_is_read_by_the_local_ai_only_and_named(self):
        self.tx.knowledge_ready = lambda: True
        self.tx.search_knowledge = lambda words, limit: [
            {"number": 3, "title": "Fungsi manajemen", "position": 1,
             "body": "Fungsi manajemen: perencanaan, pengorganisasian, pengarahan, pengawasan."}]
        claude = SequenceModel(answer("umum"))
        local = SequenceModel({"saran": "Mulai dari perencanaan mingguan (P-3)."})
        router, _ = self.router(None, model=ModelChain(claude, local, keep_local=private_sentence))
        outcome, log = self.think(router, "bagaimana mengatur waktu kerja dengan fungsi manajemen?")
        self.assertEqual(len(claude.asked), 1)  # the routing only; the knowledge never goes to Claude
        self.assertIn("(P-3 \"Fungsi manajemen\")", local.instructions[0])
        self.assertEqual(outcome.replies[0].text,
                         advisor.LEAD + "Mulai dari perencanaan mingguan (P-3)."
                         + "\n\n📚 Dari Pengetahuan (dibaca AI di server ini): P-3 \"Fungsi manajemen\"")
        self.assertIn("agent=advisor", log)

    def test_advice_is_kept_short_and_a_bad_answer_says_so(self):
        router, _ = self.router(None, model=SequenceModel(answer("saran"), {"saran": "x" * 5000}))
        self.assertLessEqual(len(self.think(router, "saran promosi")[0].replies[0].text), 1600)
        for bad in ({"saran": ""}, {}, "bukan json", RuntimeError("down")):
            router, _ = self.router(None, model=SequenceModel(answer("saran"), bad))
            self.assertEqual(self.think(router, "saran promosi")[0].replies[0].text, FAILED)

    def test_advice_about_money_stays_local(self):
        claude = SequenceModel()
        local = SequenceModel(answer("saran"), {"saran": "Contoh saran."})
        router, _ = self.router(None, model=ModelChain(claude, local, keep_local=private_sentence))
        outcome, _ = self.think(router, "sebaiknya modal usaha dipakai untuk apa?")
        self.assertEqual(claude.asked, [])
        self.assertEqual(len(local.asked), 2)
        self.assertEqual(outcome.replies[0].text, ADVICE_LEAD + "Contoh saran.")


class OwnerDecision7RepliesToTheSender(RouterTestCase):
    def test_every_reply_goes_to_the_senders_own_chat(self):
        for actor in (OWNER, ADMIN_ACTOR):
            for result in (answer(perintah=["stok", "dompet"]), answer(perintah=["batal pesanan P-1"]),
                           answer("tidak_jelas", pilihan=["stok", "dompet"]), answer("umum")):
                router, _ = self.router(result)
                outcome, _ = self.think(router, "contoh kalimat", actor)
                self.assertEqual({reply.chat_id for reply in outcome.replies}, {actor.chat_id})


class OwnerDecision8DecisionLog(RouterTestCase):
    def test_the_log_has_kind_and_agent_only(self):
        router, _ = self.router(answer(perintah=["stok", "dompet"]))
        sentence = "stok dan saldo rekening contoh di Jl Contoh"
        _, log = self.think(router, sentence)
        self.assertIn("Specialist router: input=teks agent=admin_usaha+keuangan", log)
        for secret in ("Jl Contoh", "rekening", "saldo", sentence):
            self.assertNotIn(secret, log)


class OwnerDecision9MemoryFirst(RouterTestCase):
    def test_memories_are_read_before_the_model_and_named(self):
        order = []
        memory = FakeMemory([Found(1, "Batlle EF", "Battle EF", "bahan")], order)

        class OrderedModel(FakeModel):
            def answer(self, instructions, sentence, schema):
                order.append("model")
                return super().answer(instructions, sentence, schema)

        model = OrderedModel(answer(perintah=["harga Battle EF"]))
        router, _ = self.router(None, memory=memory, model=model)
        outcome, _ = self.think(router, "harga batlle ef berapa")
        self.assertEqual(order, ["ingatan", "model"])
        self.assertEqual(model.asked, ["harga Battle EF berapa"])
        self.assertIn('Saya ingat: "Batlle EF" = "Battle EF"', outcome.replies[0].text)

    def test_a_memory_failure_does_not_stop_the_router(self):
        class Broken:
            def recall_sentence(self, actor, text):
                raise RuntimeError("db")

        router, model = self.router(answer(perintah=["stok"]), memory=Broken())
        self.assertEqual(self.think(router, "stok")[0].runs, ("stok",))

    def test_words_in_a_sentence(self):
        rows = [(1, "Batlle EF", "batlle ef", "Battle EF", "bahan", None, 0),
                (2, "Contoh", "contoh", "Contoh", "ejaan", None, 0)]
        found = find_in_sentence("harga batlle  ef dan contoh", rows)
        self.assertEqual([item.memory_id for item in found], [1])
        self.assertEqual(apply_to_sentence("harga batlle ef", found), "harga Battle EF")
        self.assertEqual(find_in_sentence("", rows), [])
        self.assertEqual(find_in_sentence("x", []), [])


class FormAndChoiceRevisionTests(RouterTestCase):
    """Owner 2026-12-17, "TAMBAHAN OTAK (revisi form dan pilihan)": one test group per point."""

    def test_point1_how_to_is_answered_at_once_with_steps(self):
        self.assertTrue(is_howto("bagaimana cara catat pelanggan baru?"))
        self.assertTrue(is_howto("Gimana caranya tambah produk"))
        self.assertTrue(is_howto("cara ubah tanggal pesanan"))
        self.assertFalse(is_howto("stok bahan sekarang"))
        model = SequenceModel({"langkah": "1. Ketik catat pelanggan.\n2. Isi form dari bot, lalu kirim."})
        router, _ = self.router(None, model=model)
        outcome, log = self.think(router, "bagaimana cara catat pelanggan baru?")
        self.assertEqual(model.instructions, [howto_instructions()])  # no routing call, no question back
        reply = outcome.replies[0]
        self.assertTrue(reply.text.startswith(HOWTO_LEAD + "1. Ketik catat pelanggan."))
        self.assertEqual(reply.buttons, ())
        self.assertNotIn(CHOOSE, reply.text)
        self.assertIn("agent=cara", log)

    def test_point1_how_to_said_otherwise_and_money_how_to_stays_local(self):
        model = SequenceModel(answer("cara"), {"langkah": "1. Ketik produk."})
        router, _ = self.router(None, model=model)
        self.assertEqual(self.think(router, "nambah produk gimana sih")[0].replies[0].text,
                         HOWTO_LEAD + "1. Ketik produk.")
        claude, local = SequenceModel(), SequenceModel({"langkah": "1. Ketik keuangan."})
        router, _ = self.router(None, model=ModelChain(claude, local, keep_local=private_sentence))
        self.think(router, "bagaimana cara catat uang keluar")
        self.assertEqual(claude.asked, [])
        self.assertEqual(len(local.asked), 1)
        for bad in ({}, {"langkah": " "}, RuntimeError("down")):
            router, _ = self.router(None, model=SequenceModel(bad))
            self.assertEqual(self.think(router, "cara catat po")[0].replies[0].text, FAILED)

    def test_point1_the_steps_point_to_commands_and_write_no_form(self):
        text = howto_instructions()
        self.assertIn("Jangan balik bertanya", text)
        self.assertIn("JANGAN menulis isi form", text)
        self.assertIn("- catat pelanggan :", text)

    def test_point2_and_3_choices_are_actions_never_data_at_most_four(self):
        router, _ = self.router(answer("tidak_jelas", pilihan=[
            "pesanan Contoh Satu", "harga SH Contoh", "catat pelanggan", "pelanggan", "ubah pelanggan", "stok"]))
        outcome, _ = self.think(router, "pelanggan baru")
        labels = [label for label, _ in buttons(outcome.replies[0])]
        self.assertEqual(labels, ["➕ Catat pelanggan baru", "👥 Lihat pelanggan", "✏️ Ubah pelanggan", "❌ Batal"])
        self.assertLessEqual(len(labels), 4)
        self.assertFalse(any("Contoh" in label for label in labels))
        router, _ = self.router(answer("tidak_jelas", pilihan=["dompet Kas Contoh", "pesanan Contoh"]))
        self.assertEqual(self.think(router, "contoh")[0].replies[0].text, UNKNOWN)  # data only: no choice

    def test_point2_labels_name_the_action_of_a_command(self):
        self.assertEqual(action_label("batal pesanan P-1"), "❌ Batalkan pesanan")
        self.assertEqual(action_label("pesanan Contoh"), "🧾 Lihat pesanan")
        self.assertEqual(action_label("batal uang K-1"), "❌ Batalkan catatan uang")
        self.assertEqual(action_label("dompet"), ACTIONS["dompet"])
        self.assertNotIn("Contoh", action_label("harga SH Contoh"))

    def test_point4_an_action_goes_to_its_module(self):
        self.assertEqual(check("catat pelanggan"), (ADMIN, "read"))
        self.assertEqual(check("ubah pelanggan"), (ADMIN, "read"))
        self.assertEqual(check("keuangan"), (KEUANGAN, "read"))
        router, _ = self.router(answer(perintah=["catat pelanggan"]))
        self.assertEqual(self.think(router, "mau tambah pelanggan")[0].runs, ("catat pelanggan",))
        router, _ = self.router(answer("tidak_jelas", pilihan=["catat pelanggan", "pelanggan"]))
        for actor in (OWNER, ADMIN_ACTOR):
            outcome, _ = self.think(router, "pelanggan baru", actor)
            with redirect_stdout(io.StringIO()):
                pressed = router.press(actor, buttons(outcome.replies[0])[0][1])
            self.assertEqual(pressed.runs, ("catat pelanggan",))  # the module shows its own form

    def test_point5_no_amount_account_address_or_phone(self):
        text = hide("bayar Rp 9.999 atau 99rb ke rek 123456789, telp 0899 0000 0000, Jl Contoh 1, "
                    "P-12 03-12-2026")
        for secret in ("9.999", "99rb", "123456789", "0899", "Jl Contoh"):
            self.assertNotIn(secret, text)
        self.assertIn("P-12 03-12-2026", text)
        self.assertIn(HIDDEN, text)
        router, _ = self.router(answer(perintah=["bayar P-1 9.999 transfer"]))
        reply = self.think(router, "P-1 sudah bayar transfer", ADMIN_ACTOR)[0].replies[0]
        self.assertNotIn("9.999", reply.text)  # an Admin's "Maksud Anda" still hides the amount
        self.assertIn(HIDDEN_NOTE, reply.text)
        advice_model = SequenceModel(answer("saran"), {"saran": "Simpan 99rb, hubungi 0899 0000 0000"})
        router, _ = self.router(None, model=advice_model)
        advice = self.think(router, "saran promosi")[0].replies[0].text
        self.assertNotIn("99rb", advice)
        self.assertNotIn("0899", advice)


class SingleChoiceTests(RouterTestCase):
    """Owner 2026-12-17: "Ubah" alone gave "Pilih salah satu" with one choice; one action is no choice."""

    def test_one_possible_action_is_run_at_once(self):
        router, _ = self.router(answer("tidak_jelas", pilihan=["ubah pelanggan"]))
        outcome, _ = self.think(router, "Ubah")
        self.assertEqual(outcome.runs, ("ubah pelanggan",))
        self.assertNotIn(CHOOSE, outcome.replies[0].text)

    def test_two_actions_still_ask(self):
        router, _ = self.router(answer("tidak_jelas", pilihan=["ubah pelanggan", "pelanggan"]))
        outcome, _ = self.think(router, "Ubah")
        self.assertIn(CHOOSE, outcome.replies[0].text)


class ShowAmountToOwnerTests(RouterTestCase):
    """Owner 2026-12-17 "Tampilkan nominal": the Owner sees the amount before Jalankan; private numbers stay hidden."""

    def test_the_owner_sees_the_amount_before_jalankan(self):
        router, _ = self.router(answer(perintah=["keluar 9.999 bensin dari Kas Contoh"]))
        reply = self.think(router, "tadi isi bensin")[0].replies[0]
        self.assertIn("Maksud Anda:\nkeluar 9.999 bensin dari Kas Contoh\n", reply.text)
        self.assertNotIn(HIDDEN, reply.text)
        self.assertNotIn(HIDDEN_NOTE, reply.text)
        self.assertEqual([label for label, _ in buttons(reply)], ["✅ Jalankan", "❌ Batal"])

    def test_every_amount_form_is_shown_to_the_owner(self):
        for amount in ("Rp 9.999", "99rb", "9 juta", "99999"):
            self.assertEqual(hide_private(f"catat keluar {amount} bensin"), f"catat keluar {amount} bensin")

    def test_account_phone_and_address_stay_hidden_from_the_owner(self):
        text = hide_private("bayar 99rb ke rek 123456789, va 0000000001, 1234567890123, telp 0899 0000 0000, "
                            "Jl Contoh 1")
        for secret in ("123456789", "0000000001", "1234567890123", "0899", "Jl Contoh"):
            self.assertNotIn(secret, text)
        self.assertIn("99rb", text)
        router, _ = self.router(answer(perintah=["keluar 99rb ke rek 123456789 dari Kas Contoh"]))
        reply = self.think(router, "transfer ke Contoh")[0].replies[0]
        self.assertIn("99rb", reply.text)
        self.assertNotIn("123456789", reply.text)
        self.assertIn(PRIVATE_NOTE, reply.text)

    def test_jalankan_runs_the_command_as_typed(self):
        router, _ = self.router(answer(perintah=["keluar 9.999 bensin dari Kas Contoh"]))
        reply = self.think(router, "tadi isi bensin")[0].replies[0]
        with redirect_stdout(io.StringIO()):
            pressed = router.press(OWNER, buttons(reply)[0][1])
        self.assertEqual(pressed.runs, ("keluar 9.999 bensin dari Kas Contoh",))


class OrderWithoutNumberTests(RouterTestCase):
    def test_a_change_by_customer_name_shows_the_orders(self):
        router, _ = self.router(answer(perintah=["ubah tanggal Contoh 04-12-2026"]))
        outcome, _ = self.think(router, "tanggal pesanan Contoh salah")
        self.assertEqual(outcome.runs, ("pesanan Contoh",))


if __name__ == "__main__":
    unittest.main()


class TechnicalQuestionTests(RouterTestCase):
    """CT5: the Owner's questions about the server are answered from the health check's summary."""

    SUMMARY = {"checked_at": "2026-12-17T09:00+07:00", "problems": {}, "disk": 41, "memory": 50,
               "backup": {"at": "2026-12-17T02:17+07:00", "ok": True}, "uptime_days": 2, "reboot": False,
               "updates": {"all": 0, "security": 0}, "advice": ["Tidak ada yang perlu dilakukan."]}

    def local(self, result):
        model = FakeModel(result)
        model.answer_local = model.answer
        return model

    def test_the_question_is_recognised(self):
        from core.app import tech_questions
        for sentence in ("kenapa bot tadi lambat?", "backup semalam aman", "disk server penuh tidak",
                         "web kok lemot"):
            self.assertTrue(tech_questions.is_question(sentence), sentence)
        for sentence in ("bot catat uang masuk", "kenapa penjualan turun?", "stok bahan berapa"):
            self.assertFalse(tech_questions.is_question(sentence), sentence)

    def test_the_owner_gets_an_answer_and_the_summary(self):
        from unittest import mock
        from core.app import tech_status
        model = self.local({"saran": "Server sehat; backup semalam berhasil."})
        router, _ = self.router(None, model=model)
        with mock.patch.object(tech_status, "load", return_value=self.SUMMARY):
            outcome, log = self.think(router, "backup semalam aman?")
        text = outcome.replies[0].text
        self.assertTrue(text.startswith("🛠️ Teknis"))
        self.assertIn("backup semalam berhasil", text)
        self.assertIn("Keadaan server", text)
        self.assertIn("Disk: 41% terpakai", text)
        self.assertIn("agent=cto", log)

    def test_without_a_summary(self):
        from unittest import mock
        from core.app import tech_questions, tech_status
        router, _ = self.router(None, model=self.local({"saran": "x"}))
        with mock.patch.object(tech_status, "load", return_value=None):
            outcome, _ = self.think(router, "kenapa bot tadi lambat?")
        self.assertEqual(outcome.replies[0].text, tech_questions.NO_SUMMARY)

    def test_when_the_ai_fails_the_summary_is_shown(self):
        from unittest import mock
        from core.app import tech_status
        router, _ = self.router(None, model=self.local(RuntimeError("down")))
        with mock.patch.object(tech_status, "load", return_value=self.SUMMARY):
            outcome, _ = self.think(router, "kenapa bot tadi lambat?")
        self.assertIn("Disk: 41% terpakai", outcome.replies[0].text)

    def test_an_admin_is_not_answered_from_the_summary(self):
        from unittest import mock
        from core.app import tech_status
        router, _ = self.router(answer("tidak_jelas"))
        with mock.patch.object(tech_status, "load", return_value=self.SUMMARY) as loaded:
            self.think(router, "kenapa bot tadi lambat?", actor=ADMIN_ACTOR)
        loaded.assert_not_called()

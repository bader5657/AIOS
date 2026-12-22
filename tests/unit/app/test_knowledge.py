import unittest
from contextlib import contextmanager
from datetime import datetime

from core.app import knowledge
from core.app.customer_registration import Actor
from core.app.goods_receipt import operator_reference
from core.app.knowledge import NO_MATCH, NONE_YET, NOT_READY, ONLY, Knowledge, command_kind, is_save, words_of

OWNER = Actor(42, 42, "private", False)
ADMIN = Actor(7, 7, "private", False)
GROUP = Actor(42, -100, "group", False)
TEXT = ("Kardus makanan cocok memakai gramatur K150 untuk dinding luar.\n"
        "Jurnal uji: kekuatan tekan naik bila flute B dipakai.").encode()


class Tx:
    def __init__(self, state, ready=True, summary_ready=True):
        self.state, self.ready, self.summary_ready = state, ready, summary_ready

    def knowledge_summary_ready(self):
        return self.summary_ready

    def knowledge_summary(self, number):
        return self.state.setdefault("summaries", {}).get(number)

    def set_knowledge_summary(self, number, summary):
        self.state.setdefault("summaries", {})[number] = summary
        return True

    def owner(self):
        return (42, True)

    def active_member(self, user_id):
        return {7: ("admin", "Admin Uji")}.get(user_id)

    def knowledge_ready(self):
        return self.ready

    def add_knowledge(self, title, kind, file_name, parts, actor):
        number = len(self.state["docs"]) + 1
        self.state["docs"].append({"number": number, "title": title, "kind": kind, "file_name": file_name,
                                   "parts": len(parts), "bodies": parts, "by": actor, "hidden": False,
                                   "characters": sum(map(len, parts)), "created_at": datetime(2026, 12, 21, 9)})
        return number

    def knowledge_documents(self, limit=200):
        return [doc for doc in reversed(self.state["docs"]) if not doc["hidden"]][:limit]

    def knowledge_document(self, number):
        doc = next((d for d in self.state["docs"] if d["number"] == number and not d["hidden"]), None)
        return None if doc is None else {**doc, "first": doc["bodies"][0]}

    def search_knowledge(self, words, limit=5):
        self.state["words"] = words
        return [{"number": doc["number"], "title": doc["title"], "position": i, "body": body}
                for doc in self.knowledge_documents() for i, body in enumerate(doc["bodies"], 1)
                if any(word in body.lower() for word in words)][:limit]

    def knowledge_parts(self, number, limit=5):
        doc = next((d for d in self.state["docs"] if d["number"] == number and not d["hidden"]), None)
        return [] if doc is None else [{"number": number, "title": doc["title"], "position": i, "body": body}
                                       for i, body in enumerate(doc["bodies"], 1)][:limit]

    def hide_knowledge(self, number, actor):
        doc = next((d for d in self.state["docs"] if d["number"] == number), None)
        if doc is None or doc["hidden"]:
            return False
        doc["hidden"] = True
        return True


class Model:
    def __init__(self, answer=None, fail=False):
        self.answer, self.fail, self.asked = answer, fail, []

    def answer_local(self, instructions, sentence, schema):
        self.asked.append(sentence)
        if self.fail:
            raise RuntimeError("down")
        return self.answer


def service(model=None, ready=True, summary_ready=True):
    state = {"docs": []}

    @contextmanager
    def transactions():
        yield Tx(state, ready, summary_ready)
    return Knowledge(transactions, model, lambda data: ["isi pdf uji"]), state


class KnowledgeTests(unittest.TestCase):
    def test_commands(self):
        self.assertEqual(command_kind("pengetahuan"), ("list",))
        self.assertEqual(command_kind("Pengetahuan P-3"), ("show", 3))
        self.assertEqual(command_kind("sembunyikan pengetahuan p3"), ("hide", 3))
        self.assertEqual(command_kind("tanya: apa itu flute B?"), ("ask", "apa itu flute B?"))
        self.assertEqual(command_kind("tanya pengetahuan gramatur"), ("ask", "gramatur"))
        self.assertEqual(command_kind("tanya:"), ("ask", ""))
        self.assertIsNone(command_kind("tanya penasihat soal harga"))
        self.assertIsNone(command_kind("stok"))
        self.assertEqual(is_save("simpan pengetahuan"), "")
        self.assertEqual(is_save("simpan pengetahuan: Jurnal kemasan"), "Jurnal kemasan")
        self.assertEqual(is_save("pengetahuan"), "")
        self.assertIsNone(is_save("baca produk"))
        self.assertEqual(words_of("Apa gramatur yang cocok untuk kardus makanan 150?"),
                         ["gramatur", "cocok", "kardus", "makanan", "150"])

    def test_save_list_show_hide(self):
        maker, state = service()
        reply = maker.save(OWNER, "jurnal_kemasan.txt", TEXT, "simpan pengetahuan")[0].text
        self.assertIn('P-1 "jurnal kemasan" (Teks, 1 bagian', reply)
        self.assertEqual(state["docs"][0]["by"], operator_reference(42))
        maker.save(OWNER, "x.pdf", b"%PDF-1.7", "simpan pengetahuan: Laporan uji")
        self.assertEqual(state["docs"][1]["title"], "Laporan uji")
        listed = maker.handle(OWNER, "pengetahuan")[0].text
        self.assertLess(listed.index("P-2"), listed.index("P-1"))
        self.assertIn("Awal isi:\nKardus makanan", maker.handle(OWNER, "pengetahuan P-1")[0].text)
        self.assertIn("disembunyikan", maker.handle(OWNER, "sembunyikan pengetahuan P-1")[0].text)
        self.assertIn("sudah disembunyikan", maker.handle(OWNER, "sembunyikan pengetahuan P-1")[0].text)
        self.assertIn("tidak ada", maker.handle(OWNER, "pengetahuan P-1")[0].text)

    def test_unreadable_files_are_not_kept(self):
        maker, state = service()
        self.assertIn("belum bisa dibaca", maker.save(OWNER, "foto.jpg", b"\xff\xd8\xff", "")[0].text)
        self.assertIn("Berkas tidak disimpan", maker.save(OWNER, "kosong.txt", b"   ", "")[0].text)
        self.assertEqual(state["docs"], [])
        self.assertEqual(maker.handle(OWNER, "pengetahuan")[0].text, NONE_YET)

    def test_only_the_owner_in_a_private_chat(self):
        maker, state = service()
        self.assertEqual(maker.save(ADMIN, "a.txt", TEXT, "")[0].text, ONLY)
        self.assertEqual(maker.handle(ADMIN, "tanya: gramatur")[0].text, ONLY)
        self.assertEqual(maker.handle(GROUP, "pengetahuan")[0].text, "Akses ditolak.")
        self.assertEqual(service(ready=False)[0].handle(OWNER, "pengetahuan")[0].text, NOT_READY)
        self.assertEqual(state["docs"], [])

    def test_answer_from_the_local_ai_with_sources(self):
        model = Model({"jawaban": "Pakai gramatur K150 untuk dinding luar.", "sumber": [1, 9]})
        maker, state = service(model)
        maker.save(OWNER, "jurnal.txt", TEXT, "simpan pengetahuan")
        answer = maker.handle(OWNER, "tanya: gramatur apa yang cocok untuk kardus makanan?")[0].text
        self.assertTrue(answer.startswith("📚 Pakai gramatur K150"))
        self.assertIn('Sumber: P-1 "jurnal", bagian 1', answer)
        self.assertIn("AI lokal", answer)
        self.assertIn("[1] (P-1", model.asked[0])
        self.assertEqual(maker.handle(OWNER, "tanya: harga emas hari ini")[0].text, NO_MATCH)

    def test_asks_typed_without_the_colon(self):
        for text in ("tanya : ringkas P-1", "Tanya, ringkas P-1", "tanya ringkas P-1", "tanya isi berkas terbaru"):
            self.assertEqual(command_kind(text)[0], "ask", text)
        self.assertEqual(command_kind("ringkas P-1"), ("summary", 1))
        for text in ("tanya penjualan bulan ini bagaimana", "ringkas penjualan", "tanya"):
            self.assertIsNone(command_kind(text), text)

    def test_questions_about_a_whole_document_read_it_from_the_start(self):
        model = Model({"jawaban": "Berkas membahas gramatur kardus.", "sumber": [1]})
        maker, state = service(model)
        self.assertEqual(maker.handle(OWNER, "tanya: apa isi utama berkas ini?")[0].text, NONE_YET)
        maker.save(OWNER, "jurnal.txt", TEXT, "")
        maker.save(OWNER, "catatan.txt", "Catatan uji tentang lem.".encode(), "")
        answer = maker.handle(OWNER, "tanya: apa isi utama berkas ini?")[0].text
        self.assertIn('Sumber: P-2 "catatan", bagian 1', answer)
        self.assertIn("Catatan uji tentang lem.", model.asked[-1])
        maker.handle(OWNER, "tanya: ringkas P-1")
        self.assertIn("Kardus makanan", model.asked[-1])
        self.assertEqual(words_of("ringkas isi P-1 tentang kardus"), ["kardus"])
        self.assertIn("belum ada", maker.handle(OWNER, "tanya: ringkas P-9")[0].text.lower())

    def test_without_or_failing_ai_the_parts_are_shown(self):
        for model in (None, Model(fail=True), Model({"jawaban": " ", "sumber": []})):
            maker, _ = service(model)
            maker.save(OWNER, "jurnal.txt", TEXT, "")
            answer = maker.handle(OWNER, "tanya: flute")[0].text
            self.assertIn("Bagian yang paling cocok", answer)
            self.assertIn('P-1 "jurnal", bagian 1', answer)
        self.assertIn("tanya:", service()[0].handle(OWNER, "tanya:")[0].text)



class Answers(Model):
    """The local AI: a summary per call, numbered, so the order of the calls shows."""

    def answer_local(self, instructions, sentence, schema):
        self.asked.append((instructions, sentence))
        if self.fail:
            raise RuntimeError("down")
        return {"ringkasan": f"ringkasan {len(self.asked)}"}


class SummaryTests(unittest.TestCase):
    def long_text(self, parts):
        return "\n\n".join(f"Bagian uji {i}: " + "kata " * 400 for i in range(parts)).encode()

    def test_groups(self):
        self.assertEqual(knowledge.groups([]), [])
        self.assertEqual(knowledge.groups(["a  b", "c"]), ["a b\n\nc"])
        found = knowledge.groups([f"p{i} " + "x" * 3000 for i in range(13)])
        self.assertEqual(len(found), 5)  # 13 parts, 3 per group (at most 6 groups)
        self.assertTrue(all(len(group) <= knowledge.GROUP_CHARACTERS + 4 for group in found))
        self.assertIn("p12", found[-1])

    def test_a_word_file_is_wanted_when_saved_and_ringkas_answers_at_once_after(self):
        model = Answers()
        maker, state = service(model)
        maker.save(OWNER, "jurnal.txt", self.long_text(12), "")
        self.assertEqual(maker.summary_wanted(OWNER, number=1), 1)
        self.assertEqual(maker.summary_wanted(OWNER, "ringkas P-1"), 1)
        self.assertTrue(maker.start_summary())
        self.assertFalse(maker.start_summary())  # one at a time
        text = maker.summarize(OWNER, 1)[0].text
        self.assertTrue(maker.start_summary())  # ended
        maker._summarizing.release()
        self.assertGreater(len(model.asked), 2)
        self.assertEqual(model.asked[-1][0], knowledge.WHOLE_INSTRUCTIONS)
        self.assertIn('📝 Ringkasan P-1 "jurnal" (seluruh isi', text)
        self.assertIn(f"ringkasan {len(model.asked)}", text)
        self.assertEqual(state["summaries"][1], f"ringkasan {len(model.asked)}")
        asked = len(model.asked)
        self.assertIsNone(maker.summary_wanted(OWNER, "ringkas P-1"))  # kept
        self.assertEqual(maker.handle(OWNER, "ringkas P-1")[0].text, text)
        self.assertEqual(len(model.asked), asked)
        self.assertIn("📝 Ringkasan (AI lokal):", maker.handle(OWNER, "pengetahuan P-1")[0].text)

    def test_a_short_document_is_one_call(self):
        model = Answers()
        maker, _ = service(model)
        maker.save(OWNER, "jurnal.txt", TEXT, "")
        maker.start_summary()
        maker.summarize(OWNER, 1)
        self.assertEqual(len(model.asked), 1)
        self.assertIn("Kardus makanan", model.asked[0][1])

    def test_not_wanted(self):
        maker, _ = service(Answers())
        maker.save(OWNER, "data.csv", "a,b\n1,2".encode(), "")
        self.assertIsNone(maker.summary_wanted(OWNER, number=1))  # Excel and CSV only when asked
        self.assertEqual(maker.summary_wanted(OWNER, "ringkas P-1"), 1)
        self.assertIsNone(maker.summary_wanted(OWNER, "ringkas P-9"))
        self.assertIsNone(maker.summary_wanted(ADMIN, "ringkas P-1"))
        self.assertIsNone(maker.summary_wanted(OWNER, "tanya: gramatur"))
        self.assertIsNone(service(Answers(), summary_ready=False)[0].summary_wanted(OWNER, "ringkas P-1"))
        plain, _ = service()
        plain.save(OWNER, "jurnal.txt", TEXT, "")
        self.assertIsNone(plain.summary_wanted(OWNER, "ringkas P-1"))
        self.assertIn("Kardus makanan", plain.handle(OWNER, "ringkas P-1")[0].text)  # the opening parts

    def test_a_failing_ai_keeps_nothing(self):
        maker, state = service(Answers(fail=True))
        maker.save(OWNER, "jurnal.txt", TEXT, "")
        maker.start_summary()
        self.assertIn("belum berhasil", maker.summarize(OWNER, 1)[0].text)
        self.assertNotIn(1, state.get("summaries", {}))
        self.assertTrue(maker.start_summary())


if __name__ == "__main__":
    unittest.main()

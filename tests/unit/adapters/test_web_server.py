import asyncio
import json
import re
import sys
import tempfile
import unittest
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from urllib.parse import quote

from core.adapters.telegram import main
from core.adapters.web.server import COOKIE, SAVED, UNKNOWN, ZONE, WebServer
from core.app import tech_status
from core.app.customer_registration import Actor
from core.app.web_login import LOCKED, WRONG, WebLogin

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from test_web_login import ADMIN, OWNER, WORKER, FakeTx, Store  # noqa: E402

STORE = Store(ready=False)


@contextmanager
def transactions():
    yield FakeTx(STORE)


class RealBot:
    def __init__(self):
        self.sent = []

    async def send_message(self, chat_id, text, **options):
        self.sent.append((chat_id, text))


class Context:
    def __init__(self, bot_data):
        self.bot_data = bot_data


class Base:
    ready = False

    def setUp(self):
        self.store = Store(ready=self.ready)

        @contextmanager
        def accounts():
            yield FakeTx(self.store)

        self.accounts = accounts
        self.login = WebLogin(accounts, "https://aios.contoh.test")
        self.real = RealBot()
        self.typed = []
        self.uploads = []
        context = Context({"web_login": self.login})

        async def answer_text(update, bot):
            message = update.message
            if message.photo or message.document:
                file = message.photo[-1] if message.photo else message.document
                data = bytes(await (await file.get_file()).download_as_bytearray())
                self.uploads.append((message.caption, "photo" if message.photo else file.mime_type, data[:4]))
                if message.caption == "catat barang masuk":
                    await message.reply_text("Pratinjau barang masuk.")
                    return True
                return False
            self.typed.append(update.message.text)
            if update.message.text == "kabari owner":
                await bot.send_message(OWNER, "Admin mengubah sesuatu.", parse_mode=None)
                await update.message.reply_text("Owner sudah diberi tahu. <b>tebal</b>")
                return True
            if update.message.text == "form uji":
                await update.message.reply_text("Produksi:\nProduk Uji A:")
                return True
            if update.message.text == "excel":
                await bot.send_document(update.effective_chat.id, document=b"PK-data", filename="Laporan Uji.xlsx",
                                        caption="Laporan uji")
                return True
            return await main.answer_message(update, context)

        async def answer_press(update, bot):
            await main.handle_callback(update, context)
            return True

        self.server = WebServer(self.login, answer_text, answer_press, self.real)

    def upload(self, path, csrf, sid, data, caption, filename="foto.jpg"):
        boundary = "batasuji"
        parts = [f'--{boundary}\r\nContent-Disposition: form-data; name="c"\r\n\r\n{csrf}\r\n'.encode(),
                 f'--{boundary}\r\nContent-Disposition: form-data; name="keterangan"\r\n\r\n{caption}\r\n'.encode(),
                 (f'--{boundary}\r\nContent-Disposition: form-data; name="berkas"; filename="{filename}"\r\n'
                  f'Content-Type: application/octet-stream\r\n\r\n').encode() + data + b"\r\n",
                 f"--{boundary}--\r\n".encode()]
        headers = {"cookie": f"{COOKIE}={sid}", "content-type": f"multipart/form-data; boundary={boundary}"}
        return asyncio.run(self.server.respond("POST", path, headers, b"".join(parts)))

    def call(self, method, path, form=None, cookie=None):
        body = "&".join(f"{k}={quote(str(v)) if k in ('u', 'p', 's', 'b', 'b2') else v}"
                        for k, v in (form or {}).items()).encode()
        headers = {"cookie": f"{COOKIE}={cookie}"} if cookie else {}
        return asyncio.run(self.server.respond(method, path, headers, body))

    def link_sign_in(self, user_id):
        (reply,) = self.login.handle(Actor(user_id, user_id, "private", False), "web")
        token = reply.text.split("/masuk?t=")[1].split()[0]
        shown = self.call("GET", f"/masuk?t={token}")
        self.assertEqual(shown.status, 200)
        self.assertIn(b'action="/masuk"', shown.body)  # A button: GET alone does not sign in.
        done = self.call("POST", "/masuk", {"t": token})
        self.assertEqual(done.status, 303)
        self.check_once(token)
        return self.cookie_of(done)

    def check_once(self, token):
        self.assertEqual(self.call("POST", "/masuk", {"t": token}).status, 403)  # Used once.
        return None

    def cookie_of(self, response):
        cookie = dict(response.headers)["Set-Cookie"]
        self.assertIn("HttpOnly", cookie)
        self.assertIn("Secure", cookie)
        return cookie.split(";")[0].split("=", 1)[1]

    def sign_in(self, user_id):
        sid = self.link_sign_in(user_id)
        return sid, self.login.session(sid).csrf

    def page(self, sid, path="/m/chat"):
        response = self.call("GET", path, cookie=sid)
        self.assertEqual(response.status, 200)
        return response.body.decode()



class WebServerTests(Base, unittest.TestCase):
    def test_signed_out_sees_how_to_sign_in_and_nothing_else(self):
        self.assertIn('name="p" type="password"', self.call("GET", "/").body.decode())
        self.assertEqual(self.call("POST", "/m/chat/kirim", {"teks": "stok"}).status, 303)
        self.assertEqual(self.typed, [])
        self.assertEqual(self.call("GET", "/", cookie="palsu").status, 200)
        self.assertEqual(self.call("GET", "/gaya.css").status, 200)

    def test_menu_and_buttons_work_like_the_chat(self):
        sid, csrf = self.sign_in(OWNER)
        self.assertEqual(self.call("POST", "/m/chat/kirim", {"c": csrf, "teks": "menu"}, sid).status, 303)
        body = self.page(sid)
        self.assertIn("📦 Stok", body)
        entry = re.search(r'name="m" value="(\d+)"><input type="hidden" name="d" value="mn:stok"', body)
        self.assertIsNotNone(entry)
        self.call("POST", "/m/chat/tekan", {"c": csrf, "m": entry.group(1), "d": "mn:stok"}, sid)
        body = self.page(sid)
        self.assertIn("▶ 📦 Stok", body)
        self.assertIn("mo:", body)  # The same message now shows the Stok menus.
        self.call("POST", "/m/chat/tekan", {"c": csrf, "m": entry.group(1), "d": "palsu:1"}, sid)
        self.assertIn("Tombol itu sudah tidak berlaku", self.page(sid))

    def test_every_menu_is_a_page_with_its_four_actions(self):
        sid, csrf = self.sign_in(OWNER)
        home = self.page(sid, "/")
        self.assertIn('href="/m/pesanan"', home)
        self.assertIn("Ringkasan", home)
        body = self.page(sid, "/m/pelanggan")
        for label in ("📋 Lihat", "➕ Tambah", "✏️ Ubah", "🗑️ Hapus"):
            self.assertIn(label, body)
        self.assertIn("pelanggan", self.typed)  # Without a table the page shows the chat's own list.
        self.call("POST", "/m/supplier/aksi", {"c": csrf, "a": "t"}, sid)
        self.assertIn("Supplier baru tercatat dari surat jalan", self.page(sid, "/m/supplier"))
        self.call("POST", "/m/pesanan/aksi", {"c": csrf, "a": "h"}, sid)
        self.assertEqual(self.typed[-1], "hapus pesanan")
        self.assertEqual(self.call("GET", "/m/tidakada", cookie=sid).status, 404)
        self.assertEqual(self.call("POST", "/m/pesanan/lain", {"c": csrf}, sid).status, 404)
        body = self.page(sid, "/m/harga")  # M1b-5: a read-only page shows Lihat only
        self.assertIn("📋 Lihat", body)
        for label in ("➕ Tambah", "✏️ Ubah", "🗑️ Hapus"):
            self.assertNotIn(label, body)
        body = self.page(sid, "/m/foto_produk")  # the Owner kept Ubah and Hapus here
        self.assertIn("🗑️ Hapus", body)

    def test_a_form_from_the_bot_can_be_put_in_the_box(self):
        sid, csrf = self.sign_in(OWNER)
        self.call("POST", "/m/chat/kirim", {"c": csrf, "teks": "form%20uji"}, sid)
        entry = re.search(r'action="/m/chat/isi"><input type="hidden" name="c" value="[^"]+">'
                          r'<input type="hidden" name="m" value="(\d+)"', self.page(sid)).group(1)
        self.call("POST", "/m/chat/isi", {"c": csrf, "m": entry}, sid)
        self.assertIn("&gt;Produksi:\nProduk Uji A:</textarea>".replace("&gt;", ">"), self.page(sid))

    def test_a_form_from_the_bot_is_changed_in_a_column_form(self):
        sid, csrf = self.sign_in(OWNER)
        self.call("POST", "/m/produksi/kirim", {"c": csrf, "teks": "form%20uji"}, sid)
        entry = re.search(r'href="/m/produksi\?ubah=(\d+)#isian"', self.page(sid, "/m/produksi")).group(1)
        form = self.page(sid, f"/m/produksi?ubah={entry}")
        self.assertIn('<label for="f0">Produk Uji A</label>', form)
        self.assertIn('name="f0" value="" data-angka>', form)  # I3-b: an amount under a product's name: no 🎤
        self.call("POST", "/m/produksi/ubah", {"c": csrf, "m": entry, "f0": "84"}, sid)
        self.assertEqual(self.typed[-1], "Produksi:\nProduk Uji A: 84")
        self.call("POST", "/m/produksi/ubah", {"c": csrf, "m": "999", "f0": "84"}, sid)
        self.assertIn("Isian itu sudah tidak ada", self.page(sid, "/m/produksi"))

    def test_the_product_form_says_what_each_box_wants(self):
        from types import SimpleNamespace
        from core.adapters.web import forms
        text = ("Produk:\nNama: Produk Uji A\nUkuran: \nHarga jual: \nSambungan: \nBeli jadi: 25.000 per kodi\n"
                "Isi ikat: \nBahan:\nKerja:")
        html = self.server._edit_form(SimpleNamespace(csrf="c" * 32), "produk", 1, forms.parse(text),
                                      {"materials": ["Bahan Uji"], "work": ["Pond Uji"]})
        for part in ("Kosongkan bila selalu dibuat sendiri", "1 lembar jadi N pcs", "Bahan (nama di stok)",
                     'list="bahan_daftar"', '<option value="Bahan Uji">', 'list="kerja_daftar"',
                     '<option value="Pond Uji">', 'placeholder="mis. out 2 atau 0,01 kg"',
                     "Pekerjaan (nama di daftar biaya)"):
            self.assertIn(part, html)
        # Without the lists the form still works, only without choices.
        bare = self.server._edit_form(SimpleNamespace(csrf="c" * 32), "produk", 1, forms.parse(text))
        self.assertNotIn("datalist", bare)
        self.assertRegex(html, r'<label for="f\d">Nama</label><input id="f\d" name="f\d" value="Produk Uji A">')
        self.assertRegex(html, r'<label for="f\d">Harga jual</label><input [^>]*data-angka>')
        self.assertIn("1 lembar jadi N pcs", bare)
        # Other forms keep their plain boxes.
        other = self.server._edit_form(SimpleNamespace(csrf="c" * 32), "barang", 1,
                                       forms.parse("Update stok:\nBahan:\nKertas Uji: 1.000 lembar"))
        self.assertNotIn("1 lembar jadi N pcs", other)

    def test_update_stok_shows_its_groups_as_headings_in_order(self):
        from types import SimpleNamespace
        from core.adapters.web import forms
        text = "Update stok:\nBarang jadi:\nProduk Uji A: 0 pcs\nBahan:\nKertas Uji: 1.000 lembar"
        html = self.server._edit_form(SimpleNamespace(csrf="c" * 32), "barang", 1, forms.parse(text))
        order = [html.index(part) for part in ("<h2>Barang jadi</h2>", ">Produk Uji A</label>", "<h2>Bahan</h2>",
                                               ">Kertas Uji</label>")]
        self.assertEqual(order, sorted(order))
        self.assertNotIn("Takaran", html)

    def test_unknown_text_messages_for_others_files_and_escaping(self):
        sid, csrf = self.sign_in(ADMIN)
        self.call("POST", "/m/chat/kirim", {"c": csrf, "teks": "halo%20aios"}, sid)
        self.assertIn(UNKNOWN, self.page(sid))
        self.call("POST", "/m/chat/kirim", {"c": csrf, "teks": "kabari%20owner"}, sid)
        self.assertEqual(self.real.sent, [(OWNER, "Admin mengubah sesuatu.")])
        body = self.page(sid)
        self.assertIn("&lt;b&gt;tebal&lt;/b&gt;", body)
        self.call("POST", "/m/chat/kirim", {"c": csrf, "teks": "excel"}, sid)
        link = re.search(r'href="(/berkas/chat/\d+)"', self.page(sid)).group(1)
        file = self.call("GET", link, cookie=sid)
        self.assertEqual(file.body, b"PK-data")
        self.assertIn("attachment", dict(file.headers)["Content-Disposition"])
        self.assertEqual(self.call("GET", link).status, 303)  # Not without a session.

    def test_photos_and_pdfs_go_to_the_readers_with_their_caption(self):
        sid, csrf = self.sign_in(OWNER)
        self.assertIn('enctype="multipart/form-data"', self.page(sid, "/m/barang_masuk"))
        self.assertIn('value="catat barang masuk"', self.page(sid, "/m/barang_masuk"))
        jpeg = b"\xff\xd8\xff\xe0" + b"0" * 100
        self.assertEqual(self.upload("/m/barang_masuk/unggah", csrf, sid, jpeg, "catat barang masuk").status, 303)
        self.assertEqual(self.uploads[-1], ("catat barang masuk", "photo", b"\xff\xd8\xff\xe0"))
        body = self.page(sid, "/m/barang_masuk")
        self.assertIn("📎 foto.jpg\ncatat barang masuk", body)
        self.assertIn("Pratinjau barang masuk.", body)
        self.upload("/m/uang/unggah", csrf, sid, b"%PDF-1.7 uji", "impor bca", "rekening.pdf")
        self.assertEqual(self.uploads[-1], ("impor bca", "application/pdf", b"%PDF"))
        self.assertIn("tidak ada yang membacanya", self.page(sid, "/m/uang"))
        before = len(self.uploads)
        self.upload("/m/uang/unggah", csrf, sid, b"MZ bukan foto", "impor bca", "x.exe")
        self.assertEqual(len(self.uploads), before)
        self.assertIn("Berkas tidak bisa dibaca", self.page(sid, "/m/uang"))
        self.assertEqual(self.upload("/m/uang/unggah", "salah", sid, jpeg, "").status, 403)

    def test_a_recording_is_a_voice_message_and_the_button_shows_only_when_on(self):
        sid, csrf = self.sign_in(OWNER)
        self.assertNotIn('id="rekam"', self.page(sid, "/m/chat"))
        self.assertIn("audio/*", self.page(sid, "/m/chat"))
        self.upload("/m/chat/unggah", csrf, sid, b"\x1a\x45\xdf\xa3" + b"0" * 50, "", "suara.webm")
        page = self.login.session(sid).state["pages"]["chat"]
        self.assertEqual(page.entries[-2]["text"], "📎 🎤 Pesan suara")
        self.assertIn("belum dinyalakan", page.entries[-1]["text"])  # Not offered as Pengetahuan.
        self.assertIsNone(page.held)
        self.server.voice = True
        body = self.page(sid, "/m/chat")
        self.assertIn('id="rekam" class="rekam" hidden', body)
        self.assertIn('<script src="/rekam.js" defer></script>', body)
        script = self.call("GET", "/rekam.js")
        self.assertEqual((script.status, script.content_type), (200, "text/javascript; charset=utf-8"))
        self.assertIn(b"MediaRecorder", script.body)
        from core.adapters.web.server import SECURITY_HEADERS
        policy = dict(SECURITY_HEADERS)["Content-Security-Policy"]
        self.assertIn("script-src 'self'", policy)
        self.assertNotIn("unsafe-inline", policy)

    def test_a_video_file_goes_to_the_video_reader(self):
        # I6: a video (by name and first bytes) is a video, not a voice message; up to 150 MB.
        sid, csrf = self.sign_in(OWNER)
        self.assertIn("video/*", self.page(sid, "/m/chat"))
        self.upload("/m/chat/unggah", csrf, sid, b"\x00\x00\x00\x18ftypisom" + b"0" * 50, "", "tutorial.mp4")
        page = self.login.session(sid).state["pages"]["chat"]
        self.assertEqual(page.entries[-2]["text"], "📎 🎬 tutorial.mp4")
        self.assertIn("Memahami video belum dinyalakan", page.entries[-1]["text"])
        self.assertIsNone(page.held)

    def test_video_kinds_by_name_and_first_bytes(self):
        from core.adapters.web.server import video_kind
        mp4 = b"\x00\x00\x00\x18ftypisom"
        self.assertEqual(video_kind("a.mp4", mp4), ("video/mp4", ".mp4"))
        self.assertEqual(video_kind("a.MOV", b"\x00\x00\x00\x14ftypqt  "), ("video/quicktime", ".mov"))
        self.assertEqual(video_kind("a.webm", b"\x1a\x45\xdf\xa3"), ("video/webm", ".webm"))
        self.assertIsNone(video_kind("suara.webm", b"\x1a\x45\xdf\xa3"))  # 🎤 Rekam suara
        self.assertIsNone(video_kind("suara.m4a", mp4))
        self.assertIsNone(video_kind("memo.mp4", b"\x00\x00\x00\x18ftypM4A "))
        self.assertIsNone(video_kind("a.mp4", b"MZ bukan video"))

    def test_sound_kinds_by_their_first_bytes(self):
        from core.adapters.web.server import sound_kind
        self.assertEqual(sound_kind(b"OggS\x00"), ("audio/ogg", ".ogg"))
        self.assertEqual(sound_kind(b"\x00\x00\x00\x1cftypM4A "), ("audio/mp4", ".m4a"))
        self.assertEqual(sound_kind(b"RIFF\x00\x00\x00\x00WAVEfmt "), ("audio/wav", ".wav"))
        self.assertEqual(sound_kind(b"ID3\x04"), ("audio/mpeg", ".mp3"))
        self.assertIsNone(sound_kind(b"PK\x03\x04"))

    def test_a_file_nobody_read_is_kept_and_its_kind_asked(self):
        sid, csrf = self.sign_in(OWNER)
        self.upload("/m/chat/unggah", csrf, sid, b"%PDF-1.7 uji", "", "rekening.pdf")
        page = self.login.session(sid).state["pages"]["chat"]
        asked = page.entries[-1]
        self.assertIn("belum terbaca", asked["text"])
        self.assertEqual(asked["rows"][0], (("🏦 Impor e-Statement bank", "web-jenis:0"),))
        self.call("POST", "/m/chat/tekan", {"c": csrf, "m": asked["id"], "d": "web-jenis:0"}, sid)
        self.assertEqual(self.uploads[-1], ("impor bank", "application/pdf", b"%PDF"))  # Not sent again.
        self.assertEqual(asked["rows"], ())
        self.assertIsNone(page.held)
        self.call("POST", "/m/chat/tekan", {"c": csrf, "m": asked["id"], "d": "web-jenis:0"}, sid)
        self.assertIn("sudah tidak disimpan", page.entries[-1]["text"])
        jpeg = b"\xff\xd8\xff\xe0" + b"0" * 100
        self.upload("/m/chat/unggah", csrf, sid, jpeg, "", "foto.jpg")
        asked = page.entries[-1]
        self.call("POST", "/m/chat/tekan", {"c": csrf, "m": asked["id"], "d": "web-jenis:0"}, sid)
        self.assertEqual(self.uploads[-1][0], "catat barang masuk")
        self.assertEqual(page.entries[-1]["text"], "Pratinjau barang masuk.")
        self.upload("/m/chat/unggah", csrf, sid, jpeg, "", "foto.jpg")
        asked = page.entries[-1]
        before = len(self.uploads)
        self.call("POST", "/m/chat/tekan", {"c": csrf, "m": asked["id"], "d": "web-jenis:x"}, sid)
        self.assertEqual(len(self.uploads), before)
        self.assertIn("Dibatalkan", page.entries[-1]["text"])
        self.upload("/m/chat/unggah", csrf, sid, jpeg, "kata asing", "foto.jpg")
        self.assertIn("tidak ada yang membacanya", page.entries[-1]["text"])  # Words given: no guessing here.

    def test_word_excel_and_text_files_reach_the_bot_and_can_be_kept_as_knowledge(self):
        import io
        import zipfile
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("word/document.xml", "<x/>")
        docx = buffer.getvalue()
        sid, csrf = self.sign_in(OWNER)
        body = self.page(sid, "/m/pengetahuan")
        self.assertIn('value="simpan pengetahuan"', body)
        self.assertIn(".docx,.xlsx,.csv,.txt", body)
        self.upload("/m/pengetahuan/unggah", csrf, sid, docx, "simpan pengetahuan", "jurnal.docx")
        self.assertEqual(self.uploads[-1][:2], ("simpan pengetahuan",
                                                "application/vnd.openxmlformats-officedocument."
                                                "wordprocessingml.document"))
        self.upload("/m/chat/unggah", csrf, sid, "Nama,Jumlah\nKardus Uji,3\n".encode(), "", "data.csv")
        page = self.login.session(sid).state["pages"]["chat"]
        asked = page.entries[-1]
        self.assertEqual([row[0][0] for row in asked["rows"]],
                         ["🏷️ Daftar produk", "📝 PO", "🏦 Mutasi bank", "📚 Simpan ke Pengetahuan", "❌ Batal"])
        self.call("POST", "/m/chat/tekan", {"c": csrf, "m": asked["id"], "d": "web-jenis:3"}, sid)
        self.assertEqual(self.uploads[-1][:2], ("simpan pengetahuan", "text/csv"))
        self.upload("/m/chat/unggah", csrf, sid, "Tanggal,Keterangan\n".encode(), "", "mutasi.csv")
        asked = page.entries[-1]
        self.call("POST", "/m/chat/tekan", {"c": csrf, "m": asked["id"], "d": "web-jenis:2"}, sid)
        self.assertEqual(self.uploads[-1][:2], ("impor bank", "text/csv"))
        self.upload("/m/chat/unggah", csrf, sid, docx, "", "catatan.docx")
        self.assertEqual(page.entries[-1]["rows"][0], (("📚 Simpan ke Pengetahuan", "web-jenis:0"),))
        before = len(self.uploads)
        self.upload("/m/chat/unggah", csrf, sid, b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1lama", "", "lama.doc")
        self.assertEqual(len(self.uploads), before)
        for role in (ADMIN, WORKER):
            other, _ = self.sign_in(role)
            self.assertNotIn('href="/m/pengetahuan"', self.page(other, "/menu"))

    def test_a_post_without_the_page_token_is_refused(self):
        sid, csrf = self.sign_in(OWNER)
        self.assertEqual(self.call("POST", "/m/chat/kirim", {"c": "salah", "teks": "menu"}, sid).status, 403)
        self.assertEqual(self.typed, [])

    def test_sign_out(self):
        sid, csrf = self.sign_in(OWNER)
        self.call("POST", "/keluar", {"c": csrf}, sid)
        self.assertIn('name="p" type="password"', self.page(sid, "/"))

    def test_over_a_real_socket(self):
        async def run():
            server = await self.server.start("127.0.0.1", 0)
            port = server.sockets[0].getsockname()[1]
            try:
                answers = []
                for request in (b"GET / HTTP/1.1\r\nHost: x\r\n\r\n", b"rusak\r\n\r\n",
                                b"POST /kirim HTTP/1.1\r\nContent-Length: 999999\r\n\r\n"):
                    reader, writer = await asyncio.open_connection("127.0.0.1", port)
                    writer.write(request)
                    await writer.drain()
                    answers.append(await reader.read())
                    writer.close()
                return answers
            finally:
                await self.server.close()

        page, broken, too_big = asyncio.run(run())
        self.assertTrue(page.startswith(b"HTTP/1.1 200 OK"))
        self.assertIn(b"Content-Security-Policy: default-src 'none'", page)
        self.assertIn(b"X-Frame-Options: DENY", page)
        self.assertTrue(broken.startswith(b"HTTP/1.1 400"))
        self.assertTrue(too_big.startswith(b"HTTP/1.1 400"))


class WebTablesTests(Base, unittest.TestCase):
    def setUp(self):
        super().setUp()
        import sys
        from pathlib import Path
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
        from test_web_data import transactions as data_transactions
        from core.app.web_data import WebData
        self.server.data = WebData(data_transactions)

    def test_tables_search_and_the_production_form(self):
        sid, csrf = self.sign_in(OWNER)
        home = self.page(sid, "/")
        self.assertIn("Piutang", home)
        self.assertIn("📋 Kerja hari ini", home)
        self.assertIn('<a href="/m/batas">🛒 Beli Bahan Uji', home)
        self.assertIn("Tagihan lewat jatuh tempo", home)
        self.assertIn("Stok bahan menipis", home)
        body = self.page(sid, "/m/barang")
        self.assertIn("<td>Produk Uji A</td>", body)
        self.assertNotIn("stok barang", self.typed)  # A table instead of the chat's list.
        body = self.page(sid, "/m/barang?cari=uji%20b")
        self.assertIn("Produk Uji B", body)
        self.assertNotIn("<td>Produk Uji A</td>", body)
        form = self.page(sid, "/m/produksi?isi=1")
        self.assertIn('value="Produk Uji A"', form)
        # Bought ready-made, but every product can be recorded (Owner 2026-12-20): under "Produk lain".
        self.assertLess(form.index('value="Produk Uji A"'), form.index("Produk lain"))
        self.assertLess(form.index("Produk lain"), form.index('value="Produk Uji B"'))
        self.call("POST", "/m/produksi/catat", {"c": csrf, "nama": "Produk%20Uji%20B", "jumlah": "5",
                                                "satuan": "pcs", "isi": ""}, sid)
        self.assertEqual(self.typed[-1], "Produksi:\nProduk Uji B: 5")
        self.call("POST", "/m/produksi/catat", {"c": csrf, "nama": "Produk%20Uji%20A", "jumlah": "84",
                                                "satuan": "ikat", "isi": "50"}, sid)
        self.assertEqual(self.typed[-1], "Produksi:\nProduk Uji A: 84 ikat isi 50")
        self.call("POST", "/m/produksi/catat", {"c": csrf, "nama": "Produk%20Uji%20A", "jumlah": "",
                                                "satuan": "pcs", "isi": ""}, sid)
        self.assertIn("Belum ada jumlah yang diisi.", self.page(sid, "/m/produksi"))

    def test_the_charts_page(self):
        sid, _ = self.sign_in(OWNER)
        self.assertIn('href="/grafik"', self.page(sid, "/"))
        body = self.page(sid, "/grafik")
        for title in ("Penjualan dan uang masuk per bulan", "Produk terlaris", "Piutang per pelanggan",
                      "Stok bahan dibanding batas"):
            self.assertIn(title, body)
        self.assertIn('<svg class="grafik"', body)
        self.assertNotIn("<script", body)
        worker, _ = self.sign_in(WORKER)
        body = self.page(worker, "/grafik")
        self.assertIn("Stok bahan dibanding batas", body)
        self.assertNotIn("Piutang per pelanggan", body)
        self.assertNotIn("Penjualan dan uang masuk", body)

    def test_tables_and_charts_download_as_excel(self):
        import io
        import zipfile
        sid, _ = self.sign_in(OWNER)
        self.assertIn('href="/m/barang/excel?cari=uji%20b"', self.page(sid, "/m/barang?cari=uji%20b"))
        response = self.call("GET", "/m/pesanan/excel", cookie=sid)
        self.assertEqual(response.status, 200)
        self.assertEqual(response.content_type, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        self.assertIn("attachment; filename*=UTF-8''aios-pesanan-", dict(response.headers)["Content-Disposition"])
        sheet = zipfile.ZipFile(io.BytesIO(response.body)).read("xl/worksheets/sheet1.xml").decode()
        self.assertIn("<v>60000</v>", sheet)  # Sisa as a number, not "Rp60.000".
        self.assertIn("Toko Uji", sheet)
        found = self.call("GET", "/m/barang/excel?cari=uji%20b", cookie=sid)
        sheet = zipfile.ZipFile(io.BytesIO(found.body)).read("xl/worksheets/sheet1.xml").decode()
        self.assertIn("Produk Uji B", sheet)
        self.assertNotIn("Produk Uji A", sheet)
        self.assertIn("<v>7</v>", sheet)
        self.assertIn('href="/grafik/excel"', self.page(sid, "/grafik"))
        charts = zipfile.ZipFile(io.BytesIO(self.call("GET", "/grafik/excel", cookie=sid).body))
        names = charts.read("xl/workbook.xml").decode()
        for name in ("Penjualan per bulan", "Produk terlaris", "Piutang", "Stok dan batas"):
            self.assertIn(name, names)
        self.assertEqual(self.call("GET", "/m/chat/excel", cookie=sid).status, 404)
        self.assertNotEqual(self.call("GET", "/m/pesanan/excel").status, 200)  # Not signed in.
        worker, _ = self.sign_in(WORKER)
        self.assertEqual(self.call("GET", "/m/pesanan/excel", cookie=worker).status, 404)
        self.assertEqual(self.call("GET", "/m/bahan/excel", cookie=worker).status, 200)
        charts = zipfile.ZipFile(io.BytesIO(self.call("GET", "/grafik/excel", cookie=worker).body))
        self.assertNotIn("Piutang", charts.read("xl/workbook.xml").decode())

    def test_the_history_page(self):
        import io
        import zipfile
        from datetime import date
        self.server.data._today = lambda: date(2026, 12, 18)
        sid, _ = self.sign_in(OWNER)
        self.assertIn('href="/riwayat"', self.page(sid, "/"))
        self.assertIn('href="/riwayat"', self.page(sid, "/menu"))
        body = self.page(sid, "/riwayat")
        self.assertIn("🕘 Riwayat", body)
        self.assertIn("Kas Uji → Bank Uji", body)
        self.assertIn('href="/riwayat/excel"', body)
        body = self.page(sid, "/riwayat?cari=supplier")
        self.assertIn("SJ-1", body)
        self.assertNotIn("Toko Uji (Kota Uji)", body)
        found = self.call("GET", "/riwayat/excel?cari=supplier", cookie=sid)
        self.assertIn("aios-riwayat-", dict(found.headers)["Content-Disposition"])
        sheet = zipfile.ZipFile(io.BytesIO(found.body)).read("xl/worksheets/sheet1.xml").decode()
        self.assertIn("<v>250000</v>", sheet)
        self.assertNotIn("Toko Uji", sheet)
        admin, _ = self.sign_in(ADMIN)
        body = self.page(admin, "/riwayat")
        self.assertIn("P-2 · Toko Uji", body)
        self.assertNotIn("Kas Uji", body)  # Catatan uang: Owner only.
        worker, _ = self.sign_in(WORKER)
        self.assertNotIn('href="/riwayat"', self.page(worker, "/"))
        self.assertEqual(self.call("GET", "/riwayat", cookie=worker).status, 404)
        self.assertEqual(self.call("GET", "/riwayat/excel", cookie=worker).status, 404)

    def test_the_balance_sheet_page_is_for_the_owner(self):
        import io
        import zipfile
        from core.app.web_data import Table
        rows = [("Harta", "Dompet Kas Uji", "Rp150.000"), ("Modal", "Modal (harta - utang)", "Rp150.000")]
        self.server.data.balance_sheet = lambda: Table(
            "⚖️ Neraca", ("Bagian", "Pos", "Jumlah"), rows, numeric=(2,), note="Per 20-12-2026, perkiraan.",
            sheet=(("Bagian", "Pos", "Jumlah"), [("Harta", "Dompet Kas Uji", 150000)]))
        sid, _ = self.sign_in(OWNER)
        self.assertIn('href="/neraca"', self.page(sid, "/"))
        self.assertIn('href="/neraca"', self.page(sid, "/menu"))
        body = self.page(sid, "/neraca")
        self.assertIn("Dompet Kas Uji", body)
        self.assertIn("perkiraan", body)
        found = self.call("GET", "/neraca/excel", cookie=sid)
        sheet = zipfile.ZipFile(io.BytesIO(found.body)).read("xl/worksheets/sheet1.xml").decode()
        self.assertIn("<v>150000</v>", sheet)
        for role in (ADMIN, WORKER):
            other, _ = self.sign_in(role)
            self.assertNotIn('href="/neraca"', self.page(other, "/"))
            self.assertEqual(self.call("GET", "/neraca", cookie=other).status, 404)
            self.assertEqual(self.call("GET", "/neraca/excel", cookie=other).status, 404)

    def test_the_insight_page_is_for_the_owner(self):
        # Rencana L1: Analisa usaha, computed by code; a part without data shows why it is empty.
        import io
        import zipfile
        from core.app.insight import Part
        self.server.data.insight = lambda: [
            Part("L1-a", "📦 PO ke pabrik per bulan", ("Bulan", "PO", "Lembar", "Nilai"),
                 [("Mar 2026", "2", "1.500", "Rp300.000")], numeric=(1, 2, 3),
                 sheet=[("Mar 2026", 2, 1500, 300000)]),
            Part("L1-b", "👥 Pelanggan", ("Pelanggan",), [], empty="Belum ada pesanan penjualan di AIOS.")]
        sid, csrf = self.sign_in(OWNER)
        self.assertIn('href="/analisa"', self.page(sid, "/"))
        self.assertIn('href="/analisa"', self.page(sid, "/menu"))
        body = self.page(sid, "/analisa")
        self.assertIn("Rp300.000", body)
        self.assertIn('href="/analisa?l=d"', body)  # L1-a to L1-d at the top, one at a time
        self.assertNotIn("L1-", body)  # the codes stay in the code (Owner 2026-12-22)
        self.assertIn(">Harga dan uang</a>", body)
        self.assertNotIn("Belum ada pesanan penjualan", body)
        self.assertIn("Belum ada pesanan penjualan", self.page(sid, "/analisa?l=b"))
        self.assertIn('class="analisa"', body)  # side by side (Owner 2026-12-22)
        self.assertIn('bagian lebar', body)  # a month table lies sideways
        self.assertIn("⏳ Belum terisi", self.page(sid, "/analisa?l=b"))
        self.assertIn("Rp300.000", self.page(sid, "/analisa?l=zz"))  # unknown: L1-a
        found = self.call("GET", "/analisa/excel", cookie=sid)
        sheet = zipfile.ZipFile(io.BytesIO(found.body)).read("xl/worksheets/sheet1.xml").decode()
        self.assertIn("<v>300000</v>", sheet)
        # L1-f: a draft PO only fills the 💬 Ketik box.
        draft = Part("L1-c", "📝 Draf PO bulan depan", ("Pabrik",), [("Pabrik Uji",)])
        draft.drafts = [("Pabrik Uji", "PO pembelian:\nSupplier: Pabrik Uji\nBarang:\nEF 1175x525 K125/M125; 700")]
        self.server.data.insight = lambda: [draft]
        self.assertIn("Isi form PO Pabrik Uji", self.page(sid, "/analisa?l=c"))
        found = self.call("POST", "/analisa/draf", cookie=sid,
                          form={"c": csrf, "teks": quote(draft.drafts[0][1])})
        self.assertIn(found.status, (302, 303))
        self.assertIn("Supplier: Pabrik Uji", self.page(sid, "/m/chat"))
        for role in (ADMIN, WORKER):
            other, _ = self.sign_in(role)
            self.assertNotIn('href="/analisa"', self.page(other, "/"))
            self.assertEqual(self.call("GET", "/analisa", cookie=other).status, 404)
            self.assertEqual(self.call("GET", "/analisa/excel", cookie=other).status, 404)

    def test_the_catalog_page_for_owner_and_admin(self):
        # AS5 (Owner 2026-12-22): every finished product, automatically in the blue style; website cards with
        # name, size and price; social media pictures with sizes only; a general photo for products without one.
        from io import BytesIO
        from unittest import mock
        from PIL import Image
        from core.adapters import background_removal
        out = BytesIO()
        Image.new("RGB", (400, 300), (200, 120, 40)).save(out, "JPEG")
        photo = out.getvalue()
        saved = []
        items = [{"product_id": "p-1", "name": "Produk Uji A", "size": "P 29 x L 15,5 x T 9,5 cm",
                  "price": "Rp 2.800", "photo": True, "own": True},
                 {"product_id": "p-2", "name": "Kotak Uji B", "size": "", "price": "", "photo": None, "own": False}]
        self.server.data.catalog = lambda with_photos=False: [
            {**item, "photo": photo if with_photos and item["photo"] else item["photo"]} for item in items]
        self.server.data.has_catalog_photo = lambda: bool(saved)
        self.server.data.save_catalog_photo = saved.append
        with mock.patch.object(background_removal, "_SHARED", [None]):  # no remover: the photo whole
            sid, csrf = self.sign_in(OWNER)
            self.assertIn('href="/katalog"', self.page(sid, "/"))
            body = self.page(sid, "/katalog")
            self.assertIn('src="/katalog/kartu?p=p-1"', body)
            self.assertIn('href="/katalog/pdf"', body)
            self.assertIn("Belum bisa dibuat", body)
            self.assertIn("Kotak Uji B", body)
            self.assertIn("Foto umum katalog (belum ada", body)
            self.assertIn("sheet tidak dibuatkan katalog", body)
            card = self.call("GET", "/katalog/kartu?p=p-1", cookie=sid)
            self.assertEqual((card.status, card.content_type), (200, "image/jpeg"))
            self.assertEqual(Image.open(BytesIO(card.body)).size, (1080, 1350))
            self.assertEqual(self.call("GET", "/katalog/kartu?p=p-9", cookie=sid).status, 404)
            # A new photo of the very same length still makes a new card (not the cached one).
            out = BytesIO()
            Image.new("RGB", (400, 300), (40, 120, 200)).save(out, "JPEG")
            other = out.getvalue()
            longest = max(len(photo), len(other))
            photo, other = photo + b"\0" * (longest - len(photo)), other + b"\0" * (longest - len(other))
            first = self.call("GET", "/katalog/kartu?p=p-1", cookie=sid).body
            photo = other
            self.assertNotEqual(self.call("GET", "/katalog/kartu?p=p-1", cookie=sid).body, first)
            pdf = self.call("GET", "/katalog/pdf", cookie=sid)
            self.assertTrue(pdf.body.startswith(b"%PDF"))
            social = self.page(sid, "/katalog?l=sosmed")
            self.assertIn('src="/katalog/sosmed?p=p-1"', social)
            self.assertNotIn("Rp 2.800", social)
            square = self.call("GET", "/katalog/sosmed?p=p-1", cookie=sid)
            self.assertEqual(Image.open(BytesIO(square.body)).size, (1080, 1080))
            tall = self.call("GET", "/katalog/sosmed?p=p-1&u=tegak&unduh=1", cookie=sid)
            self.assertEqual(Image.open(BytesIO(tall.body)).size, (1080, 1920))
            found = self.call("POST", "/katalog/draf", cookie=sid, form={"c": csrf, "produk": quote("Produk Uji A")})
            self.assertIn(found.status, (302, 303))
            self.assertIn("katalog Produk Uji A", self.page(sid, "/m/chat"))
            admin, _ = self.sign_in(ADMIN)
            self.assertEqual(self.call("GET", "/katalog", cookie=admin).status, 200)
            worker, _ = self.sign_in(WORKER)
            self.assertEqual(self.call("GET", "/katalog", cookie=worker).status, 404)
            self.assertEqual(self.call("GET", "/katalog/pdf", cookie=worker).status, 404)
            self.assertEqual(self.call("GET", "/katalog/sosmed?p=p-1", cookie=worker).status, 404)

    def test_the_general_catalog_photo_upload(self):
        from io import BytesIO
        from PIL import Image
        out = BytesIO()
        Image.new("RGB", (60, 40), (200, 120, 40)).save(out, "PNG")
        saved = []
        self.server.data.catalog = lambda with_photos=False: []
        self.server.data.has_catalog_photo = lambda: bool(saved)
        self.server.data.save_catalog_photo = saved.append
        sid, csrf = self.sign_in(OWNER)
        page = self.upload("/katalog/unggah", csrf, sid, out.getvalue(), "", "foto.png")
        self.assertIn("Foto umum katalog tersimpan", page.body.decode())
        self.assertEqual(saved, [out.getvalue()])
        self.assertIn("sudah ada, kirim lagi", page.body.decode())
        bad = self.upload("/katalog/unggah", csrf, sid, b"bukan foto", "", "x.png")
        self.assertIn("bukan foto JPG atau PNG", bad.body.decode())
        worker, worker_csrf = self.sign_in(WORKER)
        self.assertEqual(self.upload("/katalog/unggah", worker_csrf, worker, out.getvalue(), "").status, 404)
        self.assertEqual(saved, [out.getvalue()])

    def test_the_debts_page_is_for_the_owner(self):
        sid, _ = self.sign_in(OWNER)
        for key in ("utang", "saran"):  # K6 utang, K5b saran bulanan
            self.assertIn(f'href="/m/{key}"', self.page(sid, "/menu"))
            self.assertEqual(self.call("GET", f"/m/{key}", cookie=sid).status, 200)
        for role in (ADMIN, WORKER):
            other, csrf = self.sign_in(role)
            for key in ("utang", "saran"):
                self.assertNotIn(f'href="/m/{key}"', self.page(other, "/menu"))
                self.assertEqual(self.call("GET", f"/m/{key}", cookie=other).status, 404)
                self.assertEqual(self.call("GET", f"/m/{key}/excel", cookie=other).status, 404)
                self.assertEqual(self.call("POST", f"/m/{key}/aksi", {"c": csrf, "a": "l"}, other).status, 404)

    def test_the_owner_directives_page(self):
        sid, _ = self.sign_in(OWNER)
        self.assertIn('href="/arahan"', self.page(sid, "/"))
        self.assertIn('href="/arahan"', self.page(sid, "/menu"))
        body = self.page(sid, "/arahan")
        self.assertIn("🧭 Arahan Owner", body)
        self.assertIn("<td>A1</td>", body)
        self.assertIn("peringatan, bukan penolakan", body)
        self.assertIn("Penasihat usaha", body)
        for role in (ADMIN, WORKER):
            other, _ = self.sign_in(role)
            self.assertNotIn('href="/arahan"', self.page(other, "/"))
            self.assertEqual(self.call("GET", "/arahan", cookie=other).status, 404)

    def test_the_business_voice_is_set_by_the_owner(self):
        # CR5: the Owner sets the business's way of speaking on 🧭 Arahan Owner; content writers read it.
        import tempfile
        from unittest import mock
        from core.app import business_voice
        with tempfile.TemporaryDirectory() as root, \
                mock.patch.object(business_voice, "PATH", __import__("pathlib").Path(root) / "gaya.json"):
            sid, csrf = self.sign_in(OWNER)
            self.assertIn("🗣️ Gaya bahasa usaha", self.page(sid, "/arahan"))
            done = self.call("POST", "/arahan/gaya", {"c": csrf, "sapaan": "Kak", "tagar": "kardusuji"}, sid)
            self.assertIn("Gaya bahasa usaha tersimpan", done.body.decode())
            self.assertEqual(business_voice.load(), {"sapaan": "Kak", "tagar": "#kardusuji"})
            self.assertIn('value="Kak"', self.page(sid, "/arahan"))
            refused = self.call("POST", "/arahan/gaya", {"c": csrf, "slogan": "hubungi 0812 0000 0000"}, sid)
            self.assertIn("Tidak disimpan", refused.body.decode())
            self.assertEqual(business_voice.load()["sapaan"], "Kak")
            other, other_csrf = self.sign_in(ADMIN)
            self.assertEqual(self.call("POST", "/arahan/gaya", {"c": other_csrf, "sapaan": "X"}, other).status, 404)
            self.assertEqual(business_voice.load()["sapaan"], "Kak")

    def test_the_aios_map_is_for_the_owner(self):
        sid, _ = self.sign_in(OWNER)
        home = self.page(sid, "/")
        self.assertIn('href="/peta"', home)
        self.assertIn("% selesai (target 90%)", home)
        self.assertIn('href="/peta"', self.page(sid, "/menu"))
        body = self.page(sid, "/peta")
        self.assertIn("🗺️ Peta AIOS", body)
        self.assertIn("<progress", body)
        self.assertIn("💤 Ditunda sampai AIOS sekitar 90%", body)
        self.assertIn("<td>A1</td>", body)
        self.assertIn("🕓 Nanti", body)
        for role in (ADMIN, WORKER):
            other, _ = self.sign_in(role)
            self.assertNotIn('href="/peta"', self.page(other, "/"))
            self.assertNotIn("target 90%", self.page(other, "/"))
            self.assertEqual(self.call("GET", "/peta", cookie=other).status, 404)

    def test_the_rules_page_is_for_the_owner(self):
        # Decision Engine O10: the rule book and today's counts.
        sid, _ = self.sign_in(OWNER)
        self.assertIn('href="/aturan"', self.page(sid, "/"))
        self.assertIn('href="/aturan"', self.page(sid, "/menu"))
        body = self.page(sid, "/aturan")
        for text in ("📜 Aturan AIOS", "🟢 Boleh sendiri", "🟡 Tanya dulu ke Owner", "🔴 Dilarang", "Hari ini"):
            self.assertIn(text, body)
        for role in (ADMIN, WORKER):
            other, _ = self.sign_in(role)
            self.assertNotIn('href="/aturan"', self.page(other, "/"))
            self.assertEqual(self.call("GET", "/aturan", cookie=other).status, 404)

    def test_the_technical_page_is_for_the_owner_and_read_only(self):
        now = datetime.now(ZONE)
        summary = {"checked_at": now.isoformat(timespec="minutes"), "problems": {"disk": "Disk server hampir penuh."},
                   "disk": 90, "migrations": {"latest": "0041", "missing": []}, "grants": [],
                   "errors": {"count": 0, "kinds": []}, "advice": ["Disk sudah 90% terpakai; <b>minta</b> panduan."]}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "teknis.json"
            path.write_text(json.dumps(summary))
            with patch.object(tech_status, "PATH", path):
                sid, _ = self.sign_in(OWNER)
                self.assertIn('⚠️ Teknis: 1 hal perlu dicek', self.page(sid, "/"))
                self.assertIn('href="/teknis"', self.page(sid, "/menu"))
                body = self.page(sid, "/teknis")
                self.assertIn("🛠️ Teknis", body)
                self.assertIn("<td>🔴</td><td>Disk</td><td>90% terpakai</td>", body)
                self.assertIn("Lengkap (terakhir 0041)", body)
                self.assertIn("&lt;b&gt;minta&lt;/b&gt;", body)
                self.assertNotIn("<form method=\"post\" action=\"/teknis", body)
                for role in (ADMIN, WORKER):
                    other, _ = self.sign_in(role)
                    self.assertNotIn('href="/teknis"', self.page(other, "/"))
                    self.assertEqual(self.call("GET", "/teknis", cookie=other).status, 404)
            with patch.object(tech_status, "PATH", Path(tmp) / "missing.json"):
                sid, _ = self.sign_in(OWNER)
                self.assertIn("Ringkasan teknis belum ada", self.page(sid, "/teknis"))
                self.assertNotIn("⚠️ Teknis", self.page(sid, "/"))

    def test_the_page_reloads_itself_while_the_bot_works(self):
        sid, _ = self.sign_in(OWNER)
        self.assertNotIn('http-equiv="refresh"', self.page(sid, "/m/pesanan"))
        page = self.login.session(sid).state.setdefault("pages", {})["pesanan"]
        page.add("bot", "Membaca foto nota. Tunggu saja, tidak perlu kirim ulang.")
        body = self.page(sid, "/m/pesanan")
        self.assertIn('<meta http-equiv="refresh" content="5">', body)
        self.assertIn("dimuat ulang sendiri", body)
        page.add("bot", "Pratinjau nota.")
        self.assertNotIn('http-equiv="refresh"', self.page(sid, "/m/pesanan"))

    def test_the_phone_menu(self):
        sid, _ = self.sign_in(OWNER)
        home = self.page(sid, "/")
        self.assertIn('<nav class="bawah">', home)
        self.assertIn('href="/menu"', home)
        menu = self.page(sid, "/menu")
        self.assertIn('href="/m/pesanan"', menu)
        self.assertIn('href="/pengguna"', menu)
        worker, _ = self.sign_in(WORKER)
        menu = self.page(worker, "/menu")
        self.assertIn('href="/m/bahan"', menu)
        self.assertNotIn('href="/m/pesanan"', menu)
        self.assertNotIn('href="/pengguna"', menu)
        self.assertIn("Geser tabel", self.page(sid, "/m/pesanan"))

    def test_the_debt_page_has_three_forms_to_fill(self):
        from types import SimpleNamespace
        from core.app.web_data import WebData as Data
        sid, csrf = self.sign_in(OWNER)
        self.server.data = SimpleNamespace(
            table=lambda key: None, role=lambda user_id: "owner", form_text=Data.form_text,
            form_options=lambda key: {"suppliers": ["Supplier Uji"], "wallets": ["Kas Uji"],
                                      "debts": [("angsuran|Bank Uji", "Bank Uji · pinjaman bank · sisa Rp1")]})
        self.assertIn('href="/m/utang?isi=1"', self.page(sid, "/m/utang"))
        form = self.page(sid, "/m/utang?isi=1")
        for part in ("Catat pinjaman bank", "Catat utang supplier", "Bayar utang atau angsuran",
                     '<option value="Supplier Uji">', '<option value="angsuran|Bank Uji">', "Sisa pokok sekarang"):
            self.assertIn(part, form)
        self.call("POST", "/m/utang/catat", {"c": csrf, "jenis": "pinjaman", "nama": "Bank%20Uji", "pokok": "100jt",
                                             "angsuran": "3%2C2jt", "kali": "36", "tanggal": "5"}, sid)
        self.assertEqual(self.typed[-1], "catat pinjaman Bank Uji sisa pokok 100jt angsuran 3,2jt sisa 36 kali "
                                         "tanggal 5")
        self.call("POST", "/m/utang/catat", {"c": csrf, "jenis": "bayar", "utang": "angsuran%7CBank%20Uji",
                                             "jumlah": "", "dompet": "Kas%20Uji"}, sid)
        self.assertEqual(self.typed[-1], "bayar angsuran Bank Uji dari Kas Uji")

    def test_the_wallet_form_is_for_the_owner(self):
        sid, csrf = self.sign_in(OWNER)
        form = self.page(sid, "/m/dompet?isi=1")
        self.assertIn('name="saldo"', form)
        self.call("POST", "/m/dompet/catat", {"c": csrf, "nama": "Kas%20Baru", "jenis": "usaha", "saldo": "1jt",
                                              "tanggal": ""}, sid)
        self.assertEqual(self.typed[-1], "buat dompet Kas Baru usaha 1jt")
        other, _ = self.sign_in(ADMIN)
        self.assertIn("Hanya Owner yang membuat dompet.", self.page(other, "/m/dompet?isi=1"))

    def test_the_content_form_sends_the_chats_own_text(self):
        from types import SimpleNamespace
        from core.app.web_data import WebData as Data
        sid, csrf = self.sign_in(OWNER)
        self.server.data = SimpleNamespace(table=lambda key: None, role=lambda user_id: "owner",
                                           form_text=Data.form_text,
                                           form_options=lambda key: {"products": ["Produk Uji A"]})
        self.assertIn('href="/m/konten?isi=1"', self.page(sid, "/m/konten"))
        form = self.page(sid, "/m/konten?isi=1")
        for part in ('<option value="Produk Uji A">', '<option value="tiktok">', 'name="catatan"', "Tanpa harga"):
            self.assertIn(part, form)
        self.call("POST", "/m/konten/catat", {"c": csrf, "produk": "Produk%20Uji%20A", "tujuan": "instagram",
                                              "gaya": "resmi", "catatan": "promo%20akhir%20tahun"}, sid)
        self.assertEqual(self.typed[-1], "buat konten Produk Uji A untuk instagram resmi catatan: promo akhir tahun")

    def test_dictation_fills_a_field_and_runs_nothing(self):
        """I3-b: 🎤 beside a form field; the heard words come back as JSON, nothing is typed or saved."""
        import json
        from types import SimpleNamespace
        from core.app.web_data import WebData as Data
        heard = []
        self.server.dictate = lambda user_id, data: (heard.append((user_id, data[:4])) or ("promo akhir tahun", None))
        sid, csrf = self.sign_in(OWNER)
        self.server.data = SimpleNamespace(table=lambda key: None, role=lambda user_id: "owner",
                                           form_text=Data.form_text,
                                           form_options=lambda key: {"products": ["Produk Uji A"]})
        self.assertIn('src="/dikte.js"', self.page(sid, "/m/konten?isi=1"))
        self.assertNotIn('src="/dikte.js"', self.page(sid, "/m/konten"))
        script = self.call("GET", "/dikte.js")
        self.assertEqual(script.status, 200)
        self.assertIn(b"/dikte", script.body)

        def send(session, token, data=b"OggS" + b"0" * 50):
            boundary = "batasuji"
            parts = [f'--{boundary}\r\nContent-Disposition: form-data; name="c"\r\n\r\n{token}\r\n'.encode(),
                     (f'--{boundary}\r\nContent-Disposition: form-data; name="berkas"; filename="suara.ogg"\r\n'
                      f'Content-Type: audio/ogg\r\n\r\n').encode() + data + b"\r\n", f"--{boundary}--\r\n".encode()]
            headers = {"cookie": f"{COOKIE}={session}", "content-type": f"multipart/form-data; boundary={boundary}"}
            return asyncio.run(self.server.respond("POST", "/dikte", headers, b"".join(parts)))

        before = list(self.typed)
        answer = send(sid, csrf)
        self.assertEqual(json.loads(answer.body), {"teks": "promo akhir tahun"})
        self.assertEqual(heard, [(OWNER, b"OggS")])
        self.assertEqual(self.typed, before)
        self.assertEqual(send(sid, "salah").status, 403)
        self.assertIn("pesan", json.loads(send(sid, csrf, b"bukan suara").body))
        worker, worker_csrf = self.sign_in(WORKER)
        self.assertIn("Owner dan Admin", json.loads(send(worker, worker_csrf).body)["pesan"])
        self.assertEqual(len(heard), 1)
        self.server.dictate = None
        self.assertIn("belum dinyalakan", json.loads(send(sid, csrf).body)["pesan"])
        self.assertNotIn('src="/dikte.js"', self.page(sid, "/m/konten?isi=1"))
        from core.app.web_data import Table  # Codex P2: the form page never also shows the table
        self.server.data.table = lambda key: Table("Draf konten", ("No",), [("D-9",)])
        for dictate in (None, lambda user_id, data: ("x", None)):
            self.server.dictate = dictate
            self.assertNotIn("D-9", self.page(sid, "/m/konten?isi=1"))
        self.assertIn("D-9", self.page(sid, "/m/konten"))

    def test_a_tables_row_buttons_type_their_line(self):
        from types import SimpleNamespace
        from core.app.web_data import Table
        sid, csrf = self.sign_in(OWNER)
        table = Table("Draf konten", ("No", "Dipakai"), [("D-3", "belum")],
                      actions=[(("📤 Kirim ke Buffer", "kirim konten D-3 ke buffer"),)])
        self.server.data = SimpleNamespace(table=lambda key: table, role=lambda user_id: "owner")
        page = self.page(sid, "/m/konten")
        self.assertIn("<th>Tombol</th>", page)
        self.assertIn('action="/m/konten/kirim"', page)
        self.assertIn("📤 Kirim ke Buffer", page)
        self.call("POST", "/m/konten/kirim", {"c": csrf, "teks": "kirim%20konten%20D-3%20ke%20buffer"}, sid)
        self.assertEqual(self.typed[-1], "kirim konten D-3 ke buffer")

    def test_the_picture_form_sends_the_photo_with_the_chats_caption(self):
        from types import SimpleNamespace
        from core.app.web_data import WebData as Data
        sid, csrf = self.sign_in(OWNER)
        self.server.data = SimpleNamespace(table=lambda key: None, role=lambda user_id: "owner",
                                           form_text=Data.form_text,
                                           form_options=lambda key: {"products": ["Produk Uji A"]})
        form = self.page(sid, "/m/gambar?isi=1")
        for part in ('action="/m/gambar/unggah"', 'enctype="multipart/form-data"', '<option value="Produk Uji A">',
                     '<option value="bingkai">', 'name="tulisan"', "YouTube Shorts"):
            self.assertIn(part, form)
        boundary = "batasuji"
        jpeg = b"\xff\xd8\xff\xe0" + b"0" * 100
        fields = {"c": csrf, "produk": "Produk Uji A", "gaya": "bingkai", "tulisan": "promo akhir tahun"}
        parts = [f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{text}\r\n'.encode()
                 for name, text in fields.items()]
        parts.append((f'--{boundary}\r\nContent-Disposition: form-data; name="berkas"; filename="foto.jpg"\r\n'
                      f'Content-Type: image/jpeg\r\n\r\n').encode() + jpeg + b"\r\n")
        parts.append(f"--{boundary}--\r\n".encode())
        headers = {"cookie": f"{COOKIE}={sid}", "content-type": f"multipart/form-data; boundary={boundary}"}
        answer = asyncio.run(self.server.respond("POST", "/m/gambar/unggah", headers, b"".join(parts)))
        self.assertEqual(answer.status, 303)
        self.assertEqual(self.uploads[-1][:2], ("gambar Produk Uji A bingkai tulisan: promo akhir tahun", "photo"))

    def test_the_campaign_form_sends_the_chats_own_text(self):
        from types import SimpleNamespace
        from core.app.web_data import WebData as Data
        sid, csrf = self.sign_in(OWNER)
        self.server.data = SimpleNamespace(table=lambda key: None, role=lambda user_id: "owner",
                                           form_text=Data.form_text, form_options=lambda key: {})
        form = self.page(sid, "/m/kampanye?isi=1")
        for part in ('<option value="bulan depan">', 'name="catatan"', "Tanpa harga"):
            self.assertIn(part, form)
        self.call("POST", "/m/kampanye/catat", {"c": csrf, "untuk": "bulan%20depan",
                                                "catatan": "fokus%20toko%20online"}, sid)
        self.assertEqual(self.typed[-1], "buat kampanye bulan depan catatan: fokus toko online")
        self.call("POST", "/m/kampanye/catat", {"c": csrf, "untuk": "tahun%20depan", "catatan": ""}, sid)
        self.assertEqual(self.typed[-1], "buat kampanye bulan ini")

    def test_column_forms_send_the_chats_own_text(self):
        sid, csrf = self.sign_in(OWNER)
        self.assertIn('href="/m/pesanan?isi=1"', self.page(sid, "/m/pesanan"))
        form = self.page(sid, "/m/pesanan?isi=1")
        self.assertIn('<option value="Toko Uji (Kota Uji)">', form)
        self.assertIn('name="jumlah_barang"', form)
        self.call("POST", "/m/pesanan/catat", {"c": csrf, "jenis": "pesanan", "pelanggan": "Toko%20Uji",
                                               "tempo": "30%20hari", "nama": "Produk%20Uji%20A",
                                               "jumlah_barang": "10", "harga": ""}, sid)
        self.assertEqual(self.typed[-1], "Pesanan:\nPelanggan: Toko Uji\nTempo: 30 hari\nBarang:\nProduk Uji A; 10")
        self.call("POST", "/m/pesanan/catat", {"c": csrf, "pelanggan": "", "nama": "Produk%20Uji%20A",
                                               "jumlah_barang": "10"}, sid)
        self.assertIn("Pilih atau ketik pelanggan.", self.page(sid, "/m/pesanan"))
        self.assertIn('<option value="P-2">', self.page(sid, "/m/bayar?isi=1"))
        self.call("POST", "/m/bayar/catat", {"c": csrf, "nomor": "P-2", "jumlah": "60.000", "cara": "tunai"}, sid)
        self.assertEqual(self.typed[-1], "bayar P-2 60.000 tunai")
        self.assertIn("Kas Uji", self.page(sid, "/m/uang?isi=1"))
        self.call("POST", "/m/uang/catat", {"c": csrf, "jenis": "keluar", "jumlah": "850rb", "keterangan": "listrik",
                                            "dompet": "Kas%20Uji"}, sid)
        self.assertEqual(self.typed[-1], "keluar 850rb listrik dari Kas Uji")
        self.assertIn('name="alamat"', self.page(sid, "/m/pelanggan?isi=1"))
        self.call("POST", "/m/pelanggan/catat", {"c": csrf, "nama": "Toko%20Baru", "alamat": "Jalan%20Uji%202",
                                                 "kota": "Kota%20Uji"}, sid)
        self.assertTrue(self.typed[-1].startswith("Masukkan data pelanggan:\nNama: Toko Baru"))
        self.assertIn('list="bahan_daftar"', self.page(sid, "/m/produk?isi=1"))
        self.call("POST", "/m/produk/catat", {"c": csrf, "nama": "Produk%20Uji%20C", "harga": "2.800",
                                              "bahan": "Bahan%20Uji", "takaran": "out%204"}, sid)
        self.assertTrue(self.typed[-1].endswith("Bahan:\nBahan Uji; out 4"))


class WebAccountTests(Base, unittest.TestCase):
    ready = True

    def choose(self, sid, csrf, username, new, current=""):
        return self.call("POST", "/akun", {"c": csrf, "u": username, "s": current, "b": new, "b2": new}, sid)

    def test_the_owner_chooses_an_account_then_signs_in_with_it(self):
        sid = self.link_sign_in(OWNER)
        self.assertEqual(self.call("GET", "/", cookie=sid).headers, [("Location", "/akun")])  # Account first.
        csrf = self.login.session(sid).csrf
        self.assertIn("Pilih nama pengguna", self.page(sid, "/akun"))
        self.assertEqual(self.choose(sid, csrf, "owner.uji", "1234").status, 400)
        saved = self.choose(sid, csrf, "owner.uji", "kunci-uji-77")
        self.assertEqual(saved.status, 303)
        sid = self.cookie_of(saved)
        self.assertIn(SAVED, self.page(sid, "/akun"))
        self.assertIn("Ringkasan", self.page(sid, "/"))
        self.assertIn("Kata sandi sekarang", self.page(sid, "/akun"))  # Asked from now on.
        wrong = self.call("POST", "/masuk", {"u": "owner.uji", "p": "salah-sekali"})
        self.assertEqual(wrong.status, 403)
        self.assertIn(WRONG, wrong.body.decode())
        right = self.call("POST", "/masuk", {"u": "Owner.Uji", "p": "kunci-uji-77"})
        self.assertEqual(right.status, 303)
        self.assertEqual(dict(right.headers)["Location"], "/")
        restarted = WebLogin(self.accounts, "https://aios.contoh.test")  # After a restart.
        self.assertIsNotNone(restarted.session(self.cookie_of(right)))

    def test_the_owner_gives_a_worker_a_temporary_password(self):
        sid = self.link_sign_in(OWNER)
        sid = self.cookie_of(self.choose(sid, self.login.session(sid).csrf, "owner.uji", "kunci-uji-77"))
        csrf = self.login.session(sid).csrf
        people = self.page(sid, "/pengguna")
        self.assertIn("Karyawan Uji", people)
        self.call("POST", "/pengguna", {"c": csrf, "id": WORKER, "u": "karyawan1"}, sid)
        shown = self.page(sid, "/pengguna")
        password = re.search(r'<div class="sandi">([^<]+)</div>', shown).group(1)
        self.assertNotIn(password, self.page(sid, "/pengguna"))  # Shown once.
        self.call("POST", "/pengguna", {"c": csrf, "id": WORKER, "u": "owner.uji"}, sid)
        self.assertIn("sudah dipakai", self.page(sid, "/pengguna"))
        first = self.call("POST", "/masuk", {"u": "karyawan1", "p": password})
        self.assertEqual(dict(first.headers)["Location"], "/akun")
        worker = self.cookie_of(first)
        self.assertEqual(self.call("GET", "/m/bahan", cookie=worker).status, 303)  # Account first.
        worker = self.cookie_of(self.choose(worker, self.login.session(worker).csrf, "karyawan1", "milik-saya-9"))
        home = self.page(worker, "/")
        self.assertIn('href="/m/bahan"', home)
        self.assertNotIn('href="/m/pesanan"', home)  # Karyawan: the stock pages only.
        self.assertNotIn("/pengguna", home)
        self.assertEqual(self.call("GET", "/m/pesanan", cookie=worker).status, 404)
        self.assertEqual(self.call("GET", "/pengguna", cookie=worker).status, 404)
        self.assertEqual(self.call("POST", "/pengguna", {"c": self.login.session(worker).csrf, "id": ADMIN,
                                                         "u": "admin1"}, worker).status, 404)

    def test_the_owner_adds_and_removes_people_on_the_web(self):
        from core.app.business_members import BusinessMembers, web_only
        store = self.store

        class Members(BusinessMembers):
            def __init__(self):
                pass

            def add_web_person(self, owner_user_id, name, role):
                if owner_user_id != OWNER:
                    return None, "Akses ditolak."
                store.members[9_000_000_000_000_001] = (role, name)
                return 9_000_000_000_000_001, None

            def revoke(self, owner_user_id, user_id):
                store.members.pop(user_id, None)
                return None

        self.server.members = Members()
        sid = self.link_sign_in(OWNER)
        sid = self.cookie_of(self.choose(sid, self.login.session(sid).csrf, "owner.uji", "kunci-uji-77"))
        csrf = self.login.session(sid).csrf
        self.assertIn("Tambah orang", self.page(sid, "/pengguna"))
        self.call("POST", "/pengguna/tambah", {"c": csrf, "nama": "Karyawan%20Baru", "peran": "karyawan",
                                               "u": "baru1"}, sid)
        shown = self.page(sid, "/pengguna")
        self.assertIn("Karyawan Baru", shown)
        password = re.search(r'<div class="sandi">([^<]+)</div>', shown).group(1)
        new = self.cookie_of(self.call("POST", "/masuk", {"u": "baru1", "p": password}))
        self.assertEqual(self.call("GET", "/", cookie=new).headers, [("Location", "/akun")])
        self.call("POST", "/pengguna/cabut", {"c": csrf, "id": "9000000000000001"}, sid)
        self.assertIn("Centang kotak yakin", self.page(sid, "/pengguna"))
        self.call("POST", "/pengguna/cabut", {"c": csrf, "id": "9000000000000001", "yakin": "1"}, sid)
        self.assertIn("sudah dicabut", self.page(sid, "/pengguna"))
        self.assertEqual(self.call("GET", "/", cookie=new).status, 200)  # Signed out: the sign-in page.
        self.assertIn('name="p" type="password"', self.call("GET", "/", cookie=new).body.decode())
        self.assertTrue(web_only(9_000_000_000_000_001))

    def test_five_wrong_passwords_lock_the_account(self):
        sid = self.link_sign_in(OWNER)
        self.choose(sid, self.login.session(sid).csrf, "owner.uji", "kunci-uji-77")
        for _ in range(5):
            self.call("POST", "/masuk", {"u": "owner.uji", "p": "salah-sekali"})
        locked = self.call("POST", "/masuk", {"u": "owner.uji", "p": "kunci-uji-77"})
        self.assertIn(LOCKED.split(".")[0], locked.body.decode())


class TelegramWebCommandTests(unittest.TestCase):
    def test_the_link_is_sent_without_a_preview(self):
        from core.adapters.telegram.web_login import handle_web_login

        sent = []

        class Bot:
            async def send_message(self, chat_id, text, **options):
                sent.append((chat_id, text, options))

        class User:
            id, is_bot = OWNER, False

        class Chat:
            id, type = OWNER, "private"

        class Message:
            text = "web"
            forward_origin = sender_chat = via_bot = None

            def get_bot(self):
                return Bot()

            async def reply_text(self, text, **options):
                sent.append((OWNER, text, options))

        class Update:
            message, effective_user, effective_chat = Message(), User(), Chat()

        login = WebLogin(transactions, "https://aios.contoh.test")
        self.assertTrue(asyncio.run(handle_web_login(Update(), login)))
        ((chat_id, text, options),) = sent
        self.assertEqual(chat_id, OWNER)
        self.assertIn("https://aios.contoh.test/masuk?t=", text)
        self.assertIs(options["disable_web_page_preview"], True)
        sent.clear()
        self.assertTrue(asyncio.run(handle_web_login(Update(), None)))
        self.assertIn("belum diaktifkan", sent[0][1])


class ReportsOnlyTests(unittest.TestCase):
    def setUp(self):
        from core.adapters.telegram import web_login as module
        self.module = module
        self.sent = []
        sent = self.sent

        class Bot:
            async def send_message(self, chat_id, text, **options):
                sent.append((chat_id, text))

        class Message:
            forward_origin = sender_chat = via_bot = None

            def __init__(self, text):
                self.text = text

            def get_bot(self):
                return Bot()

            async def reply_text(self, text, **options):
                sent.append(("balas", text))

        class User:
            id, is_bot = OWNER, False

        class Chat:
            def __init__(self, kind):
                self.id, self.type = OWNER, kind

        class Query:
            async def answer(self, text, **options):
                sent.append(("tombol", text))

        class Update:
            def __init__(self, text=None, kind="private", query=None):
                self.message = Message(text) if text is not None else None
                self.callback_query, self.edited_message = query, None
                self.effective_user, self.effective_chat = User(), Chat(kind)

        self.Update, self.Query = Update, Query
        self.context = Context({"telegram_reports_only": "https://aios.contoh.test",
                                "web_login": WebLogin(transactions, "https://aios.contoh.test")})

    def gate(self, update, context=None):
        from telegram.ext import ApplicationHandlerStop
        try:
            asyncio.run(main.reports_only_gate(update, context or self.context))
        except ApplicationHandlerStop:
            return True
        return False

    def test_everything_goes_to_the_web_except_the_link(self):
        self.assertTrue(self.gate(self.Update("stok")))
        self.assertIn("https://aios.contoh.test", self.sent[-1][1])
        self.assertTrue(self.gate(self.Update("web")))
        self.assertIn("/masuk?t=", self.sent[-1][1])
        self.assertTrue(self.gate(self.Update(query=self.Query())))
        self.assertEqual(self.sent[-1][0], "tombol")
        before = len(self.sent)
        self.assertTrue(self.gate(self.Update("stok", "group")))  # Groups: stopped, no answer.
        self.assertEqual(len(self.sent), before)

    def test_off_by_default(self):
        self.assertFalse(self.gate(self.Update("stok"), Context({"telegram_reports_only": None})))
        self.assertEqual(self.sent, [])

    def test_configuration(self):
        from unittest import mock
        on = {"AIOS_TELEGRAM_REPORTS_ONLY": "1", "AIOS_WEB_ENABLED": "1", "AIOS_WEB_URL": "https://aios.contoh.test/"}
        with mock.patch.dict("os.environ", on):
            self.assertEqual(self.module.configured_reports_only(), "https://aios.contoh.test")
        with mock.patch.dict("os.environ", {**on, "AIOS_WEB_ENABLED": "0"}):
            self.assertIsNone(self.module.configured_reports_only())
        with mock.patch.dict("os.environ", {**on, "AIOS_TELEGRAM_REPORTS_ONLY": ""}):
            self.assertIsNone(self.module.configured_reports_only())


if __name__ == "__main__":
    unittest.main()

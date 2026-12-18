import asyncio
import re
import unittest
from contextlib import contextmanager

from core.adapters.telegram import main
from core.app.customer_registration import Actor
from core.adapters.web.server import COOKIE, UNKNOWN, WebServer
from core.app.web_login import WebLogin

OWNER, ADMIN = 101, 202


class FakeTx:
    def owner(self):
        return (OWNER, True)

    def active_member(self, user_id):
        return ("admin", "Admin Uji") if user_id == ADMIN else None


@contextmanager
def transactions():
    yield FakeTx()


class RealBot:
    def __init__(self):
        self.sent = []

    async def send_message(self, chat_id, text, **options):
        self.sent.append((chat_id, text))


class Context:
    def __init__(self, bot_data):
        self.bot_data = bot_data


class Base:
    def setUp(self):
        self.login = WebLogin(transactions, "https://aios.contoh.test")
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
        body = "&".join(f"{k}={v}" for k, v in (form or {}).items()).encode()
        headers = {"cookie": f"{COOKIE}={cookie}"} if cookie else {}
        return asyncio.run(self.server.respond(method, path, headers, body))

    def sign_in(self, user_id):
        (reply,) = self.login.handle(Actor(user_id, user_id, "private", False), "web")
        token = reply.text.split("/masuk?t=")[1].split()[0]
        shown = self.call("GET", f"/masuk?t={token}")
        self.assertEqual(shown.status, 200)
        self.assertIn(b'action="/masuk"', shown.body)  # A button: GET alone does not sign in.
        done = self.call("POST", "/masuk", {"t": token})
        self.assertEqual(done.status, 303)
        cookie = dict(done.headers)["Set-Cookie"]
        self.assertIn("HttpOnly", cookie)
        self.assertIn("Secure", cookie)
        sid = cookie.split(";")[0].split("=", 1)[1]
        self.assertEqual(self.call("POST", "/masuk", {"t": token}).status, 403)  # Used once.
        return sid, self.login.session(sid).csrf

    def page(self, sid, path="/m/chat"):
        response = self.call("GET", path, cookie=sid)
        self.assertEqual(response.status, 200)
        return response.body.decode()



class WebServerTests(Base, unittest.TestCase):
    def test_signed_out_sees_how_to_sign_in_and_nothing_else(self):
        self.assertIn("ketik <b>web</b>", self.call("GET", "/").body.decode())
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

    def test_a_form_from_the_bot_can_be_put_in_the_box(self):
        sid, csrf = self.sign_in(OWNER)
        self.call("POST", "/m/chat/kirim", {"c": csrf, "teks": "form%20uji"}, sid)
        entry = re.search(r'action="/m/chat/isi"><input type="hidden" name="c" value="[^"]+">'
                          r'<input type="hidden" name="m" value="(\d+)"', self.page(sid)).group(1)
        self.call("POST", "/m/chat/isi", {"c": csrf, "m": entry}, sid)
        self.assertIn("&gt;Produksi:\nProduk Uji A:</textarea>".replace("&gt;", ">"), self.page(sid))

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

    def test_a_post_without_the_page_token_is_refused(self):
        sid, csrf = self.sign_in(OWNER)
        self.assertEqual(self.call("POST", "/m/chat/kirim", {"c": "salah", "teks": "menu"}, sid).status, 403)
        self.assertEqual(self.typed, [])

    def test_sign_out(self):
        sid, csrf = self.sign_in(OWNER)
        self.call("POST", "/keluar", {"c": csrf}, sid)
        self.assertIn("ketik <b>web</b>", self.page(sid, "/"))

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
        self.assertIn("Piutang", self.page(sid, "/"))
        body = self.page(sid, "/m/barang")
        self.assertIn("<td>Produk Uji A</td>", body)
        self.assertNotIn("stok barang", self.typed)  # A table instead of the chat's list.
        body = self.page(sid, "/m/barang?cari=uji%20b")
        self.assertIn("Produk Uji B", body)
        self.assertNotIn("<td>Produk Uji A</td>", body)
        form = self.page(sid, "/m/produksi?isi=1")
        self.assertIn('value="Produk Uji A"', form)
        self.assertNotIn("Produk Uji B", form)  # Bought ready-made: on the Beli jadi form.
        self.call("POST", "/m/produksi/catat", {"c": csrf, "nama": "Produk%20Uji%20A", "jumlah": "84",
                                                "satuan": "ikat", "isi": "50"}, sid)
        self.assertEqual(self.typed[-1], "Produksi:\nProduk Uji A: 84 ikat isi 50")
        self.call("POST", "/m/produksi/catat", {"c": csrf, "nama": "Produk%20Uji%20A", "jumlah": "",
                                                "satuan": "pcs", "isi": ""}, sid)
        self.assertIn("Belum ada jumlah yang diisi.", self.page(sid, "/m/produksi"))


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


if __name__ == "__main__":
    unittest.main()

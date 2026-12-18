"""Server web AIOS (rencana W1a, docs/business/web.md): satu halaman percakapan di browser.

Standard library only, inside the bot's own process and event loop, so the web uses the same
handlers, database connections and checks as the chat. It listens on a private address only;
Traefik on the server adds HTTPS and forwards aios.<domain> here. Pages are rendered on the
server; there is no JavaScript and nothing is loaded from other sites.
"""
import asyncio
import html
import re
from http.cookies import SimpleCookie
from urllib.parse import parse_qs, quote, urlsplit

from core.adapters.web.bridge import Page, pressed, typed

COOKIE = "aios_sesi"
MAX_HEADER = 16 * 1024
MAX_BODY = 64 * 1024
MAX_TEXT = 4000
READ_SECONDS = 15
FILE_PATH = re.compile(r"/berkas/([0-9]{1,9})")
UNKNOWN = "Perintah tidak dikenal. Tekan 📋 Menu, atau ketik perintah seperti di chat Telegram."
FAILURE = "Maaf, terjadi gangguan. Coba lagi sebentar lagi."
TITLE = "AIOS"

STYLE = """
*{box-sizing:border-box}body{margin:0;font:16px/1.45 system-ui,-apple-system,Segoe UI,Roboto,sans-serif;
background:#f4f5f7;color:#1d2330}header{position:sticky;top:0;background:#1f3a5f;color:#fff;padding:10px 14px;
display:flex;gap:8px;align-items:center;flex-wrap:wrap}header b{flex:1;font-size:18px}
header form{margin:0}main{max-width:760px;margin:0 auto;padding:12px 12px 140px}
.m{background:#fff;border-radius:12px;padding:10px 12px;margin:8px 0;white-space:pre-wrap;
box-shadow:0 1px 2px rgba(0,0,0,.08);word-wrap:break-word}.aku{background:#dfeaff;margin-left:15%}
.bot{margin-right:5%}.rows{margin-top:8px}.row{display:flex;gap:6px;margin-top:6px;flex-wrap:wrap}
.row form{flex:1;margin:0}button{font:inherit;border:0;border-radius:9px;padding:9px 12px;cursor:pointer;
background:#e9edf3;color:#1d2330;width:100%}button:hover{background:#d9e0ea}
header button{background:#2f5687;color:#fff;width:auto}.kirim{position:fixed;bottom:0;left:0;right:0;
background:#fff;border-top:1px solid #dde2ea;padding:10px}.kirim form{max-width:760px;margin:0 auto;
display:flex;gap:8px}textarea{flex:1;font:inherit;padding:9px;border:1px solid #c8d0dc;border-radius:9px;
min-height:46px;max-height:40vh;resize:vertical}.kirim button{width:auto;background:#1f3a5f;color:#fff}
.tengah{max-width:420px;margin:12vh auto;background:#fff;border-radius:14px;padding:24px;text-align:center;
box-shadow:0 1px 3px rgba(0,0,0,.1)}.tengah button{background:#1f3a5f;color:#fff;margin-top:12px}
a{color:#1f3a5f}
"""
SECURITY_HEADERS = (
    ("Content-Security-Policy", "default-src 'none'; style-src 'self'; form-action 'self'; "
                                "frame-ancestors 'none'; base-uri 'none'"),
    ("X-Content-Type-Options", "nosniff"),
    ("Referrer-Policy", "no-referrer"),
    ("X-Frame-Options", "DENY"),
    ("Cache-Control", "no-store"),
    ("Strict-Transport-Security", "max-age=31536000"),
)


class Response:
    def __init__(self, status, body=b"", content_type="text/html; charset=utf-8", headers=()):
        self.status, self.body, self.content_type, self.headers = status, body, content_type, list(headers)


def _page(title, body):
    return (f'<!doctype html><html lang="id"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<meta name="robots" content="noindex"><title>{html.escape(title)}</title>'
            f'<link rel="stylesheet" href="/gaya.css"></head><body>{body}</body></html>').encode()


def _hidden(name, value):
    return f'<input type="hidden" name="{name}" value="{html.escape(str(value), quote=True)}">'


class WebServer:
    """`answer_text(update, bot)` and `answer_press(update, bot)` are main's chains; True when answered."""

    def __init__(self, login, answer_text, answer_press, real_bot=None):
        self.login, self.answer_text, self.answer_press = login, answer_text, answer_press
        self.real_bot = real_bot
        self._server = None

    async def start(self, host, port):
        self._server = await asyncio.start_server(self._connection, host, port)
        return self._server

    async def close(self):
        if self._server is not None:
            self._server.close()
            await self._server.wait_closed()

    # ---- HTTP ----
    async def _connection(self, reader, writer):
        try:
            try:
                request = await asyncio.wait_for(self._read(reader), READ_SECONDS)
            except (asyncio.TimeoutError, ValueError, asyncio.IncompleteReadError, asyncio.LimitOverrunError):
                request = None
            if request is None:
                response = Response(400, b"Bad request", "text/plain; charset=utf-8")
            else:
                try:
                    response = await self.respond(*request)
                except Exception:
                    response = Response(500, _page(TITLE, f'<div class="tengah">{FAILURE}</div>'))
            writer.write(self._encode(response))
            await writer.drain()
        except (ConnectionError, asyncio.CancelledError):
            pass
        finally:
            writer.close()

    @staticmethod
    async def _read(reader):
        head = await reader.readuntil(b"\r\n\r\n")
        if len(head) > MAX_HEADER:
            raise ValueError("header")
        lines = head.decode("latin-1").split("\r\n")
        parts = lines[0].split(" ")
        if len(parts) != 3:
            raise ValueError("request line")
        method, target = parts[0], parts[1]
        headers = {}
        for line in lines[1:]:
            if ":" in line:
                name, value = line.split(":", 1)
                headers[name.strip().lower()] = value.strip()
        length = headers.get("content-length", "0")
        if not length.isdigit() or int(length) > MAX_BODY:
            raise ValueError("body")
        body = await reader.readexactly(int(length)) if int(length) else b""
        return method, target, headers, body

    @staticmethod
    def _encode(response):
        reasons = {200: "OK", 303: "See Other", 400: "Bad Request", 403: "Forbidden", 404: "Not Found",
                   405: "Method Not Allowed", 500: "Internal Server Error"}
        lines = [f"HTTP/1.1 {response.status} {reasons.get(response.status, 'OK')}",
                 f"Content-Type: {response.content_type}", f"Content-Length: {len(response.body)}",
                 "Connection: close"]
        lines += [f"{name}: {value}" for name, value in SECURITY_HEADERS + tuple(response.headers)]
        return ("\r\n".join(lines) + "\r\n\r\n").encode("latin-1") + response.body

    # ---- Routes ----
    async def respond(self, method, target, headers, body):
        url = urlsplit(target)
        path = url.path
        query = parse_qs(url.query)
        form = parse_qs(body.decode("utf-8", "replace")) if method == "POST" else {}
        value = lambda source, name: (source.get(name) or [""])[0]
        session = self.login.session(self._cookie(headers))
        if path == "/gaya.css" and method == "GET":
            return Response(200, STYLE.encode(), "text/css; charset=utf-8")
        if path == "/masuk":
            if method == "GET":
                return self._sign_in_page(value(query, "t"))
            if method == "POST":
                return self._sign_in(value(form, "t"))
            return Response(405)
        if session is None:
            if method == "GET" and path == "/":
                return self._signed_out()
            return self._redirect("/")
        if method == "GET" and path == "/":
            return Response(200, self._chat(session))
        found = FILE_PATH.fullmatch(path)
        if method == "GET" and found:
            return self._file(session, found.group(1))
        if method != "POST":
            return Response(404, _page(TITLE, '<div class="tengah">Halaman tidak ada. <a href="/">Kembali</a></div>'))
        if value(form, "c") != session.csrf:
            return Response(403, _page(TITLE, '<div class="tengah">Halaman kedaluwarsa. <a href="/">Buka lagi</a></div>'))
        if path == "/keluar":
            self.login.end(session.sid)
            return self._redirect("/", (("Set-Cookie", f"{COOKIE}=; Path=/; Max-Age=0; Secure; HttpOnly; "
                                                       "SameSite=Lax"),))
        page = session.state.setdefault("page", Page())
        lock = session.state.setdefault("lock", asyncio.Lock())
        async with lock:
            if path == "/kirim":
                text = value(form, "teks").strip()[:MAX_TEXT]
                if text:
                    await self._typed(session, page, text)
            elif path == "/tekan":
                entry_id = value(form, "m")
                if entry_id.isdigit():
                    await self._pressed(session, page, int(entry_id), value(form, "d"))
            elif path == "/bersih":
                page.clear()
            else:
                return Response(404)
        return self._redirect("/#akhir")

    async def _typed(self, session, page, text):
        update, bot = typed(page, session.user_id, text, self.real_bot)
        try:
            if not await self.answer_text(update, bot):
                page.add("bot", UNKNOWN)
        except Exception:
            page.add("bot", FAILURE)

    async def _pressed(self, session, page, entry_id, data):
        update, bot = pressed(page, session.user_id, entry_id, data, self.real_bot)
        if update is None:
            page.add("bot", "Tombol itu sudah tidak berlaku. Tekan 📋 Menu.")
            return
        label = next((label for row in page.entry(entry_id)["rows"] for label, value in row if value == data), "")
        page.add("aku", f"▶ {label}")
        try:
            await self.answer_press(update, bot)
        except Exception:
            page.add("bot", FAILURE)

    # ---- Pages ----
    @staticmethod
    def _cookie(headers):
        cookie = SimpleCookie()
        try:
            cookie.load(headers.get("cookie", ""))
        except Exception:
            return None
        return cookie[COOKIE].value if COOKIE in cookie else None

    @staticmethod
    def _redirect(location, headers=()):
        return Response(303, b"", headers=(("Location", location),) + tuple(headers))

    @staticmethod
    def _signed_out():
        return Response(200, _page(TITLE, '<div class="tengah"><h2>AIOS</h2><p>Untuk masuk, ketik '
                                          '<b>web</b> di chat bot AIOS di Telegram, lalu buka tautan '
                                          'yang dikirim bot.</p></div>'))

    @staticmethod
    def _sign_in_page(token):
        # A button, not an automatic sign-in: link previews and scanners open GET links too.
        return Response(200, _page(TITLE, '<div class="tengah"><h2>Masuk ke AIOS</h2>'
                                          '<form method="post" action="/masuk">' + _hidden("t", token)
                                   + '<button type="submit">Masuk</button></form></div>'))

    def _sign_in(self, token):
        session = self.login.redeem(token)
        if session is None:
            return Response(403, _page(TITLE, '<div class="tengah"><h2>Tautan tidak berlaku</h2><p>Tautan '
                                              'sudah dipakai atau lewat 10 menit. Ketik <b>web</b> lagi di '
                                              'bot untuk tautan baru.</p></div>'))
        cookie = f"{COOKIE}={session.sid}; Path=/; Max-Age={12 * 3600}; Secure; HttpOnly; SameSite=Lax"
        return self._redirect("/", (("Set-Cookie", cookie),))

    @staticmethod
    def _button(session, action, label, fields=(), css=""):
        hidden = _hidden("c", session.csrf) + "".join(_hidden(name, value) for name, value in fields)
        return (f'<form method="post" action="{action}">{hidden}'
                f'<button type="submit"{css}>{html.escape(label)}</button></form>')

    def _chat(self, session):
        page = session.state.setdefault("page", Page())
        header = ("<header><b>AIOS</b>" + self._button(session, "/kirim", "📋 Menu", (("teks", "menu"),))
                  + self._button(session, "/bersih", "🧹 Bersihkan")
                  + self._button(session, "/keluar", "Keluar") + "</header>")
        parts = []
        if not page.entries:
            parts.append('<div class="m bot">Selamat datang. Tekan 📋 Menu, atau ketik perintah seperti di '
                         'chat Telegram (mis. <b>stok</b>, <b>pesanan</b>). Foto tetap dikirim lewat '
                         'Telegram.</div>')
        for entry in page.entries:
            text = html.escape(entry["text"])
            if entry["file"] is not None:
                file_id, filename = entry["file"]
                text += (f'\n<a href="/berkas/{file_id}">⬇️ Unduh {html.escape(filename)}</a>')
            rows = "".join('<div class="row">' + "".join(
                self._button(session, "/tekan", label, (("m", entry["id"]), ("d", data))) for label, data in row)
                + "</div>" for row in entry["rows"])
            rows = f'<div class="rows">{rows}</div>' if rows else ""
            parts.append(f'<div class="m {entry["who"]}">{text}{rows}</div>')
        send = ('<div class="kirim"><form method="post" action="/kirim">' + _hidden("c", session.csrf)
                + '<textarea name="teks" placeholder="Ketik perintah atau isi form…" required></textarea>'
                + '<button type="submit">Kirim</button></form></div>')
        return _page(TITLE, header + "<main>" + "".join(parts) + '<div id="akhir"></div></main>' + send)

    @staticmethod
    def _file(session, file_id):
        page = session.state.setdefault("page", Page())
        found = page.files.get(file_id)
        if found is None:
            return Response(404, _page(TITLE, '<div class="tengah">Berkas sudah tidak ada. '
                                              '<a href="/">Kembali</a></div>'))
        filename, data = found
        kind = ("application/pdf" if filename.lower().endswith(".pdf")
                else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                if filename.lower().endswith(".xlsx") else "application/octet-stream")
        disposition = f"attachment; filename*=UTF-8''{quote(filename)}"
        return Response(200, data, kind, (("Content-Disposition", disposition),))

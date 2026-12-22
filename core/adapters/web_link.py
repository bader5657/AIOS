"""Fetches a public web page or a YouTube video's subtitles for 🔗 Baca link (I5, docs/business/baca_link.md).

Standard library only. Every address a link leads to (redirects too) is looked up first and must be a public
internet address; the connection then goes to that same checked address, so a name cannot switch to an address
inside the network between the check and the request. At most MAX_BYTES are read, with short time limits.
Nothing is sent with the request but the link itself: no cookie of the Owner, no AIOS data.
"""
from html import unescape
from html.parser import HTMLParser
from ipaddress import ip_address
from urllib.parse import parse_qs, urlencode, urljoin, urlsplit
import http.client
import json
import re
import socket
import ssl

from core.app.link_reader import LinkError, Page, is_youtube, refused

MAX_BYTES = 3 * 1024 * 1024
TIMEOUT_SECONDS = 20
MAX_REDIRECTS = 4
MAX_TEXT = 200_000
AGENT = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36"
PAGE_KINDS = ("text/html", "application/xhtml+xml", "text/plain")
SKIPPED = {"script", "style", "noscript", "svg", "nav", "footer", "header", "aside", "form", "iframe", "template",
           "button", "select", "canvas", "menu"}
BLOCKS = {"p", "div", "br", "li", "ul", "ol", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "table", "section",
          "article", "blockquote", "pre", "dd", "dt", "figcaption", "main", "hr"}
VIDEO_ID = re.compile(r"[A-Za-z0-9_-]{11}")
NO_SUBTITLES = "Teks (subtitle) video tidak tersedia; ringkasan hanya dari judul dan keterangan video."
# YouTube often asks servers to sign in ("bukan bot"); AIOS does not get around that, it keeps the public title.
TITLE_ONLY = ("YouTube tidak memberikan isi video ke server, hanya judulnya. Untuk isinya: buka video di YouTube → "
              "⋯ → Tampilkan transkrip, salin ke berkas teks, lalu kirim lewat 📎 dengan keterangan simpan "
              "pengetahuan.")


def _public_address(host):
    """The first public internet address of `host`; LinkError when any of its addresses is not public."""
    try:
        found = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
    except (OSError, UnicodeError):
        raise LinkError("Alamat web ini tidak ditemukan. Periksa link-nya.") from None
    addresses = [ip_address(item[4][0]) for item in found]
    if not addresses or any(not address.is_global for address in addresses):
        raise LinkError("Link ke jaringan dalam tidak dibaca; hanya halaman web umum.")
    return str(addresses[0])


class _Pinned(http.client.HTTPSConnection):
    """HTTPS to an address already checked, with the certificate checked for the real name."""

    def __init__(self, host, address, **options):
        super().__init__(host, timeout=TIMEOUT_SECONDS, context=ssl.create_default_context(), **options)
        self._address = address

    def connect(self):
        sock = socket.create_connection((self._address, self.port), self.timeout)
        self.sock = self._context.wrap_socket(sock, server_hostname=self.host)


class _PinnedPlain(http.client.HTTPConnection):
    def __init__(self, host, address):
        super().__init__(host, timeout=TIMEOUT_SECONDS)
        self._address = address

    def connect(self):
        self.sock = socket.create_connection((self._address, self.port), self.timeout)


def _get(url, headers=None):
    """(final url, content type, bytes) of a GET, following checked redirects."""
    for _ in range(MAX_REDIRECTS + 1):
        why = refused(url)
        if why:
            raise LinkError(why)
        parts = urlsplit(url)
        address = _public_address(parts.hostname)
        connection = (_Pinned(parts.hostname, address) if parts.scheme.lower() == "https"
                      else _PinnedPlain(parts.hostname, address))
        path = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
        try:
            connection.request("GET", path, headers={"User-Agent": AGENT, "Accept-Language": "id,en;q=0.8",
                                                     "Accept": "text/html,text/plain;q=0.9,*/*;q=0.5",
                                                     **(headers or {})})
            response = connection.getresponse()
            if response.status in (301, 302, 303, 307, 308):
                target = response.getheader("Location")
                if not target:
                    raise LinkError("Halaman ini mengalihkan tanpa tujuan.")
                url = urljoin(url, target)
                continue
            if response.status != 200:
                raise LinkError(f"Halaman tidak bisa dibuka (kode {response.status}). Mungkin perlu login atau "
                                "sudah dihapus.")
            data = response.read(MAX_BYTES + 1)
            return url, (response.getheader("Content-Type") or "").lower(), data[:MAX_BYTES]
        except (OSError, http.client.HTTPException, ssl.SSLError):
            raise LinkError("Halaman tidak bisa dihubungi sekarang. Coba lagi nanti.") from None
        finally:
            connection.close()
    raise LinkError("Halaman ini terlalu banyak mengalihkan.")


def _decode(data, kind):
    found = re.search(r"charset=([A-Za-z0-9_-]+)", kind) or re.search(rb"<meta[^>]+charset=[\"']?([A-Za-z0-9_-]+)",
                                                                       data[:4096], re.IGNORECASE)
    encoding = found.group(1) if found else "utf-8"
    encoding = encoding.decode("ascii", "ignore") if type(encoding) is bytes else encoding
    try:
        return data.decode(encoding, errors="replace")
    except LookupError:
        return data.decode("utf-8", errors="replace")


class _Text(HTMLParser):
    """The readable text of a page, its title and its description."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title, self.description, self._chunks, self._skip, self._in_title = "", "", [], 0, False

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if tag in SKIPPED:
            self._skip += 1
        elif tag == "title":
            self._in_title = True
        elif tag == "meta":
            name = (values.get("name") or values.get("property") or "").lower()
            if name in ("description", "og:description") and not self.description:
                self.description = values.get("content") or ""
            if name == "og:title" and values.get("content"):
                self.title = values["content"]
        if tag in BLOCKS:
            self._chunks.append("\n")

    def handle_endtag(self, tag):
        if tag in SKIPPED and self._skip:
            self._skip -= 1
        elif tag == "title":
            self._in_title = False
        if tag in BLOCKS:
            self._chunks.append("\n")

    def handle_data(self, data):
        if self._in_title and not self.title:
            self.title = data
        elif not self._skip:
            self._chunks.append(data)

    def text(self):
        lines, previous = [], None
        for line in "".join(self._chunks).split("\n"):
            line = " ".join(line.split())
            if len(line) >= 2 and line != previous:
                lines.append(line)
                previous = line
        return "\n".join(lines)


def page_text(html):
    """(title, text) of an HTML page (pure)."""
    reader = _Text()
    try:
        reader.feed(html)
        reader.close()
    except Exception:
        pass  # a broken page: keep what was read
    text = reader.text()
    if reader.description and reader.description not in text[:2000]:
        text = " ".join(reader.description.split()) + "\n" + text
    return " ".join(unescape(reader.title).split())[:200], text[:MAX_TEXT]


def video_id(url):
    """The 11-character id of a YouTube link, or None."""
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    if host.endswith("youtu.be"):
        candidate = parts.path.strip("/").split("/")[0]
    elif parts.path.startswith(("/shorts/", "/embed/", "/live/", "/v/")):
        candidate = parts.path.split("/")[2]
    else:
        candidate = (parse_qs(parts.query).get("v") or [""])[0]
    return candidate if VIDEO_ID.fullmatch(candidate or "") else None


def _player(html):
    """The ytInitialPlayerResponse object of a watch page, or {}."""
    start = html.find("ytInitialPlayerResponse")
    start = html.find("{", start) if start >= 0 else -1
    if start < 0:
        return {}
    try:
        return json.JSONDecoder().raw_decode(html, start)[0]
    except ValueError:
        return {}


def subtitle_text(xml):
    """The spoken text of a YouTube subtitle file (timedtext XML, old or srv3) (pure)."""
    pieces = re.findall(r"<(?:text|p)\b[^>]*>(.*?)</(?:text|p)>", xml, re.DOTALL)
    lines = []
    for piece in pieces:
        line = " ".join(unescape(re.sub(r"<[^>]+>", " ", unescape(piece))).split())
        if line and (not lines or lines[-1] != line):
            lines.append(line)
    return " ".join(lines)


def _track(tracks):
    def rank(track):
        language = (track.get("languageCode") or "").lower()
        return (0 if language.startswith("id") else 1 if language.startswith("en") else 2,
                1 if track.get("kind") == "asr" else 0)
    usable = [track for track in tracks if isinstance(track, dict) and track.get("baseUrl")]
    return min(usable, key=rank) if usable else None


def _youtube(url, vid):
    watch = "https://www.youtube.com/watch?" + urlencode({"v": vid, "hl": "id"})
    _, _, data = _get(watch, {"Cookie": "CONSENT=YES+1"})
    player = _player(data.decode("utf-8", errors="replace"))
    details = player.get("videoDetails") or {}
    title = " ".join(str(details.get("title") or "").split())[:200]
    description = str(details.get("shortDescription") or "").strip()
    if not title:
        return _youtube_title(url, vid)
    tracks = (((player.get("captions") or {}).get("playerCaptionsTracklistRenderer") or {})
              .get("captionTracks") or [])
    chosen, spoken = _track(tracks), ""
    if chosen is not None:
        base = unescape(chosen["baseUrl"])
        if not base.startswith("https://"):
            base = urljoin("https://www.youtube.com", base)
        if is_youtube(urlsplit(base).hostname):
            try:
                spoken = subtitle_text(_decode(_get(base)[2], ""))
            except LinkError:
                spoken = ""
    text = "\n".join(part for part in (f"Keterangan video: {description}" if description else "",
                                       f"Ucapan dalam video: {spoken}" if spoken else "") if part)
    return Page(url, title, text[:MAX_TEXT] or title, "youtube", "" if spoken else NO_SUBTITLES)


def _youtube_title(url, vid):
    """The public title and channel (YouTube's oEmbed) when the watch page gives no details."""
    try:
        _, _, data = _get("https://www.youtube.com/oembed?" + urlencode(
            {"url": f"https://www.youtube.com/watch?v={vid}", "format": "json"}))
        found = json.loads(data.decode("utf-8", errors="replace"))
    except (LinkError, ValueError):
        raise LinkError("Video ini tidak bisa dibaca (mungkin pribadi, dibatasi umur, atau sudah dihapus).") from None
    title = " ".join(str(found.get("title") or "").split())[:200]
    if not title:
        raise LinkError("Video ini tidak bisa dibaca (mungkin pribadi, dibatasi umur, atau sudah dihapus).")
    channel = " ".join(str(found.get("author_name") or "").split())[:100]
    return Page(url, title, f"Judul video: {title}" + (f"\nKanal: {channel}" if channel else ""), "youtube",
                TITLE_ONLY)


def fetch(url):
    """The Page of a public link; LinkError with a message for the Owner otherwise."""
    why = refused(url)
    if why:
        raise LinkError(why)
    if is_youtube(urlsplit(url).hostname):
        vid = video_id(url)
        if vid is None:
            raise LinkError("Link YouTube ini bukan link satu video. Buka videonya, lalu salin link-nya.")
        return _youtube(url, vid)
    final, kind, data = _get(url)
    if "application/pdf" in kind or data[:5] == b"%PDF-":
        raise LinkError("Link ini berupa PDF: unduh berkasnya, lalu kirim lewat 📎 dengan keterangan simpan "
                        "pengetahuan.")
    if not any(name in kind for name in PAGE_KINDS):
        raise LinkError("Link ini bukan halaman yang bisa dibaca (mis. gambar, video, atau unduhan).")
    text = _decode(data, kind)
    if "text/plain" in kind:
        return Page(final, "", text[:MAX_TEXT])
    title, body = page_text(text)
    return Page(final, title, body)

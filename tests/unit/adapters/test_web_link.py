import json
import unittest
from unittest import mock

from core.adapters import web_link
from core.app.link_reader import LinkError

HTML = """<html><head><title>Judul Lama</title><meta property="og:title" content="Panduan Kardus Uji">
<meta name="description" content="Ringkas tentang kardus uji."><script>var rahasia = 1;</script>
<style>.x{}</style></head><body><nav>Menu Beranda</nav><h1>Panduan</h1><p>Kardus uji memakai K150.</p>
<p>Kardus uji memakai K150.</p><footer>Hak cipta</footer><p>Baris &amp; tanda.</p></body></html>"""


class PageTextTests(unittest.TestCase):
    def test_readable_text_only(self):
        title, text = web_link.page_text(HTML)
        self.assertEqual(title, "Panduan Kardus Uji")
        self.assertEqual(text, "Ringkas tentang kardus uji.\nPanduan\nKardus uji memakai K150.\nBaris & tanda.")
        for hidden in ("rahasia", "Menu Beranda", "Hak cipta"):
            self.assertNotIn(hidden, text)

    def test_video_ids(self):
        self.assertEqual(web_link.video_id("https://youtu.be/abcdefghijk?t=3"), "abcdefghijk")
        self.assertEqual(web_link.video_id("https://www.youtube.com/watch?v=abcdefghijk&list=x"), "abcdefghijk")
        self.assertEqual(web_link.video_id("https://youtube.com/shorts/abcdefghijk"), "abcdefghijk")
        self.assertIsNone(web_link.video_id("https://www.youtube.com/@kanaluji"))

    def test_subtitles(self):
        xml = ('<transcript><text start="0" dur="1">Halo &amp;amp; selamat</text>'
               '<text start="1" dur="1">Halo &amp;amp; selamat</text><text start="2">datang</text></transcript>')
        self.assertEqual(web_link.subtitle_text(xml), "Halo & selamat datang")
        self.assertEqual(web_link.subtitle_text('<timedtext><body><p t="0"><s>Satu</s> <s>dua</s></p></body>'),
                         "Satu dua")

    def test_player_response(self):
        player = {"videoDetails": {"title": "Video Uji"}}
        html = "x var ytInitialPlayerResponse = " + json.dumps(player) + ";var other = {};"
        self.assertEqual(web_link._player(html), player)
        self.assertEqual(web_link._player("tanpa data"), {})


class AddressTests(unittest.TestCase):
    def test_every_address_must_be_public(self):
        public = [(2, 1, 6, "", ("93.184.216.34", 0))]
        inside = public + [(2, 1, 6, "", ("10.0.0.5", 0))]
        with mock.patch("socket.getaddrinfo", return_value=public):
            self.assertEqual(web_link._public_address("contoh.com"), "93.184.216.34")
        for found in (inside, [(10, 1, 6, "", ("::1", 0, 0, 0))], [(2, 1, 6, "", ("169.254.169.254", 0))]):
            with mock.patch("socket.getaddrinfo", return_value=found):
                with self.assertRaises(LinkError):
                    web_link._public_address("contoh.com")
        with mock.patch("socket.getaddrinfo", side_effect=OSError):
            with self.assertRaises(LinkError):
                web_link._public_address("tidak-ada.contoh")

    def test_redirect_to_a_private_link_is_refused(self):
        class Response:
            status = 302

            def getheader(self, name, default=None):
                return "https://drive.google.com/file/d/1" if name == "Location" else default

        class Connection:
            def __init__(self, *args, **kwargs):
                pass

            def request(self, *args, **kwargs):
                pass

            def getresponse(self):
                return Response()

            def close(self):
                pass

        with mock.patch.object(web_link, "_public_address", return_value="93.184.216.34"), \
                mock.patch.object(web_link, "_Pinned", Connection):
            with self.assertRaises(LinkError) as raised:
                web_link._get("https://contoh.com/pindah")
        self.assertIn("pribadi", str(raised.exception))

    def test_pdf_and_youtube_channel_links(self):
        with mock.patch.object(web_link, "_get", return_value=("https://contoh.com/a.pdf", "application/pdf",
                                                                b"%PDF-1.4")):
            with self.assertRaises(LinkError) as raised:
                web_link.fetch("https://contoh.com/a.pdf")
        self.assertIn("PDF", str(raised.exception))
        with self.assertRaises(LinkError):
            web_link.fetch("https://www.youtube.com/@kanaluji")

    def test_youtube_asking_for_a_sign_in_keeps_the_public_title(self):
        page = b"<script>var ytInitialPlayerResponse = {\"playabilityStatus\": {\"status\": \"LOGIN_REQUIRED\"}};"
        oembed = json.dumps({"title": "Video Uji", "author_name": "Kanal Uji"}).encode()
        answers = iter([("https://www.youtube.com/watch", "text/html", page),
                        ("https://www.youtube.com/oembed", "application/json", oembed)])
        with mock.patch.object(web_link, "_get", side_effect=lambda *a, **k: next(answers)):
            found = web_link.fetch("https://youtu.be/abcdefghijk")
        self.assertEqual((found.title, found.text), ("Video Uji", "Judul video: Video Uji\nKanal: Kanal Uji"))
        self.assertEqual(found.note, web_link.TITLE_ONLY)

    def test_youtube_without_subtitles(self):
        player = {"videoDetails": {"title": "Video Uji", "shortDescription": "Cara melipat kardus uji."}}
        page = ("<script>var ytInitialPlayerResponse = " + json.dumps(player) + ";</script>").encode()
        with mock.patch.object(web_link, "_get", return_value=("https://www.youtube.com/watch", "text/html", page)):
            found = web_link.fetch("https://youtu.be/abcdefghijk")
        self.assertEqual((found.kind, found.title), ("youtube", "Video Uji"))
        self.assertEqual(found.text, "Keterangan video: Cara melipat kardus uji.")
        self.assertEqual(found.note, web_link.NO_SUBTITLES)


if __name__ == "__main__":
    unittest.main()

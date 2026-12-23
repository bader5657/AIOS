import asyncio
import unittest
from types import SimpleNamespace
from unittest import mock

from core.adapters.telegram import product_images as adapter


class DraftPhotoTests(unittest.TestCase):
    """KT4-d: a photo captioned `gambar D-3` reaches the maker with its bytes (Codex P1 on PR 595)."""

    def test_the_photo_is_downloaded_for_a_draft(self):
        seen = []

        class Maker:
            def handle(self, actor, text, photo=None):
                seen.append((text, photo))
                return []

        class File:
            async def download_as_bytearray(self):
                return bytearray(b"foto")

        class Picture:
            file_size = 10

            async def get_file(self):
                return File()

        async def reply_text(*args, **kwargs):
            return None

        message = SimpleNamespace(caption="gambar D-3", text=None, reply_text=reply_text,
                                  get_bot=lambda: SimpleNamespace(), forward_origin=None, sender_chat=None,
                                  via_bot=None)
        update = SimpleNamespace(message=message, effective_user=SimpleNamespace(id=1, is_bot=False),
                                 effective_chat=SimpleNamespace(id=1, type="private"))
        with mock.patch.object(adapter, "_picture", lambda found: Picture()), \
                mock.patch.object(adapter, "_send_all", mock.AsyncMock()):
            self.assertTrue(asyncio.run(adapter.handle_product_images(update, Maker())))
        self.assertEqual(seen, [("gambar D-3", b"foto")])

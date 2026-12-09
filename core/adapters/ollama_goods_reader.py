"""Read a delivery-note photo with a vision model on the local Ollama server.

Opt-in: only built when AIOS_GOODS_RECEIPT_PHOTO_ENABLED=1. The photo never
leaves the machine: Ollama must listen on a loopback or private address. The
answer is a JSON reading that the application turns into the typed form for
the Owner to check.
"""
import base64
import io
import ipaddress
import json
import threading
from urllib.parse import urlsplit

import httpx
from PIL import Image, ImageOps

from core.app.goods_receipt_photo import MAX_PHOTO_BYTES, READING_INSTRUCTIONS, READING_SCHEMA

DEFAULT_URL = "http://127.0.0.1:11434"
DEFAULT_MODEL = "qwen2.5vl:7b"
# On 4 CPU cores a cold start plus reading takes about two minutes.
TIMEOUT_SECONDS = 600.0
# Telegram photos are at most 1280 px; images sent as files can be 4000 px,
# which a CPU reads many times slower and which overflows the context window.
MAX_SIDE = 1600
MAX_PIXELS = 50_000_000


class ReadingFailed(Exception):
    """Ollama answered without a complete reading."""


def _local_base_url(url):
    try:
        parsed = urlsplit(url)
        port = parsed.port
    except ValueError as error:
        raise ValueError("Ollama URL is malformed") from error
    if (parsed.scheme != "http" or not parsed.hostname or port is None
            or parsed.username is not None or parsed.password is not None
            or parsed.query or parsed.fragment or parsed.path not in ("", "/")):
        raise ValueError("Ollama URL must look like http://127.0.0.1:11434")
    if parsed.hostname != "localhost":
        try:
            address = ipaddress.ip_address(parsed.hostname)
        except ValueError as error:
            raise ValueError("Ollama URL host must be local or private") from error
        if not (address.is_private or address.is_loopback) or address.is_unspecified:
            raise ValueError("Ollama URL host must be local or private")
    return url.rstrip("/")


def _fit(image):
    """Upright, at most MAX_SIDE pixels on the long side, as JPEG bytes."""
    try:
        with Image.open(io.BytesIO(image)) as picture:
            if picture.width * picture.height > MAX_PIXELS:
                raise ValueError("image too large")
            picture = ImageOps.exif_transpose(picture).convert("RGB")
            picture.thumbnail((MAX_SIDE, MAX_SIDE))
            output = io.BytesIO()
            picture.save(output, format="JPEG", quality=90)
            return output.getvalue()
    except (OSError, Image.DecompressionBombError) as error:
        raise ValueError("not a readable image") from error


class OllamaDeliveryNoteReader:
    def __init__(self, base_url=None, model=None, client=None):
        self._url = _local_base_url(base_url or DEFAULT_URL) + "/api/chat"
        self._model = model or DEFAULT_MODEL
        self._client = client or httpx.Client(timeout=TIMEOUT_SECONDS, trust_env=False)
        # One reading at a time: parallel requests on CPU would all run slower.
        self._lock = threading.Lock()

    def read(self, image, instructions=READING_INSTRUCTIONS, schema=READING_SCHEMA, request=None):
        """A reading dict; instructions / schema for another paper (a PO, rencana 8b)."""
        if type(image) is not bytes or not image or len(image) > MAX_PHOTO_BYTES:
            raise ValueError("photo missing or too large")
        body = {
            "model": self._model,
            "stream": False,
            "format": schema,
            "options": {"temperature": 0, "num_ctx": 8192},
            "messages": [{
                "role": "user",
                "content": instructions,
                "images": [base64.standard_b64encode(_fit(image)).decode("ascii")],
            }],
        }
        with self._lock:
            response = self._client.post(self._url, json=body)
        response.raise_for_status()
        answer = response.json()
        if answer.get("done") is not True or answer.get("done_reason") not in (None, "stop"):
            raise ReadingFailed(str(answer.get("done_reason")))
        content = (answer.get("message") or {}).get("content")
        if type(content) is not str:
            raise ReadingFailed("no content")
        return json.loads(content)

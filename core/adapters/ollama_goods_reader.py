"""Read a delivery-note photo with a vision model on the local Ollama server.

Opt-in: only built when AIOS_GOODS_RECEIPT_PHOTO_ENABLED=1. The photo never
leaves the machine: Ollama must listen on a loopback or private address. The
answer is a JSON reading that the application turns into the typed form for
the Owner to check.
"""
import base64
import ipaddress
import json
import threading
from urllib.parse import urlsplit

import httpx

from core.app.goods_receipt_photo import MAX_PHOTO_BYTES, READING_INSTRUCTIONS, READING_SCHEMA

DEFAULT_URL = "http://127.0.0.1:11434"
DEFAULT_MODEL = "qwen2.5vl:7b"
# On 4 CPU cores a cold start plus reading takes about two minutes.
TIMEOUT_SECONDS = 600.0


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


class OllamaDeliveryNoteReader:
    def __init__(self, base_url=None, model=None, client=None):
        self._url = _local_base_url(base_url or DEFAULT_URL) + "/api/chat"
        self._model = model or DEFAULT_MODEL
        self._client = client or httpx.Client(timeout=TIMEOUT_SECONDS, trust_env=False)
        # One reading at a time: parallel requests on CPU would all run slower.
        self._lock = threading.Lock()

    def read(self, image):
        if type(image) is not bytes or not image or len(image) > MAX_PHOTO_BYTES:
            raise ValueError("photo missing or too large")
        body = {
            "model": self._model,
            "stream": False,
            "format": READING_SCHEMA,
            "options": {"temperature": 0, "num_ctx": 8192},
            "messages": [{
                "role": "user",
                "content": READING_INSTRUCTIONS,
                "images": [base64.standard_b64encode(image).decode("ascii")],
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

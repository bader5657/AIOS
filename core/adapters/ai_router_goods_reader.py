"""Read a delivery-note photo quickly through Hostinger AI Router (Claude).

Opt-in: used only when AIOS_GOODS_RECEIPT_PHOTO_ENABLED=1 and
AIOS_AI_ROUTER_API_KEY is set. The photo leaves the server (to Hostinger and
Anthropic). Cost control: one cheap model, one attempt per photo (no retry),
a short answer limit and a daily cap. Any failure, including exhausted
credit, returns None so the caller falls back to the local Ollama reader;
the next photo tries the router again, so a refilled credit takes effect
without a restart.
"""
from datetime import datetime, timedelta, timezone
import base64
import json
import threading

import httpx

from core.adapters.ollama_goods_reader import _fit
from core.app.goods_receipt_photo import MAX_PHOTO_BYTES, READING_INSTRUCTIONS, READING_SCHEMA

DEFAULT_URL = "https://router.hostinger.com/v1/messages"
DEFAULT_MODEL = "claude-haiku-5.5"
DEFAULT_DAILY_LIMIT = 30
MAX_TOKENS = 3000  # A 20-line note needs about 1,500 output tokens.
TIMEOUT_SECONDS = 90.0
WIB = timezone(timedelta(hours=7))

def _answer_rules(schema):
    return ("Answer with one JSON object only, no other text, matching this JSON schema: "
            + json.dumps(schema, separators=(",", ":")))


class RouterUnavailable(Exception):
    """The router did not give a usable reading; `status` is the HTTP code or None."""

    def __init__(self, reason, status=None):
        super().__init__(reason)
        self.status = status


def _json_object(text):
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        raise RouterUnavailable("no JSON in answer")
    try:
        value = json.loads(text[start:end + 1])
    except ValueError as error:
        raise RouterUnavailable("answer is not JSON") from error
    if type(value) is not dict:
        raise RouterUnavailable("answer is not an object")
    return value


class AiRouterDeliveryNoteReader:
    name = "AI Router"
    topup = "hPanel"

    def __init__(self, api_key, model=None, daily_limit=None, url=DEFAULT_URL, client=None, today=None):
        if not api_key:
            raise ValueError("AI Router API key is required")
        self._key = api_key
        self._model = model or DEFAULT_MODEL
        self._limit = DEFAULT_DAILY_LIMIT if daily_limit is None else daily_limit
        self._url = url
        self._client = client or httpx.Client(timeout=TIMEOUT_SECONDS)
        self._today = today or (lambda: datetime.now(WIB).date())
        self._lock = threading.Lock()
        self._day, self._used = None, 0

    @property
    def daily_limit(self):
        return self._limit

    def _take_slot(self):
        """Count an attempt against today's cap; False once the cap is reached."""
        with self._lock:
            day = self._today()
            if day != self._day:
                self._day, self._used = day, 0
            if self._used >= self._limit:
                return False
            self._used += 1
            return True

    def read(self, image, instructions=READING_INSTRUCTIONS, schema=READING_SCHEMA,
             request="Read this delivery note."):
        """A reading dict; raises RouterUnavailable on any failure or when capped.

        instructions / schema / request: another paper (a PO, rencana 8b).
        """
        if type(image) is not bytes or not image or len(image) > MAX_PHOTO_BYTES:
            raise ValueError("photo missing or too large")
        picture = _fit(image)
        if not self._take_slot():
            raise RouterUnavailable("daily limit reached", status="limit")
        body = {
            "model": self._model,
            "max_tokens": MAX_TOKENS,
            "system": instructions + " " + _answer_rules(schema),
            "messages": [{
                "role": "user",
                "content": [
                    {"type": "image", "source": {
                        "type": "base64", "media_type": "image/jpeg",
                        "data": base64.standard_b64encode(picture).decode("ascii"),
                    }},
                    {"type": "text", "text": request},
                ],
            }],
        }
        headers = {"x-api-key": self._key, "anthropic-version": "2023-06-01"}
        try:
            response = self._client.post(self._url, json=body, headers=headers)
        except httpx.HTTPError as error:
            raise RouterUnavailable(type(error).__name__) from None
        if response.status_code != 200:
            raise RouterUnavailable("HTTP error", status=response.status_code)
        try:
            answer = response.json()
        except ValueError:
            raise RouterUnavailable("answer is not JSON") from None
        if type(answer) is not dict or answer.get("stop_reason") != "end_turn":
            raise RouterUnavailable("incomplete answer")
        text = "".join(block.get("text", "") for block in answer.get("content") or ()
                       if type(block) is dict and block.get("type") == "text")
        return _json_object(text)

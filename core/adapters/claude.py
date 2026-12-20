"""Claude through the Anthropic API: the Otak model, the photo reader and the content writer.

Opt-in: only built when AIOS_ANTHROPIC_API_KEY is set. Unlike the local AI,
the sentence or the photo leaves the server (to Anthropic); nothing from the
database is sent. Cost control: one cheap model, at most one retry, short
answer limits and a daily cap on photos. Any failure raises, so the caller
falls back to the local Ollama model; the next request tries Claude again,
so a refilled credit takes effect without a restart.
"""
from datetime import datetime, timedelta, timezone
import base64
import json
import threading

import anthropic

from core.adapters.ollama_goods_reader import _fit
from core.app.goods_receipt_photo import MAX_PHOTO_BYTES, READING_INSTRUCTIONS, READING_SCHEMA

DEFAULT_MODEL = "claude-haiku-5-5"
DEFAULT_DAILY_LIMIT = 30
WIB = timezone(timedelta(hours=7))
# Otak: a short command; thinking tokens count toward the limit too.
BRAIN_MAX_TOKENS = 2000
BRAIN_TIMEOUT_SECONDS = 30.0
# A 20-line note needs about 1,500 answer tokens.
PHOTO_MAX_TOKENS = 8000
PHOTO_TIMEOUT_SECONDS = 120.0
# Pembuat Konten (docs/business/pembuat_konten.md): Owner "yang terbaik saja", so the best model, with a
# daily cap. AIOS_CONTENT_MODEL may name another one.
CONTENT_MODEL = "claude-opus-5-5"
CONTENT_DAILY_LIMIT = 40
CONTENT_MAX_TOKENS = 16000
CONTENT_TIMEOUT_SECONDS = 180.0


class ClaudeUnavailable(Exception):
    """No usable answer; `status` is the HTTP code, "limit", or None."""

    def __init__(self, reason, status=None):
        super().__init__(reason)
        self.status = status


def _client(api_key, timeout):
    if not api_key:
        raise ValueError("Anthropic API key is required")
    return anthropic.Anthropic(api_key=api_key, timeout=timeout, max_retries=1)


def _text(client, **request):
    """The answer text of one complete reply; ClaudeUnavailable otherwise."""
    try:
        reply = client.messages.create(**request)
    except anthropic.APIStatusError as error:
        raise ClaudeUnavailable("HTTP error", status=error.status_code) from None
    except anthropic.APIError as error:  # Connection problems and timeouts.
        raise ClaudeUnavailable(type(error).__name__) from None
    if reply.stop_reason != "end_turn":
        raise ClaudeUnavailable(f"incomplete answer ({reply.stop_reason})")
    return "".join(block.text for block in reply.content if block.type == "text")


def _json_object(text):
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        raise ClaudeUnavailable("no JSON in answer")
    try:
        value = json.loads(text[start:end + 1])
    except ValueError:
        raise ClaudeUnavailable("answer is not JSON") from None
    if type(value) is not dict:
        raise ClaudeUnavailable("answer is not an object")
    return value


def _strict(schema):
    """The schema with additionalProperties false on every object (structured outputs need it)."""
    if type(schema) is dict:
        fixed = {key: _strict(value) for key, value in schema.items()}
        if fixed.get("type") == "object":
            fixed["additionalProperties"] = False
        return fixed
    if type(schema) is list:
        return [_strict(value) for value in schema]
    return schema


class ClaudeAdminBrainModel:
    """Same `answer` as the local model: instructions + sentence -> JSON dict."""

    name = "Claude"

    def __init__(self, api_key, model=None, client=None):
        self._model = model or DEFAULT_MODEL
        self._client = client or _client(api_key, BRAIN_TIMEOUT_SECONDS)

    def answer(self, instructions, sentence, schema):
        text = _text(
            self._client,
            model=self._model,
            max_tokens=BRAIN_MAX_TOKENS,
            # Picking one command from a list: little thinking needed.
            output_config={"effort": "low", "format": {"type": "json_schema", "schema": _strict(schema)}},
            system=instructions,
            messages=[{"role": "user", "content": sentence}],
        )
        return _json_object(text)


class ClaudeDeliveryNoteReader:
    """Same `read` as the AI Router reader: photo -> reading dict, or ClaudeUnavailable."""

    name = "Claude"
    topup = "Claude Console (platform.claude.com)"

    def __init__(self, api_key, model=None, daily_limit=None, client=None, today=None):
        self._model = model or DEFAULT_MODEL
        self._limit = DEFAULT_DAILY_LIMIT if daily_limit is None else daily_limit
        self._client = client or _client(api_key, PHOTO_TIMEOUT_SECONDS)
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
        """instructions / schema / request: another paper (a PO, a sales note)."""
        if type(image) is not bytes or not image or len(image) > MAX_PHOTO_BYTES:
            raise ValueError("photo missing or too large")
        picture = _fit(image)
        if not self._take_slot():
            raise ClaudeUnavailable("daily limit reached", status="limit")
        # The papers' schemas use checks that structured outputs do not take,
        # so the schema goes in the instructions and the caller checks the answer.
        text = _text(
            self._client,
            model=self._model,
            max_tokens=PHOTO_MAX_TOKENS,
            output_config={"effort": "medium"},
            system=(instructions + " Answer with one JSON object only, no other text, matching this JSON schema: "
                    + json.dumps(schema, separators=(",", ":"))),
            messages=[{
                "role": "user",
                "content": [
                    {"type": "image", "source": {
                        "type": "base64", "media_type": "image/jpeg",
                        "data": base64.standard_b64encode(picture).decode("ascii"),
                    }},
                    {"type": "text", "text": request},
                ],
            }],
        )
        return _json_object(text)


class ClaudeContentModel:
    """Same `answer` as the local model, for Pembuat Konten: product facts (never a price) -> drafts.

    A refusal, a cut answer, an error or the daily cap raises ClaudeUnavailable, so the local AI writes."""

    name = "Claude"

    def __init__(self, api_key, model=None, daily_limit=None, client=None, today=None):
        self._model = model or CONTENT_MODEL
        self._limit = CONTENT_DAILY_LIMIT if daily_limit is None else daily_limit
        self._client = client or _client(api_key, CONTENT_TIMEOUT_SECONDS)
        self._today = today or (lambda: datetime.now(WIB).date())
        self._lock = threading.Lock()
        self._day, self._used = None, 0

    def _take_slot(self):
        with self._lock:
            day = self._today()
            if day != self._day:
                self._day, self._used = day, 0
            if self._used >= self._limit:
                return False
            self._used += 1
            return True

    def answer(self, instructions, sentence, schema):
        if not self._take_slot():
            raise ClaudeUnavailable("daily limit reached", status="limit")
        text = _text(
            self._client,
            model=self._model,
            max_tokens=CONTENT_MAX_TOKENS,
            output_config={"effort": "medium", "format": {"type": "json_schema", "schema": _strict(schema)}},
            system=instructions,
            messages=[{"role": "user", "content": sentence}],
        )
        return _json_object(text)

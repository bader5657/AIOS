"""Read a delivery-note photo with Claude (Anthropic Messages API).

Opt-in: only built when AIOS_GOODS_RECEIPT_PHOTO_ENABLED=1 and an API key is
configured. The photo goes to Anthropic; the answer is a JSON reading that the
application turns into the typed form for the Owner to check.
"""
import base64
import json

from core.app.goods_receipt_photo import MAX_PHOTO_BYTES, READING_INSTRUCTIONS, READING_SCHEMA

DEFAULT_MODEL = "claude-opus-5-5"
_FALLBACK_BETA = "server-side-fallback-2026-07-01"


class ReadingRefused(Exception):
    """The model declined or stopped before a complete reading."""


class AnthropicDeliveryNoteReader:
    def __init__(self, api_key, model=DEFAULT_MODEL, client=None):
        if client is None:
            if not api_key:
                raise ValueError("explicit Anthropic API key is required")
            import anthropic
            client = anthropic.Anthropic(api_key=api_key, timeout=120.0, max_retries=2)
        self._client = client
        self._model = model or DEFAULT_MODEL

    def read(self, image, media_type="image/jpeg"):
        if type(image) is not bytes or not image or len(image) > MAX_PHOTO_BYTES:
            raise ValueError("photo missing or too large")
        response = self._client.beta.messages.create(
            model=self._model,
            max_tokens=16000,
            betas=[_FALLBACK_BETA],
            # On a policy decline the API retries on a suitable fallback model.
            fallbacks="default",
            output_config={
                "effort": "medium",
                "format": {"type": "json_schema", "schema": READING_SCHEMA},
            },
            system=READING_INSTRUCTIONS,
            messages=[{
                "role": "user",
                "content": [
                    {"type": "image", "source": {
                        "type": "base64", "media_type": media_type,
                        "data": base64.standard_b64encode(image).decode("ascii"),
                    }},
                    {"type": "text", "text": "Read this delivery note."},
                ],
            }],
        )
        if response.stop_reason != "end_turn":
            raise ReadingRefused(response.stop_reason)
        text = next((block.text for block in response.content if block.type == "text"), None)
        if text is None:
            raise ReadingRefused("no text")
        return json.loads(text)

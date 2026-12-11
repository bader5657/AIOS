"""The Otak Admin usaha model (rencana O1) on the local Ollama server.

Opt-in: only built when AIOS_BRAIN_ENABLED=1. The sentence never leaves the
machine: Ollama must listen on a loopback or private address (the same
container as the photo reader). The answer is JSON with one command that the
application checks before anything runs.
"""
import json
import re

import httpx

from core.adapters.ollama_goods_reader import DEFAULT_URL, ReadingFailed, _local_base_url

DEFAULT_MODEL = "qwen3.5:4b"
# A cold start of a 4B model on CPU, reading the list of commands, then a
# short answer. 180 s was too short on the server (2026-12-11: the first
# sentence after a start gave up at 3 minutes, the next took about 1 minute);
# the same wait as the photo reader.
TIMEOUT_SECONDS = 600.0
# Measured on the server 2026-12-11: loading the model took 1.5 minutes, an
# answer once loaded under 2 seconds. Keep it loaded an hour after each
# sentence (about 4 GB of RAM); Ollama still frees it for the photo reader.
DEFAULT_KEEP_ALIVE = "60m"
_KEEP_ALIVE = re.compile(r"[0-9]{1,4}[smh]")


class OllamaAdminBrainModel:
    def __init__(self, base_url=None, model=None, client=None, keep_alive=None):
        self._url = _local_base_url(base_url or DEFAULT_URL) + "/api/chat"
        self._model = model or DEFAULT_MODEL
        if keep_alive and not _KEEP_ALIVE.fullmatch(keep_alive):
            raise ValueError("AIOS_BRAIN_KEEP_ALIVE must look like 60m")
        self._keep_alive = keep_alive or DEFAULT_KEEP_ALIVE
        self._client = client or httpx.Client(timeout=TIMEOUT_SECONDS, trust_env=False)

    def answer(self, instructions, sentence, schema):
        """The model's JSON answer as a dict."""
        body = {
            "model": self._model,
            "stream": False,
            "think": False,
            "keep_alive": self._keep_alive,
            "format": schema,
            "options": {"temperature": 0, "num_ctx": 4096},
            "messages": [{"role": "system", "content": instructions},
                         {"role": "user", "content": sentence}],
        }
        response = self._client.post(self._url, json=body)
        response.raise_for_status()
        answer = response.json()
        if answer.get("done") is not True or answer.get("done_reason") not in (None, "stop"):
            raise ReadingFailed(str(answer.get("done_reason")))
        content = (answer.get("message") or {}).get("content")
        if type(content) is not str:
            raise ReadingFailed("no content")
        return json.loads(content)

"""KT4: Buffer (a third-party scheduler with official access to Instagram, Facebook and TikTok) through its
GraphQL API, for one content draft at a time.

Opt-in: only built when AIOS_BUFFER_API_KEY is set (a personal key from Buffer's settings, typed by the Owner on
the server). Only the draft's text (already without prices, phones or accounts) and its picture leave the
server. The post goes into the channel's Buffer queue, so it is published at the times set in Buffer.
"""
import base64
import json

import httpx

API = "https://api.buffer.com"
UPLOADS = "https://uploads.buffer.com/uploads"
TIMEOUT_SECONDS = 60.0
# Per network (Buffer's "Post requirements by network").
LIMITS = {"instagram": 2200, "facebook": 5000, "tiktok": 2200}
NEEDS_PICTURE = {"instagram", "tiktok"}
METADATA = {"instagram": {"instagram": {"type": "post", "shouldShareToFeed": True}},
            "facebook": {"facebook": {"type": "post"}}}

ORGANIZATIONS = "query { account { organizations { id name } } }"
# As in Buffer's own examples: values written into the query (json-quoted strings, bare enums).
CHANNELS = "query {{ channels(input: {{ organizationId: {org} }}) {{ id name service }} }}"
CREATE = ("mutation {{ createPost(input: {entry}) {{ "
          "... on PostActionSuccess {{ post {{ id }} }} ... on MutationError {{ message }} }} }}")
ENUMS = {"schedulingType", "mode", "type"}


def literal(value, key=None):
    """A Python value as a GraphQL input literal; the values of `schedulingType`, `mode` and `type` are enums."""
    if isinstance(value, dict):
        return "{ " + ", ".join(f"{name}: {literal(item, name)}" for name, item in value.items()) + " }"
    if isinstance(value, list):
        return "[" + ", ".join(literal(item) for item in value) + "]"
    if isinstance(value, bool):
        return "true" if value else "false"
    if key in ENUMS:
        return str(value)
    return json.dumps(str(value), ensure_ascii=False)


class BufferUnavailable(Exception):
    """Buffer did not take the post; the message is safe to show (no key, no draft text)."""
    shown = True


def _metadata(pairs):
    return ",".join(f"{key} {base64.b64encode(value.encode()).decode()}" for key, value in pairs)


class BufferPublisher:
    def __init__(self, api_key, client=None):
        if not api_key:
            raise ValueError("Buffer API key is required")
        self._key = api_key
        self._client = client or httpx.Client(timeout=TIMEOUT_SECONDS)

    def _headers(self, extra=()):
        return {"Authorization": f"Bearer {self._key}", **dict(extra)}

    def _graphql(self, query):
        try:
            response = self._client.post(API, json={"query": query},
                                         headers=self._headers())
        except httpx.HTTPError as error:
            raise BufferUnavailable(f"tidak tersambung ({type(error).__name__})") from None
        if response.status_code == 429:
            raise BufferUnavailable("batas permintaan Buffer tercapai, coba lagi nanti")
        if response.status_code in (401, 403):
            raise BufferUnavailable("kunci Buffer ditolak")
        try:
            body = response.json()
        except ValueError:
            raise BufferUnavailable(f"jawaban Buffer tidak terbaca (HTTP {response.status_code})") from None
        if body.get("errors"):
            code = ((body["errors"][0] or {}).get("extensions") or {}).get("code") or "galat"
            raise BufferUnavailable(f"Buffer menolak ({code})")
        return body.get("data") or {}

    def channels(self, service):
        """(organization id, [(channel id, name)]) for one network."""
        organizations = (self._graphql(ORGANIZATIONS).get("account") or {}).get("organizations") or []
        if not organizations:
            raise BufferUnavailable("akun Buffer belum punya organisasi")
        org = organizations[0]["id"]
        found = self._graphql(CHANNELS.format(org=literal(org))).get("channels") or []
        return org, [(row["id"], row.get("name") or service) for row in found if row.get("service") == service]

    def _upload(self, org, picture, filename):
        try:
            response = self._client.post(UPLOADS, content=picture, headers=self._headers((
                ("Tus-Resumable", "1.0.0"), ("Content-Type", "application/offset+octet-stream"),
                ("Upload-Length", str(len(picture))),
                ("Upload-Metadata", _metadata((("filename", filename), ("organizationId", org)))))))
        except httpx.HTTPError as error:
            raise BufferUnavailable(f"gambar gagal dikirim ({type(error).__name__})") from None
        try:
            asset = response.json()
        except ValueError:
            asset = {}
        if response.status_code not in (200, 201) or not asset.get("id"):
            raise BufferUnavailable(f"gambar ditolak Buffer (HTTP {response.status_code})")
        return asset["id"]

    def post(self, service, text, picture=None, filename="gambar.jpg"):
        """Puts the text (and picture) in the queue of every connected channel of that network; their names."""
        if service not in LIMITS:
            raise BufferUnavailable("jaringan ini belum bisa lewat Buffer")
        org, channels = self.channels(service)
        if not channels:
            raise BufferUnavailable(f"belum ada akun {service} yang tersambung di Buffer")
        if picture is None and service in NEEDS_PICTURE:
            raise BufferUnavailable("perlu gambar")
        asset = self._upload(org, picture, filename) if picture is not None else None
        posted = []
        for channel_id, name in channels:
            entry = {"text": text[:LIMITS[service]], "channelId": channel_id, "schedulingType": "automatic",
                     "mode": "addToQueue"}
            if asset:
                entry["assets"] = [{"image": {"id": asset}}]
            if service in METADATA:
                entry["metadata"] = METADATA[service]
            answer = self._graphql(CREATE.format(entry=literal(entry))).get("createPost") or {}
            if not answer.get("post"):
                raise BufferUnavailable(f"Buffer menolak: {str(answer.get('message') or 'tanpa alasan')[:200]}")
            posted.append(name)
        return posted


def configured(environ):
    """The publisher when AIOS_BUFFER_API_KEY is set, else None."""
    key = environ.get("AIOS_BUFFER_API_KEY")
    return BufferPublisher(key) if key else None

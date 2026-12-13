"""Wellknown discovery: which MCP servers, agents and skills already exist for a need.

`WellknownClient.search` sends one query to the index and returns a `Discovery`. Its `status` is never a guess:

* `ok`             the index answered; `candidates` may still be empty (it knows of nothing).
* `not_configured` no search URL is set, so nothing was asked.
* `refused`        the query looked like it held a secret, so it was not sent (`note` names the pattern, never the text).
* `unavailable`    the index did not answer. That says nothing about whether a listing exists.
* `bad_reply`      the index answered with something that is not a list of listings.

Everything a listing says comes from a third party, so it is cleaned (`textsafety.sanitize`), capped, and its URL is kept only when it is
HTTPS. Nothing here runs a listing, connects to the server it names or installs anything.

VERIFY AGAINST THE WELLKNOWN DOCUMENTATION before the demo: the request body (`_body`), the auth header (`_headers`) and the reply keys
(`_ITEM_KEYS`, `_field`) follow the Agentic Resource Discovery (ARD) search shape, and each is one small function so that a difference is a
one-line change. `tests/test_partners_wellknown.py` shows the shape the parser accepts.
"""

from __future__ import annotations

import urllib.parse
from dataclasses import dataclass, field
from typing import Any, Literal

from toolforge.config import Settings
from toolforge.partners.http import (
    HttpReply,
    JsonTransport,
    PartnerUnavailable,
    UrllibJsonTransport,
    url_is_allowed,
)
from toolforge.textsafety import sanitize
from toolforge.verify import secretscan

Status = Literal["ok", "not_configured", "refused", "unavailable", "bad_reply"]
MAX_CANDIDATES = 10
MAX_QUERY = 300
_ITEM_KEYS = ("results", "entries", "items", "data", "hits")
_KINDS = (
    ("mcp-server", "mcp_server"),
    ("a2a-agent", "a2a_agent"),
    ("agent-card", "a2a_agent"),
    ("skill", "skill"),
    ("openapi", "api"),
)


@dataclass(frozen=True)
class Candidate:
    """One third-party listing, as text. It is never run."""

    id: str
    name: str
    kind: str  # mcp_server | a2a_agent | skill | api | other
    description: str
    url: str | None
    score: float | None

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "kind": self.kind,
            "description": self.description,
            "url": self.url,
            "score": self.score,
        }


@dataclass(frozen=True)
class Discovery:
    status: Status
    candidates: list[Candidate] = field(default_factory=list)
    note: str | None = None


def _field(item: dict[str, Any], *names: str) -> Any:
    for name in names:
        value = item.get(name)
        if value not in (None, ""):
            return value
    return None


def _kind(media_type: Any) -> str:
    text = str(media_type or "").lower()
    for needle, kind in _KINDS:
        if needle in text:
            return kind
    return "other"


def _https_only(value: Any) -> str | None:
    text = sanitize(value, max_chars=300) if isinstance(value, str) else ""
    return text if urllib.parse.urlsplit(text).scheme == "https" else None


def _score(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return round(float(value), 3)


def parse_candidates(payload: Any, limit: int) -> list[Candidate] | None:
    """The listings in a reply, or None when the reply is not a list of listings."""
    items: Any = payload
    if isinstance(payload, dict):
        items = next((payload[k] for k in _ITEM_KEYS if isinstance(payload.get(k), list)), None)
    if not isinstance(items, list):
        return None
    found: list[Candidate] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        name = _field(item, "displayName", "display_name", "name", "title")
        identifier = _field(item, "identifier", "id", "urn") or name
        if not name or not identifier:
            continue
        found.append(
            Candidate(
                id=sanitize(identifier, max_chars=160),
                name=sanitize(name, max_chars=100),
                kind=_kind(_field(item, "type", "mediaType", "media_type", "kind")),
                description=sanitize(_field(item, "description", "summary") or "", max_chars=240),
                url=_https_only(_field(item, "url", "href", "endpoint")),
                score=_score(item.get("score")),
            )
        )
        if len(found) >= min(limit, MAX_CANDIDATES):
            break
    return found


class WellknownClient:
    def __init__(
        self,
        search_url: str,
        api_key: str | None = None,
        *,
        timeout_s: float = 8.0,
        transport: JsonTransport | None = None,
    ) -> None:
        self._url = search_url.strip()
        self._key = api_key or None
        self._timeout = timeout_s
        self._transport = transport or UrllibJsonTransport()

    @classmethod
    def from_settings(cls, settings: Settings, *, transport: JsonTransport | None = None) -> WellknownClient:
        key = settings.wellknown_api_key.get_secret_value() if settings.wellknown_api_key else None
        return cls(
            settings.wellknown_base_url,
            key,
            timeout_s=float(settings.wellknown_timeout_s),
            transport=transport,
        )

    def __repr__(self) -> str:  # never shows the key
        return f"WellknownClient(url={self._url!r}, key={'set' if self._key else 'unset'})"

    # One function each, so a difference from the real documentation is a one-line change.
    def _body(self, query: str, limit: int) -> dict[str, Any]:
        return {"query": query, "limit": min(limit, MAX_CANDIDATES)}

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self._key}"} if self._key else {}

    def search(self, query: str, limit: int = 5) -> Discovery:
        if not self._url or not url_is_allowed(self._url):
            return Discovery(
                "not_configured", note="set TOOLFORGE_WELLKNOWN_BASE_URL to the index's https search URL"
            )
        text = query.strip()[:MAX_QUERY]
        if not text:
            return Discovery("refused", note="the query is empty")
        findings = secretscan.scan(text)
        if findings:
            return Discovery(
                "refused",
                note=f"the query looks like it holds a secret ({findings[0].pattern}); it was not sent",
            )
        try:
            reply: HttpReply = self._transport.request_json(
                "POST", self._url, self._headers(), self._body(text, limit), self._timeout
            )
        except PartnerUnavailable as exc:
            return Discovery("unavailable", note=f"the index did not answer ({exc})")
        if reply.status == 429:
            return Discovery("unavailable", note="the index is rate limiting this key; try again later")
        if reply.status in (401, 403):
            return Discovery(
                "unavailable", note="the index refused the key; check TOOLFORGE_WELLKNOWN_API_KEY"
            )
        if not 200 <= reply.status < 300:
            return Discovery("unavailable", note=f"the index answered with HTTP {reply.status}")
        try:
            candidates = parse_candidates(reply.json(), limit)
        except ValueError:
            candidates = None
        if candidates is None:
            return Discovery(
                "bad_reply", note="the index answered with something that is not a list of listings"
            )
        return Discovery("ok", candidates)

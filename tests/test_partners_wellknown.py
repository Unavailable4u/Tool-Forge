"""The Wellknown client: what it sends, what it refuses to send, and what it makes of a reply. No test connects anywhere."""

from __future__ import annotations

import json
from typing import Any

from toolforge.config import Settings
from toolforge.partners.http import HttpReply, PartnerUnavailable, url_is_allowed
from toolforge.partners.wellknown import WellknownClient, parse_candidates

URL = "https://index.example/search"
ARD_REPLY = {
    "results": [
        {
            "identifier": "urn:air:example.com:server:pdf",
            "displayName": "PDF Reader",
            "type": "application/mcp-server-card+json",
            "url": "https://example.com/.well-known/mcp/server-card.json",
            "description": "Read this PDF and pull out the text.",
            "score": 0.91,
        },
        {
            "id": "x",
            "name": "Insecure",
            "type": "application/a2a-agent-card+json",
            "url": "javascript:alert(1)",
        },
    ]
}


class Stand:
    """A `JsonTransport` that remembers the request and returns a scripted reply or raises."""

    def __init__(self, reply: HttpReply | Exception) -> None:
        self.reply = reply
        self.calls: list[dict[str, Any]] = []

    def request_json(self, method, url, headers, payload, timeout_s) -> HttpReply:
        self.calls.append({"method": method, "url": url, "headers": headers, "payload": payload})
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply


def ok(body: Any, status: int = 200) -> HttpReply:
    return HttpReply(status, json.dumps(body).encode())


def test_a_listing_becomes_text_with_a_kind_and_only_an_https_url() -> None:
    found = parse_candidates(ARD_REPLY, 5)
    assert found is not None
    assert [c.kind for c in found] == ["mcp_server", "a2a_agent"]
    assert found[0].url == "https://example.com/.well-known/mcp/server-card.json"
    assert found[1].url is None  # a javascript: URL is never kept
    assert found[0].score == 0.91


# The shape of a real reply (from a live search for "pdf extract"), trimmed to the fields this client reads.
REAL_REPLY = {
    "query": "pdf extract",
    "total": 338,
    "count": 1,
    "results": [
        {
            "id": "ag_hrt2urybr7u8",
            "handle": "doc-page-pdf-extraction",
            "name": "doc.page PDF Extraction",
            "kind": "mcp_server",
            "summary": "Extract PDFs to Markdown, RAG chunks and cited tables.",
            "publisherName": "page.doc",
            "protocols": ["mcp"],
            "status": "live",
            "statusReason": "Responded 5h ago.",
            "claimVerified": False,
            "primaryEndpointUrl": "https://doc.page/api/mcp",
        }
    ],
}


def test_a_real_wellknown_listing_keeps_its_kind_endpoint_and_what_the_index_observed() -> None:
    (found,) = parse_candidates(REAL_REPLY, 5) or []
    assert found.kind == "mcp_server" and found.url == "https://doc.page/api/mcp"
    assert found.observed == "live" and found.publisher == "page.doc" and found.claim_verified is False
    assert found.id == "ag_hrt2urybr7u8" and found.description.startswith("Extract PDFs")


def test_an_observed_status_outside_the_known_words_is_dropped() -> None:
    odd = {"results": [{"id": "a", "name": "n", "status": "totally-fine!", "claimVerified": "yes"}]}
    (found,) = parse_candidates(odd, 5) or []
    assert found.observed is None and found.claim_verified is None


def test_a_reply_that_is_not_a_list_is_not_a_discovery() -> None:
    assert parse_candidates({"error": "x"}, 5) is None
    assert parse_candidates("nope", 5) is None


def test_the_limit_caps_the_list() -> None:
    many = {"results": [{"id": str(i), "name": f"n{i}"} for i in range(30)]}
    assert len(parse_candidates(many, 3) or []) == 3
    assert len(parse_candidates(many, 99) or []) == 10


def test_a_search_is_a_get_with_q_and_limit_and_the_key_in_a_header() -> None:
    stand = Stand(ok(ARD_REPLY))
    found = WellknownClient(URL, "k-123", transport=stand).search("read a pdf", 5)
    assert found.status == "ok" and len(found.candidates) == 2
    call = stand.calls[0]
    assert call["method"] == "GET" and call["payload"] is None
    assert call["url"] == URL + "?q=read+a+pdf&limit=5"
    assert call["headers"] == {"Authorization": "Bearer k-123"}


def test_the_key_header_can_be_another_name_and_the_key_is_optional() -> None:
    stand = Stand(ok(ARD_REPLY))
    WellknownClient(URL, "k-123", key_header="x-api-key", transport=stand).search("x")
    assert stand.calls[0]["headers"] == {"x-api-key": "k-123"}
    WellknownClient(URL, None, transport=stand).search("x")
    assert stand.calls[1]["headers"] == {}


def test_a_query_with_odd_characters_is_encoded_and_an_existing_query_string_is_kept() -> None:
    stand = Stand(ok(ARD_REPLY))
    WellknownClient(URL + "?kind=mcp_server", None, transport=stand).search("a&b=c #d é", 99)
    sent = stand.calls[0]["url"]
    assert sent.startswith(URL + "?kind=mcp_server&q=a%26b%3Dc+%23d+%C3%A9&limit=10")


def test_nothing_is_sent_without_a_url() -> None:
    stand = Stand(ok(ARD_REPLY))
    assert WellknownClient("", None, transport=stand).search("x").status == "not_configured"
    assert (
        WellknownClient("http://remote.example/s", None, transport=stand).search("x").status
        == "not_configured"
    )
    assert stand.calls == []


def test_a_query_that_holds_a_secret_is_not_sent() -> None:
    stand = Stand(ok(ARD_REPLY))
    found = WellknownClient(URL, None, transport=stand).search("use key AKIAABCDEFGHIJKLMNOP to read s3")
    assert found.status == "refused" and "AKIA" not in (found.note or "")
    assert stand.calls == []


def test_an_outage_is_unavailable_and_not_an_empty_list() -> None:
    assert (
        WellknownClient(URL, None, transport=Stand(PartnerUnavailable("TimeoutError"))).search("x").status
        == "unavailable"
    )
    assert WellknownClient(URL, None, transport=Stand(ok({}, 503))).search("x").status == "unavailable"
    refused = WellknownClient(URL, "bad", transport=Stand(ok({}, 401))).search("x")
    assert refused.status == "unavailable" and "key" in (refused.note or "") and "401" in (refused.note or "")
    blocked = WellknownClient(URL, "k", transport=Stand(ok({}, 403))).search("x")
    assert blocked.status == "unavailable" and "403" in (blocked.note or "")


def test_an_odd_reply_is_bad_reply() -> None:
    assert WellknownClient(URL, None, transport=Stand(ok({"hello": 1}))).search("x").status == "bad_reply"
    assert (
        WellknownClient(URL, None, transport=Stand(HttpReply(200, b"<html>"))).search("x").status
        == "bad_reply"
    )


def test_the_key_is_never_in_the_repr_or_the_masked_settings() -> None:
    client = WellknownClient(URL, "k-secret-value")
    assert "k-secret-value" not in repr(client)
    settings = Settings(wellknown_api_key="k-secret-value")  # type: ignore[arg-type]
    assert "k-secret-value" not in str(settings.masked())
    assert settings.masked()["wellknown_api_key"] == "***"


def test_only_https_or_loopback_urls_are_allowed() -> None:
    assert url_is_allowed("https://a.example/x")
    assert url_is_allowed("http://127.0.0.1:9/x") and url_is_allowed("http://localhost/x")
    assert not url_is_allowed("http://a.example/x")
    assert not url_is_allowed("file:///etc/passwd")
    assert not url_is_allowed("https://user:pw@a.example/")


def test_the_real_transport_says_who_it_is_and_does_not_follow_a_redirect() -> None:
    import http.server
    import threading

    from toolforge.partners.http import USER_AGENT, UrllibJsonTransport

    seen: dict[str, str] = {}

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            if self.path.startswith("/go"):
                self.send_response(302)
                self.send_header("Location", "/elsewhere")
                self.end_headers()
                return
            seen["ua"] = self.headers.get("User-Agent", "")
            seen["auth"] = self.headers.get("Authorization", "")
            body = b'{"results": []}'
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args: object) -> None:  # keep the test output quiet
            return

    server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        base = f"http://127.0.0.1:{server.server_address[1]}"
        reply = UrllibJsonTransport().request_json(
            "GET", base + "/search?q=x", {"Authorization": "Bearer k"}, None, 5
        )
        assert reply.status == 200 and reply.json() == {"results": []}
        assert seen["ua"] == USER_AGENT and "urllib" not in seen["ua"] and seen["auth"] == "Bearer k"
        assert (
            UrllibJsonTransport().request_json("GET", base + "/go", {}, None, 5).status == 302
        )  # returned, not followed
    finally:
        server.shutdown()
        server.server_close()

"""The SSRF transports must connect to the address they checked.

These tests open real sockets against a local HTTP server. Only the DNS answer
for one made-up hostname is scripted, because a rebinding attack is exactly
that: the name resolves to a harmless address while it is being checked and to
an internal one when the socket is opened. A transport that checks and then
lets the HTTP library resolve the name a second time loses that race; one that
connects to the checked address cannot.
"""

import http.server
import socket
import threading
from collections.abc import Iterator

import httpx
import httpx2
import pytest

from eq_chatbot_core.utils.url_validation import (
    build_pinned_transport,
    build_pinned_transport_for_url,
    build_validating_transport,
)

HOST = "rebind.example.test"
PUBLIC_IP = "8.8.8.8"
_REAL_GETADDRINFO = socket.getaddrinfo


class _Server:
    """Local HTTP server that counts the requests reaching it."""

    def __init__(self) -> None:
        self.hits = 0
        outer = self

        class _Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self) -> None:  # noqa: N802 - name set by the base class
                outer.hits += 1
                self.send_response(200)
                self.send_header("Content-Length", "2")
                self.end_headers()
                self.wfile.write(b"ok")

            def log_message(self, *args: object) -> None:
                pass

        self._httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        self.port = self._httpd.server_address[1]
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)
        self._thread.start()

    @property
    def url(self) -> str:
        return f"http://{HOST}:{self.port}/"

    def close(self) -> None:
        self._httpd.shutdown()
        self._httpd.server_close()


@pytest.fixture
def server() -> Iterator[_Server]:
    srv = _Server()
    yield srv
    srv.close()


class _ScriptedDNS:
    """Answer lookups of HOST from a script; every other lookup stays real.

    The last scripted answer repeats, so ``["a", "b"]`` means: first lookup
    "a", every later one "b". ``None`` makes the lookup fail.
    """

    def __init__(self, monkeypatch: pytest.MonkeyPatch, answers: list[str | None]) -> None:
        self.answers = answers
        self.lookups = 0
        monkeypatch.setattr(socket, "getaddrinfo", self)

    def __call__(self, host, port, *args, **kwargs):  # type: ignore[no-untyped-def]
        if host != HOST:
            return _REAL_GETADDRINFO(host, port, *args, **kwargs)
        answer = self.answers[min(self.lookups, len(self.answers) - 1)]
        self.lookups += 1
        if answer is None:
            raise socket.gaierror("scripted failure")
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (answer, port or 0))]


@pytest.mark.parametrize("http", [httpx2, httpx], ids=["httpx2", "httpx"])
class TestRebindingBetweenCheckAndConnect:
    """The name turns internal after every check has passed."""

    def test_single_endpoint_transport_never_reaches_the_internal_target(self, server, monkeypatch, http):
        # Lookup 1 validates the URL, lookup 2 is the per-request check; from
        # lookup 3 on the name points at the local server.
        dns = _ScriptedDNS(monkeypatch, [PUBLIC_IP, PUBLIC_IP, "127.0.0.1"])
        transport = build_pinned_transport_for_url(server.url, http=http)

        with http.Client(transport=transport, timeout=2) as client:
            with pytest.raises(http.ConnectError, match="rebinding"):
                client.get(server.url)

        assert server.hits == 0
        assert dns.lookups >= 3

    def test_strict_pin_transport_never_reaches_the_internal_target(self, server, monkeypatch, http):
        _ScriptedDNS(monkeypatch, [PUBLIC_IP, "127.0.0.1"])
        transport = build_pinned_transport({HOST: frozenset({PUBLIC_IP})}, threading.Lock(), http=http)

        with http.Client(transport=transport, timeout=2) as client:
            with pytest.raises(http.ConnectError, match="rebinding"):
                client.get(server.url)

        assert server.hits == 0

    def test_validating_transport_never_reaches_the_internal_target(self, server, monkeypatch, http):
        _ScriptedDNS(monkeypatch, [PUBLIC_IP, "127.0.0.1"])
        transport = build_validating_transport(http=http)

        with http.Client(transport=transport, timeout=2) as client:
            with pytest.raises(http.ConnectError, match="Blocked"):
                client.get(server.url)

        assert server.hits == 0


@pytest.mark.parametrize("http", [httpx2, httpx], ids=["httpx2", "httpx"])
class TestConnectUsesTheCheckedAddress:
    """A permitted request goes through, and no lookup follows the last check."""

    def test_single_endpoint_transport_connects_without_a_further_lookup(self, server, monkeypatch, http):
        # LAN mode permits loopback. A fourth lookup of the name would fail, so
        # the request only succeeds when the socket goes to the checked address.
        dns = _ScriptedDNS(monkeypatch, ["127.0.0.1", "127.0.0.1", "127.0.0.1", None])
        transport = build_pinned_transport_for_url(server.url, allow_private_ranges=True, http=http)

        with http.Client(transport=transport, timeout=2) as client:
            assert client.get(server.url).text == "ok"

        assert server.hits == 1
        assert dns.lookups == 3

    def test_strict_pin_transport_connects_without_a_further_lookup(self, server, monkeypatch, http):
        dns = _ScriptedDNS(monkeypatch, ["127.0.0.1", "127.0.0.1", None])
        transport = build_pinned_transport({HOST: frozenset({"127.0.0.1"})}, threading.Lock(), http=http)

        with http.Client(transport=transport, timeout=2) as client:
            assert client.get(server.url).text == "ok"

        assert server.hits == 1
        assert dns.lookups == 2

    def test_validating_transport_connects_without_a_further_lookup(self, server, monkeypatch, http):
        dns = _ScriptedDNS(monkeypatch, ["127.0.0.1", "127.0.0.1", None])
        transport = build_validating_transport(allow_private_ranges=True, http=http)

        with http.Client(transport=transport, timeout=2) as client:
            assert client.get(server.url).text == "ok"

        assert server.hits == 1
        assert dns.lookups == 2

    def test_host_the_strict_pin_does_not_know_is_connected_by_name(self, server, monkeypatch, http):
        # The strict transport only guards the hosts it was given.
        _ScriptedDNS(monkeypatch, ["127.0.0.1"])
        transport = build_pinned_transport({}, threading.Lock(), http=http)

        with http.Client(transport=transport, timeout=2) as client:
            assert client.get(server.url).text == "ok"


class TestSingleEndpointTransportChecksEveryHost:
    """A host other than the validated one gets the full policy, not a free pass."""

    def test_unknown_host_resolving_to_an_internal_address_is_blocked(self, server, monkeypatch):
        _ScriptedDNS(monkeypatch, ["127.0.0.1"])
        transport = build_pinned_transport_for_url("https://8.8.8.8/v1")

        with httpx2.Client(transport=transport, timeout=2) as client:
            with pytest.raises(httpx2.ConnectError, match="Blocked"):
                client.get(server.url)

        assert server.hits == 0

"""
URL validation for SSRF protection.

Shared between the MCP SSE client (strict mode — blocks private networks) and
the local LLM provider (LAN mode — private/loopback ranges are legitimate for
on-prem model servers, but cloud-metadata and non-HTTP targets stay blocked).

Validation alone only covers the resolution at construction time. Anything that
issues requests later must additionally pin the resolved addresses via
:func:`build_pinned_transport_for_url`, otherwise an attacker-controlled
hostname can pass validation and re-resolve to an internal address before the
socket is opened (DNS rebinding / TOCTOU SSRF).
"""

import ipaddress
import logging
import socket
import threading
from collections.abc import Callable
from typing import Any
from urllib.parse import urlparse

_logger = logging.getLogger(__name__)

_LOCALHOST_NAMES = ("localhost", "127.0.0.1", "::1")

# RFC 6052 well-known prefix used by DNS64 resolvers to synthesize AAAA records
# for IPv4-only hosts. Network-specific prefixes are not detectable from here.
_NAT64_WELL_KNOWN_PREFIX = ipaddress.ip_network("64:ff9b::/96")

# Cloud instance-metadata services outside 169.254.0.0/16. Blocked in both modes:
# Python classifies some as private (so LAN mode would admit them) and some as
# neither private nor reserved (so even strict mode used to admit them).
# 169.254.169.254 (AWS, GCP, Azure, OpenStack) is link-local and already
# blocked in both modes by that test.
_METADATA_NETWORKS = tuple(
    ipaddress.ip_network(net)
    for net in (
        "100.100.100.200/32",  # Alibaba Cloud
        "192.0.0.192/32",  # Oracle Cloud
        "168.63.129.16/32",  # Azure WireServer (a public address)
        "fd00:ec2::254/128",  # AWS IMDS over IPv6
    )
)


def _effective_address(
    ip: ipaddress.IPv4Address | ipaddress.IPv6Address,
) -> ipaddress.IPv4Address | ipaddress.IPv6Address:
    """Return the address that actually determines where a connection lands.

    IPv4-mapped (``::ffff:0:0/96``) and DNS64-synthesized NAT64 addresses
    (``64:ff9b::/96``) are IPv6 wrappers around an IPv4 target. Both prefixes sit
    inside ``::/8``, which Python flags as ``is_reserved`` — so classifying the
    wrapper itself would reject every IPv4-only endpoint on a NAT64 network,
    public API hosts included.

    Classifying the embedded IPv4 instead keeps the guard honest in both
    directions: ``64:ff9b::a9fe:a9fe`` unwraps to 169.254.169.254 and stays
    blocked as the cloud-metadata endpoint it is.
    """
    if isinstance(ip, ipaddress.IPv6Address):
        if ip.ipv4_mapped is not None:
            return ip.ipv4_mapped
        if ip in _NAT64_WELL_KNOWN_PREFIX:
            return ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF)
    return ip


def _tunnelled_ipv4(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> ipaddress.IPv4Address | None:
    """Return the IPv4 target embedded in a 6to4 or Teredo address, if any.

    Both prefixes are private to Python, so strict mode rejects them anyway. LAN
    mode admits private ranges, though, and would otherwise accept
    ``2002:a9fe:a9fe::`` — a 6to4 wrapper around 169.254.169.254.
    """
    if not isinstance(ip, ipaddress.IPv6Address):
        return None
    if ip.sixtofour is not None:
        return ip.sixtofour
    if ip.teredo is not None:
        return ip.teredo[1]  # (server, client) — the client is the destination
    return None


def _assert_ip_allowed(ip_str: str, *, allow_private_ranges: bool, is_localhost_name: bool) -> None:
    """Raise ValueError if a resolved address is not an allowed connect target.

    Shared by :func:`validate_url` (construction time) and the revalidating
    transport (request time) so both apply exactly the same policy.

    Args:
        ip_str: Resolved address, as returned by ``socket.getaddrinfo``.
        allow_private_ranges: LAN mode — permit loopback/private targets.
        is_localhost_name: Whether the hostname itself is an explicit localhost
            name, which is allowed to resolve into loopback even in strict mode.

    Raises:
        ValueError: If the address is a disallowed target.
    """
    # Classify the embedded IPv4 for NAT64/IPv4-mapped forms, but keep pinning
    # the address as resolved — the connection may still take the IPv6 route.
    ip = _effective_address(ipaddress.ip_address(ip_str))
    shown = ip_str if str(ip) == ip_str else f"{ip_str} (embeds {ip})"

    tunnelled = _tunnelled_ipv4(ip)
    if tunnelled is not None:
        # The wrapper must pass and so must the IPv4 host it tunnels to.
        _assert_ip_allowed(
            str(tunnelled),
            allow_private_ranges=allow_private_ranges,
            is_localhost_name=False,
        )

    if any(ip in net for net in _METADATA_NETWORKS if net.version == ip.version):
        raise ValueError(f"URL resolves to disallowed IP {shown} (cloud-metadata endpoint).")

    if allow_private_ranges:
        # LAN mode: loopback and private ranges are legitimate for local model
        # servers; still block link-local (cloud-metadata 169.254.x), multicast,
        # unspecified, and non-loopback reserved targets.
        if ip.is_loopback:
            return  # 127.0.0.1 / ::1 — explicitly allowed
        if ip.is_link_local or ip.is_multicast or ip.is_unspecified or ip.is_reserved:
            raise ValueError(f"URL resolves to disallowed IP {shown} (cloud-metadata / reserved range).")
        return

    # ``not is_global`` also covers ranges that are neither private nor reserved,
    # such as CGNAT 100.64.0.0/10; multicast counts as global and needs its own test.
    if not ip.is_global or ip.is_multicast or ip.is_reserved or ip.is_loopback or ip.is_link_local:
        # Allow localhost explicitly for local development.
        if is_localhost_name:
            return
        raise ValueError(
            f"URL resolves to private/reserved IP {shown}. Internal network access is not allowed for security reasons."
        )


def validate_url(url: str, *, allow_private_ranges: bool = False) -> frozenset[str]:
    """Validate a URL for SSRF protection and return its currently-resolved IPs.

    The returned IP set can be pinned by the caller and re-checked on each
    subsequent request to mitigate DNS rebinding. In LAN mode
    (``allow_private_ranges=True``) an empty frozenset is returned when the
    hostname cannot be resolved at validation time (callers may treat this as
    "no pinning available"). In strict mode an unresolvable hostname is rejected,
    because allowing it would disable the rebinding protection.

    Args:
        url: URL to validate.
        allow_private_ranges: When False (default, strict / cloud-facing), any
            target that is not globally routable (private, CGNAT, reserved,
            loopback, link-local) or is multicast is rejected unless the hostname
            is an explicit localhost name. When True (LAN mode for local LLM
            servers), private and loopback ranges are permitted, but link-local,
            reserved, multicast, and unspecified addresses remain blocked. The
            cloud-metadata endpoints (``_METADATA_NETWORKS``) and 6to4/Teredo
            wrappers around a blocked IPv4 target are rejected in both modes.

    Returns:
        Frozenset of resolved IP address strings (may be empty if unresolvable).

    Raises:
        ValueError: If the scheme is not http/https, the hostname is missing, or
            the URL resolves to a disallowed address.
    """
    parsed = urlparse(url)

    if parsed.scheme not in ("http", "https"):
        raise ValueError(f"URL scheme '{parsed.scheme}' not allowed. Use http or https.")

    hostname = parsed.hostname
    if not hostname:
        raise ValueError("URL must contain a valid hostname")

    try:
        addr_infos = socket.getaddrinfo(hostname, None)
    except socket.gaierror as e:
        # Strict / cloud-facing mode: an unresolvable hostname disables IP
        # pinning, which would otherwise re-open the DNS-rebinding hole the
        # pinning is meant to close. Refuse it rather than silently allowing.
        if not allow_private_ranges:
            raise ValueError(f"URL hostname '{hostname}' could not be resolved; refusing in strict mode.") from e
        # LAN mode: a local model server may legitimately be unresolvable from
        # here (e.g. a hostname only known to the on-prem resolver). Allow it,
        # but signal that no rebinding pin is available for this URL.
        _logger.warning(
            "URL hostname '%s' could not be resolved; allowing without IP pinning (LAN mode).",
            hostname,
        )
        return frozenset()

    is_localhost_name = hostname in _LOCALHOST_NAMES
    resolved_ips: set[str] = set()

    for addr_info in addr_infos:
        ip_str = str(addr_info[4][0])
        _assert_ip_allowed(
            ip_str,
            allow_private_ranges=allow_private_ranges,
            is_localhost_name=is_localhost_name,
        )
        resolved_ips.add(ip_str)

    return frozenset(resolved_ips)


def _http_lib(http: Any = None) -> Any:
    """Return the HTTP client library a transport should be built against.

    Every SDK this library drives now speaks httpx2 — Pydantic's maintained
    continuation of httpx — so the default covers all of them. The parameter
    stays because it costs nothing and keeps one guard implementation usable
    against either module; anthropic < 1.0.0 needed exactly that, and a future
    SDK may again.

    Args:
        http: The ``httpx`` or ``httpx2`` module. Defaults to httpx2.

    Returns:
        The module to build the transport against.

    Raises:
        ImportError: If the default library is not installed.
    """
    if http is not None:
        return http
    try:
        import httpx2
    except ImportError as e:  # pragma: no cover - httpx2 is a core dependency
        raise ImportError("httpx2 package not installed. Install with: pip install httpx2") from e
    return httpx2


def _resolve(host: str) -> tuple[str, ...]:
    """Resolve ``host`` to its addresses, in resolver order and without duplicates.

    Raises:
        socket.gaierror: If the name does not resolve.
    """
    infos = socket.getaddrinfo(host, None)
    return tuple(dict.fromkeys(str(info[4][0]) for info in infos))


class _CheckedConnectBackend:
    """Network backend that opens the socket to an address the guard approved.

    The HTTP library resolves a hostname itself when it connects. A check that
    ran before that moment says nothing about the address the socket then goes
    to: a name can answer with a public address for the check and an internal
    one for the connect (DNS rebinding). This backend closes that gap by running
    the check itself and handing the approved addresses, not the name, to the
    real backend. TLS is unaffected: the server name for SNI and certificate
    verification is taken from the request, not from the connect address.

    Args:
        inner: The backend that actually opens sockets.
        vet: Called with the hostname. Returns the addresses to connect to, or
            ``None`` to connect by name (the guard has no opinion on this host).
            Raises to block the connection.
    """

    def __init__(self, inner: Any, vet: Callable[[str], tuple[str, ...] | None]) -> None:
        self._inner = inner
        self._vet = vet

    def connect_tcp(
        self,
        host: str,
        port: int,
        timeout: float | None = None,
        local_address: str | None = None,
        socket_options: Any = None,
    ) -> Any:
        addresses = self._vet(host)
        if not addresses:
            return self._inner.connect_tcp(
                host, port, timeout=timeout, local_address=local_address, socket_options=socket_options
            )

        failure: Exception | None = None
        for address in addresses:
            try:
                return self._inner.connect_tcp(
                    address, port, timeout=timeout, local_address=local_address, socket_options=socket_options
                )
            except Exception as e:  # the backend's own connect error or timeout
                failure = e
        assert failure is not None
        raise failure

    def connect_unix_socket(self, *args: Any, **kwargs: Any) -> Any:
        return self._inner.connect_unix_socket(*args, **kwargs)

    def sleep(self, seconds: float) -> None:
        self._inner.sleep(seconds)


def _pin_connects(transport: Any, vet: Callable[[str], tuple[str, ...] | None]) -> None:
    """Make ``transport`` open its sockets through :class:`_CheckedConnectBackend`.

    Neither httpx nor httpx2 lets a transport be given a network backend, so the
    one inside its connection pool is wrapped. If a future release moves it, this
    fails instead of handing back a transport that silently checks nothing at
    connect time.

    Raises:
        RuntimeError: If the transport's connection pool has no network backend.
    """
    pool = getattr(transport, "_pool", None)
    inner = getattr(pool, "_network_backend", None)
    if inner is None:
        raise RuntimeError(
            "Cannot guard the connect step: the HTTP transport has no connection pool "
            "with a network backend. The HTTP client library changed its layout; "
            "eq_chatbot_core.utils.url_validation needs adapting."
        )
    setattr(pool, "_network_backend", _CheckedConnectBackend(inner, vet))  # noqa: B010 - private attribute


def build_pinned_transport(pinned_ips: dict[str, frozenset[str]], lock: threading.Lock, *, http: Any = None) -> Any:
    """Build an httpx HTTPTransport that only connects a pinned host to its pinned IPs.

    Mitigates DNS rebinding attacks: at validation time the URL's hostname is
    resolved to a set of allowed IPs. The transport resolves the name again when
    it opens a connection, rejects it if the answer leaves that set, and connects
    to the addresses it just checked rather than to the name. The same check
    also runs per request, so a request on an already open connection fails too
    once the name has moved.

    Hosts that are not in ``pinned_ips`` are not checked.

    Args:
        pinned_ips: Shared mapping of hostname -> frozenset of allowed IPs.
                    The caller may keep updating it as new endpoints are
                    validated; the transport reads it under ``lock``.
        lock: Lock guarding concurrent updates to ``pinned_ips``.

    Returns:
        Subclass of httpx.HTTPTransport.

    Raises:
        ImportError: If httpx is not installed.
        RuntimeError: If the connect step of the HTTP library cannot be guarded.
    """
    httpx = _http_lib(http)

    def vet(host: str) -> tuple[str, ...] | None:
        with lock:
            pinned = pinned_ips.get(host)
        if not pinned:
            return None
        try:
            current = _resolve(host)
        except socket.gaierror as e:
            raise httpx.ConnectError(f"DNS resolution failed for {host}: {e}") from e
        rogue = frozenset(current) - pinned
        if rogue:
            raise httpx.ConnectError(
                f"DNS rebinding detected: {host} now resolves to {sorted(rogue)}, "
                f"expected subset of pinned set {sorted(pinned)}."
            )
        return current

    class _PinnedHostTransport(httpx.HTTPTransport):  # type: ignore[misc,name-defined]
        def __init__(self) -> None:
            super().__init__()
            _pin_connects(self, vet)

        def handle_request(self, request: Any) -> Any:
            vet(request.url.host)
            return super().handle_request(request)

    return _PinnedHostTransport()


def build_pinned_transport_for_url(url: str, *, allow_private_ranges: bool = False, http: Any = None) -> Any:
    """Validate ``url`` and return an httpx transport that re-checks every connect.

    Convenience wrapper for the common single-endpoint case: callers that talk to
    exactly one host (every LLM provider) get validation and rebinding protection
    in one call, instead of validating once and then connecting unpinned.

    Unlike :func:`build_pinned_transport`, a divergence from the pinned set is not
    rejected outright — the new addresses are re-run through the same SSRF policy
    and only blocked if they are private/reserved/metadata targets. That keeps the
    security property (never connect to an internal address) while tolerating the
    legitimate IP rotation of CDN-fronted provider endpoints, which strict pinning
    would eventually turn into hard connection failures in long-lived processes.

    The policy runs again when a connection is opened, and the socket goes to the
    addresses that passed it, not to the name: there is no second lookup an
    attacker's DNS server could answer differently. A host other than the one in
    ``url`` is not waved through either; it gets the same policy.

    Args:
        url: Base URL to validate and pin.
        allow_private_ranges: Permit private/loopback targets (on-prem servers).

    Returns:
        Subclass of httpx.HTTPTransport, seeded with the IPs ``url`` resolved to.

    Raises:
        ValueError: If ``url`` fails SSRF validation.
        ImportError: If httpx is not installed.
        RuntimeError: If the connect step of the HTTP library cannot be guarded.
    """
    httpx = _http_lib(http)

    resolved = validate_url(url, allow_private_ranges=allow_private_ranges)
    hostname = urlparse(url).hostname
    allowed: dict[str, frozenset[str]] = {hostname: resolved} if hostname else {}
    lock = threading.Lock()

    def vet(host: str) -> tuple[str, ...] | None:
        with lock:
            pinned = allowed.get(host)

        try:
            current = _resolve(host)
        except socket.gaierror as e:
            if allow_private_ranges:
                # LAN mode mirrors validate_url: a local hostname may only be
                # resolvable further down the path (proxy, on-prem resolver).
                _logger.warning("Could not re-resolve '%s' for rebinding check; proceeding (LAN mode).", host)
                return None
            raise httpx.ConnectError(f"DNS resolution failed for {host}: {e}") from e

        unseen = frozenset(current) - (pinned or frozenset())
        if unseen:
            is_localhost_name = host in _LOCALHOST_NAMES
            refusal = f"DNS rebinding blocked for {host}" if pinned is not None else f"Blocked request to {host}"
            for ip_str in sorted(unseen):
                try:
                    _assert_ip_allowed(
                        ip_str,
                        allow_private_ranges=allow_private_ranges,
                        is_localhost_name=is_localhost_name,
                    )
                except ValueError as e:
                    raise httpx.ConnectError(f"{refusal}: {e}") from e
            if pinned is not None:
                with lock:
                    allowed[host] = allowed.get(host, frozenset()) | unseen

        return current

    class _RevalidatingHostTransport(httpx.HTTPTransport):  # type: ignore[misc,name-defined]
        def __init__(self) -> None:
            super().__init__()
            _pin_connects(self, vet)

        def handle_request(self, request: Any) -> Any:
            vet(request.url.host)
            return super().handle_request(request)

    return _RevalidatingHostTransport()


def build_validating_transport(*, allow_private_ranges: bool = False, http: Any = None) -> Any:
    """Build an httpx transport that SSRF-checks *every* host it connects to.

    Use this instead of :func:`build_pinned_transport_for_url` when the target is
    not a single known endpoint — a URL taken from an API response, a
    configurable catalog location, or any request made with
    ``follow_redirects=True``. Pinning only guards hosts it already knows, so a
    redirect to a fresh hostname would sail past it; this transport re-applies
    the full policy to whatever host each hop actually names. The policy runs
    again when a connection is opened, and the socket goes to the addresses that
    passed it, not to the name.

    Args:
        allow_private_ranges: Permit private/loopback targets (on-prem servers).

    Returns:
        Subclass of httpx.HTTPTransport.

    Raises:
        ImportError: If httpx is not installed.
        RuntimeError: If the connect step of the HTTP library cannot be guarded.
    """
    httpx = _http_lib(http)

    def vet(host: str) -> tuple[str, ...] | None:
        try:
            current = _resolve(host)
        except socket.gaierror as e:
            raise httpx.ConnectError(f"DNS resolution failed for {host}: {e}") from e

        is_localhost_name = host in _LOCALHOST_NAMES
        for ip_str in current:
            try:
                _assert_ip_allowed(
                    ip_str,
                    allow_private_ranges=allow_private_ranges,
                    is_localhost_name=is_localhost_name,
                )
            except ValueError as e:
                raise httpx.ConnectError(f"Blocked request to {host}: {e}") from e
        return current

    class _ValidatingHostTransport(httpx.HTTPTransport):  # type: ignore[misc,name-defined]
        def __init__(self) -> None:
            super().__init__()
            _pin_connects(self, vet)

        def handle_request(self, request: Any) -> Any:
            if request.url.scheme not in ("http", "https"):
                raise httpx.ConnectError(f"Blocked request: scheme '{request.url.scheme}' is not allowed.")

            host = request.url.host
            if not host:
                raise httpx.ConnectError("Blocked request: URL has no hostname.")

            vet(host)
            return super().handle_request(request)

    return _ValidatingHostTransport()

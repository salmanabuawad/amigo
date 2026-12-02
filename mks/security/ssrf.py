"""Secure fetching: URL validation and SSRF protection.

Every outbound request of the crawler / API connectors goes through `safe_get`:
- only http/https, no credentials in the URL, only allowed ports;
- the host name is resolved and *every* resulting address must be public, unless the host is explicitly listed in
  MKS_INTERNAL_HOSTS_ALLOWLIST (e.g. the municipal internal document server);
- redirects are followed manually and each hop is re-validated;
- the connection is pinned to the validated IP (no DNS-rebinding window between check and connect);
- response size and time are capped.
"""
from __future__ import annotations

import ipaddress
import socket
from dataclasses import dataclass
from urllib.parse import urljoin, urlsplit, urlunsplit

import httpx

from ..config import get_settings


class UnsafeURL(ValueError):
    pass


@dataclass
class FetchResult:
    url: str
    status: int
    headers: dict[str, str]
    content: bytes

    @property
    def content_type(self) -> str:
        return self.headers.get("content-type", "").split(";")[0].strip().lower()

    def text(self) -> str:
        ct = self.headers.get("content-type", "")
        enc = "utf-8"
        if "charset=" in ct:
            enc = ct.split("charset=")[-1].split(";")[0].strip() or "utf-8"
        try:
            return self.content.decode(enc, errors="replace")
        except LookupError:
            return self.content.decode("utf-8", errors="replace")


def _is_public(ip: ipaddress._BaseAddress) -> bool:
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    return not (ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved
                or ip.is_unspecified or (isinstance(ip, ipaddress.IPv4Address) and ip in _CGNAT))


_CGNAT = ipaddress.ip_network("100.64.0.0/10")


def is_local_or_private_host(host: str) -> bool:
    """True when the host resolves only to loopback / private addresses (used to keep AI processing local)."""
    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror:
        return False
    addrs = {ipaddress.ip_address(i[4][0].split("%")[0]) for i in infos}
    return bool(addrs) and all(not _is_public(a) for a in addrs)


def validate_url(url: str) -> tuple[str, str]:
    """Validate a URL; return (normalized_url, ip_to_connect)."""
    s = get_settings()
    if not isinstance(url, str) or len(url) > 2000:
        raise UnsafeURL("URL missing or too long")
    parts = urlsplit(url.strip())
    if parts.scheme not in ("http", "https"):
        raise UnsafeURL(f"scheme '{parts.scheme}' is not allowed (http/https only)")
    if parts.username or parts.password:
        raise UnsafeURL("credentials in URLs are not allowed; use source secrets")
    host = (parts.hostname or "").lower().rstrip(".")
    if not host:
        raise UnsafeURL("URL has no host")
    port = parts.port or (443 if parts.scheme == "https" else 80)
    allowlisted = host in {h.lower() for h in s.internal_hosts_allowlist}
    if port not in s.allowed_ports and not allowlisted:
        raise UnsafeURL(f"port {port} is not allowed")
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except socket.gaierror as e:
        raise UnsafeURL(f"cannot resolve host {host}: {e}") from e
    addrs = [ipaddress.ip_address(i[4][0].split("%")[0]) for i in infos]
    if not addrs:
        raise UnsafeURL(f"host {host} has no addresses")
    if not allowlisted:
        bad = [str(a) for a in addrs if not _is_public(a)]
        if bad:
            raise UnsafeURL(f"host {host} resolves to non-public address {bad[0]} (SSRF protection)")
    normalized = urlunsplit((parts.scheme, parts.netloc.lower(), parts.path or "/", parts.query, ""))
    return normalized, str(addrs[0])


def safe_get(url: str, *, headers: dict[str, str] | None = None, params: dict | None = None,
             max_bytes: int | None = None, max_redirects: int = 5, timeout: float | None = None) -> FetchResult:
    s = get_settings()
    limit = max_bytes or s.max_download_bytes
    hdrs = {"User-Agent": s.user_agent, "Accept": "*/*"}
    hdrs.update(headers or {})
    current = url
    for _ in range(max_redirects + 1):
        normalized, ip = validate_url(current)
        parts = urlsplit(normalized)
        host = parts.hostname or ""
        # pin the connection to the validated IP; keep the Host header / SNI on the real name
        transport = httpx.HTTPTransport(retries=1)
        with httpx.Client(transport=transport, timeout=timeout or s.fetch_timeout_s, follow_redirects=False) as client:
            # connect to the validated IP; Host header and TLS SNI / certificate check stay on the real name
            target = httpx.URL(normalized, params=params)
            pinned = target.copy_with(host=ip)
            req = client.build_request("GET", pinned, headers={**hdrs, "Host": parts.netloc})
            req.extensions["sni_hostname"] = host
            resp = client.send(req, stream=True)
            try:
                if resp.status_code in (301, 302, 303, 307, 308) and "location" in resp.headers:
                    current = urljoin(normalized, resp.headers["location"])
                    params = None
                    continue
                declared = int(resp.headers.get("content-length") or 0)
                if declared > limit:
                    raise UnsafeURL(f"response too large ({declared} bytes > {limit})")
                buf = bytearray()
                for chunk in resp.iter_bytes():
                    buf.extend(chunk)
                    if len(buf) > limit:
                        raise UnsafeURL(f"response exceeded {limit} bytes")
                return FetchResult(url=normalized, status=resp.status_code,
                                   headers={k.lower(): v for k, v in resp.headers.items()}, content=bytes(buf))
            finally:
                resp.close()
    raise UnsafeURL("too many redirects")

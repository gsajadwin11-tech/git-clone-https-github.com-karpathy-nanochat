"""Conservative public-HTTP transport for Sara's outbound read-only tools.

This validates URL syntax, DNS answers and every redirect before following it.
It is defense-in-depth, not a substitute for OS/network isolation or DNS pinning.
"""
from __future__ import annotations

import ipaddress
import socket
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener


def validate_public_http_url(url: str) -> str:
    if not isinstance(url, str) or not url.strip():
        raise ValueError("نشانی اینترنتی نامعتبر است")
    parsed = urlparse(url.strip())
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.hostname:
        raise ValueError("فقط نشانی عمومی HTTP/HTTPS مجاز است")
    if parsed.username is not None or parsed.password is not None:
        raise ValueError("نشانی دارای اطلاعات ورود مجاز نیست")
    scheme = parsed.scheme.lower()
    try:
        port = parsed.port or (443 if scheme == "https" else 80)
    except ValueError as exc:
        raise ValueError("شماره پورت نامعتبر است") from exc
    expected_port = 443 if scheme == "https" else 80
    if port != expected_port:
        raise ValueError("فقط پورت استاندارد 80 برای HTTP و 443 برای HTTPS مجاز است")

    host = parsed.hostname.rstrip(".").lower()
    if "%" in host:
        raise ValueError("شناسه ناحیه در میزبان IP مجاز نیست")
    if not host or host == "localhost" or host.endswith(".localhost") or host.endswith(".local"):
        raise ValueError("میزبان محلی مجاز نیست")
    try:
        literal = ipaddress.ip_address(host)
        addresses = [literal]
    except ValueError:
        try:
            records = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
        except OSError as exc:
            raise ValueError(f"DNS ناموفق: {type(exc).__name__}") from exc
        addresses = []
        for record in records:
            try:
                addresses.append(ipaddress.ip_address(record[4][0].split("%", 1)[0]))
            except ValueError:
                continue
    if not addresses or any(not address.is_global for address in addresses):
        raise ValueError("نشانی‌های محلی، خصوصی یا رزروشده مجاز نیستند")
    return url.strip()


def _host(url: str) -> str:
    return (urlparse(url).hostname or "").rstrip(".").lower()


class PublicRedirectHandler(HTTPRedirectHandler):
    """Revalidate every redirect hop and optionally pin redirects to same host."""
    def __init__(self, initial_url: str, same_host: bool = True, max_redirects: int = 5):
        super().__init__()
        self.initial_host = _host(initial_url)
        self.same_host = same_host
        self.max_redirects = max(0, min(int(max_redirects), 10))
        self.redirect_count = 0

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        self.redirect_count += 1
        if self.redirect_count > self.max_redirects:
            raise ValueError("تعداد redirect از حد مجاز بیشتر شد")
        target = urljoin(req.full_url, newurl)
        target_host = _host(target)
        if self.same_host and target_host != self.initial_host:
            # Validate IP literals before the host policy so private IP redirects
            # receive the more specific SSRF rejection without a DNS lookup.
            try:
                ipaddress.ip_address(target_host)
            except ValueError:
                raise ValueError("تغییر میزبان در مسیر redirect مجاز نیست")
            validate_public_http_url(target)
            raise ValueError("تغییر میزبان در مسیر redirect مجاز نیست")
        validate_public_http_url(target)
        return super().redirect_request(req, fp, code, msg, headers, target)


def safe_open(url: str, *, timeout: float = 15.0, headers: dict | None = None,
              method: str = "GET", same_host_redirects: bool = True,
              max_redirects: int = 5):
    """Open a public HTTP URL with validated redirects.

    Callers must enforce a byte limit when reading the returned response.
    """
    clean = validate_public_http_url(url)
    request = Request(clean, headers=headers or {}, method=method)
    opener = build_opener(PublicRedirectHandler(clean, same_host=same_host_redirects,
                                                max_redirects=max_redirects))
    response = opener.open(request, timeout=timeout)
    # Return the open response; callers must close it with a context manager.
    return response

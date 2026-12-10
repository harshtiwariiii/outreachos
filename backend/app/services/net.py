"""Outbound HTTP helpers.

`fetch_public_url` fetches a URL a user typed in (a company website). Because the
server makes the request, it refuses anything that is not a public internet
address – otherwise someone could make the server read internal services
(cloud metadata endpoints, databases on the private network, localhost).
"""

from __future__ import annotations

import ipaddress
import socket
from dataclasses import dataclass
from urllib.parse import urljoin, urlsplit

import requests

from ..core.config import settings

USER_AGENT = "OutreachOS/1.3 (account research bot)"
MAX_BYTES = 1_500_000
MAX_REDIRECTS = 4


class FetchError(Exception):
    """The URL could not be fetched; the message is safe to show to users."""


@dataclass
class FetchedPage:
    url: str
    status: int
    content_type: str
    text: str


def normalize_website(raw: str) -> str:
    raw = (raw or "").strip()
    if not raw:
        raise FetchError("No website given")
    if "://" not in raw:
        raw = "https://" + raw
    parts = urlsplit(raw)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise FetchError("Website must be an http(s) address")
    return raw


def _check_public_host(url: str) -> None:
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise FetchError("Only http(s) addresses can be fetched")
    if parts.port not in (None, 80, 443):
        raise FetchError("Only standard web ports (80/443) are allowed")
    host = parts.hostname
    try:
        infos = socket.getaddrinfo(host, parts.port or (443 if parts.scheme == "https" else 80))
    except (socket.gaierror, UnicodeError) as exc:
        raise FetchError(f"Could not resolve {host}") from exc
    for info in infos:
        address = ipaddress.ip_address(info[4][0])
        if not address.is_global or address.is_multicast:
            raise FetchError(f"{host} is not a public internet address")


def fetch_public_url(url: str) -> FetchedPage:
    """GET a public web page, following up to MAX_REDIRECTS redirects and
    re-checking every hop. Reads at most MAX_BYTES."""
    session = requests.Session()
    current = url
    for _ in range(MAX_REDIRECTS + 1):
        _check_public_host(current)
        try:
            resp = session.get(
                current,
                headers={"User-Agent": USER_AGENT, "Accept": "text/html,application/xhtml+xml"},
                timeout=settings.fetch_timeout_seconds,
                allow_redirects=False,
                stream=True,
            )
        except requests.RequestException as exc:
            raise FetchError(f"Could not reach {urlsplit(current).hostname}") from exc
        if resp.is_redirect or resp.status_code in (301, 302, 303, 307, 308):
            location = resp.headers.get("location")
            resp.close()
            if not location:
                raise FetchError("Redirect without a location")
            current = urljoin(current, location)
            continue
        try:
            chunks, size = [], 0
            for chunk in resp.iter_content(chunk_size=65536):
                chunks.append(chunk)
                size += len(chunk)
                if size >= MAX_BYTES:
                    break
        finally:
            resp.close()
        raw = b"".join(chunks)[:MAX_BYTES]
        encoding = resp.encoding or "utf-8"
        text = raw.decode(encoding, errors="replace")
        return FetchedPage(
            url=current,
            status=resp.status_code,
            content_type=resp.headers.get("content-type", ""),
            text=text,
        )
    raise FetchError("Too many redirects")


def get_json(url: str, params: dict | None = None):
    """GET JSON from a fixed, trusted API host (job boards). Returns None on 404."""
    resp = requests.get(
        url, params=params, headers={"User-Agent": USER_AGENT}, timeout=settings.fetch_timeout_seconds
    )
    if resp.status_code == 404:
        return None
    resp.raise_for_status()
    return resp.json()


def get_text(url: str, params: dict | None = None) -> str:
    resp = requests.get(
        url, params=params, headers={"User-Agent": USER_AGENT}, timeout=settings.fetch_timeout_seconds
    )
    resp.raise_for_status()
    return resp.text

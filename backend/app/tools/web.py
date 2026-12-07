"""
Web-fetching tools: fetch_job_posting, fetch_page.

Security controls:
- http/https only (no file://, ftp://, etc.)
- Blocks localhost and RFC-1918 private IP ranges (SSRF protection)
- 10 s timeout, 1 MB response cap
- Strips scripts/styles from HTML; returns plain text
"""
from __future__ import annotations

import ipaddress
import logging
import socket
from urllib.parse import urlparse

import httpx
from bs4 import BeautifulSoup

from app.tools.registry import tool_registry

logger = logging.getLogger(__name__)

_TIMEOUT = 10.0          # seconds
_MAX_BYTES = 1_048_576   # 1 MB

# Private / loopback IP networks to block (SSRF guard)
_BLOCKED_NETWORKS = [
    ipaddress.ip_network("127.0.0.0/8"),
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.168.0.0/16"),
    ipaddress.ip_network("169.254.0.0/16"),
    ipaddress.ip_network("::1/128"),
    ipaddress.ip_network("fc00::/7"),
]


def _ssrf_check(url: str) -> None:
    """Raise ValueError if the URL targets a private/loopback address."""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise ValueError(f"Disallowed scheme: {parsed.scheme!r}")
    host = parsed.hostname or ""
    # Resolve the hostname to an IP
    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror as exc:
        raise ValueError(f"Cannot resolve host {host!r}: {exc}") from exc
    for info in infos:
        addr_str = info[4][0]
        try:
            addr = ipaddress.ip_address(addr_str)
        except ValueError:
            continue
        for net in _BLOCKED_NETWORKS:
            if addr in net:
                raise ValueError(f"SSRF blocked: {addr_str} is a private/loopback address")


def _html_to_text(html: str) -> str:
    """Extract readable text from HTML, dropping scripts and styles."""
    soup = BeautifulSoup(html, "lxml")
    for tag in soup(["script", "style", "nav", "footer", "header"]):
        tag.decompose()
    text = soup.get_text(separator="\n")
    # Collapse blank lines
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    return "\n".join(lines)


async def _fetch_url(url: str) -> str:
    """Internal: fetch URL with safety checks; return cleaned text."""
    _ssrf_check(url)
    async with httpx.AsyncClient(timeout=_TIMEOUT, follow_redirects=True) as client:
        response = await client.get(url, headers={"User-Agent": "AgentFlow/1.0"})
        response.raise_for_status()
        raw = response.content[:_MAX_BYTES]
        content_type = response.headers.get("content-type", "")
        if "html" in content_type:
            return _html_to_text(raw.decode("utf-8", errors="replace"))
        return raw.decode("utf-8", errors="replace")


@tool_registry.register
async def fetch_job_posting(url: str) -> str:
    """Fetch and clean the text of a job posting from a URL.

    url: The full URL of the job posting page (http or https only).
    """
    try:
        text = await _fetch_url(url)
        logger.info("fetch_job_posting: fetched %d chars from %s", len(text), url)
        return text[:8000]  # keep context window manageable
    except Exception as exc:
        return f"ERROR fetching job posting: {exc}"


@tool_registry.register
async def fetch_page(url: str) -> str:
    """Fetch and clean the text content of any web page.

    url: The full URL of the page to fetch (http or https only).
    """
    try:
        text = await _fetch_url(url)
        logger.info("fetch_page: fetched %d chars from %s", len(text), url)
        return text[:8000]
    except Exception as exc:
        return f"ERROR fetching page: {exc}"

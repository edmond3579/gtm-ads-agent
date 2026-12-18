"""Best-effort extraction of product text from a URL.

Many shop pages are rendered with JavaScript or block bots, so this often fails;
the UI then asks the user to paste the product details instead. Whatever is
fetched is untrusted third-party text and goes through the same sanitising as
pasted text.
"""
from __future__ import annotations

import ipaddress
import socket
from dataclasses import dataclass
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup

MAX_BYTES = 2_000_000
MAX_TEXT_CHARS = 6000
TIMEOUT_S = 10
USER_AGENT = "Mozilla/5.0 (compatible; gtm-ads-agent/0.1; product page reader)"


# 198.18.0.0/15 is reserved for benchmarking (RFC 2544). Local proxy / VPN clients
# that run in "fake-IP" DNS mode answer every public hostname with an address in
# this range, so on those machines every public site looks private. Found by
# running the fetcher on a real machine, not by the unit tests. The range is
# allowed; the proxy then resolves the real host. Trade-off: on such a machine
# the private-address check is only as strong as the proxy's own routing rules.
PROXY_FAKE_IP_NET = ipaddress.ip_network("198.18.0.0/15")


class FetchError(RuntimeError):
    pass


@dataclass
class FetchedPage:
    url: str
    title: str
    text: str


def _assert_public_host(url: str) -> None:
    """Refuse non-http(s) schemes and hosts that resolve to private/loopback addresses (SSRF)."""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise FetchError("Only http(s) links are supported.")
    try:
        infos = socket.getaddrinfo(parsed.hostname, None)
    except socket.gaierror as err:
        raise FetchError(f"Cannot resolve host: {parsed.hostname}") from err
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if ip.version == 4 and ip in PROXY_FAKE_IP_NET:
            continue
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            raise FetchError("Links to private or local network addresses are not allowed.")


def extract_text(html: str) -> tuple[str, str]:
    """Return (title, readable text) from HTML: title, meta/og descriptions, then body text."""
    soup = BeautifulSoup(html, "html.parser")
    title = (soup.title.string or "").strip() if soup.title and soup.title.string else ""
    parts: list[str] = []
    for attrs in (
        {"property": "og:title"},
        {"name": "description"},
        {"property": "og:description"},
        {"property": "product:price:amount"},
        {"property": "product:price:currency"},
    ):
        tag = soup.find("meta", attrs=attrs)
        if tag and tag.get("content"):
            parts.append(tag["content"].strip())
    for tag in soup(["script", "style", "noscript", "svg", "nav", "footer", "header", "form", "iframe"]):
        tag.decompose()
    body = soup.body or soup
    lines = [ln.strip() for ln in body.get_text("\n").splitlines()]
    seen: set[str] = set()
    for ln in lines:
        if len(ln) >= 2 and ln not in seen:
            seen.add(ln)
            parts.append(ln)
    text = "\n".join(parts)[:MAX_TEXT_CHARS]
    return title, text


def fetch_product_page(url: str) -> FetchedPage:
    url = url.strip()
    if not urlparse(url).scheme:
        url = "https://" + url
    _assert_public_host(url)
    try:
        # Redirects are not followed automatically: a public URL could redirect to
        # an internal address. Follow manually and re-check each hop.
        current = url
        for _ in range(4):
            resp = requests.get(current, timeout=TIMEOUT_S, headers={"User-Agent": USER_AGENT},
                                stream=True, allow_redirects=False)
            if resp.is_redirect and resp.headers.get("location"):
                current = requests.compat.urljoin(current, resp.headers["location"])
                _assert_public_host(current)
                continue
            break
        else:
            raise FetchError("Too many redirects.")
        if resp.status_code >= 400:
            raise FetchError(f"The page returned HTTP {resp.status_code}.")
        ctype = resp.headers.get("content-type", "")
        if "html" not in ctype and "text" not in ctype:
            raise FetchError(f"Not an HTML page (content-type: {ctype or 'unknown'}).")
        raw = resp.raw.read(MAX_BYTES, decode_content=True)
        encoding = resp.encoding if resp.encoding and resp.encoding.lower() != "iso-8859-1" else None
        html = raw.decode(encoding or "utf-8", errors="replace")
    except requests.RequestException as err:
        raise FetchError(f"Could not fetch the page: {type(err).__name__}") from err

    title, text = extract_text(html)
    if len(text) < 80:
        raise FetchError("The page returned too little readable text (it may need JavaScript or block bots).")
    return FetchedPage(url=current, title=title, text=text)

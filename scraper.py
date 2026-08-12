"""Fetch a live web page and extract its readable body content as an ordered
list of text blocks (headings, paragraphs, list items, quotes)."""

from __future__ import annotations

import re

import requests
from bs4 import BeautifulSoup

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36 PageVsDocDiff/1.0"
)

# Tags whose text is meaningful on its own (block-level content).
BLOCK_TAGS = ["h1", "h2", "h3", "h4", "h5", "h6", "p", "li", "blockquote", "figcaption"]

# Tags whose contents should never be treated as page copy.
STRIP_TAGS = ["script", "style", "nav", "noscript", "svg", "form", "iframe", "footer", "header"]


class FetchError(Exception):
    """Raised when the live page can't be fetched or contains no readable content."""


def normalize_whitespace(text: str) -> str:
    text = text.replace(" ", " ")
    return re.sub(r"\s+", " ", text).strip()


def fetch_page_blocks(url: str, timeout: int = 20) -> list[str]:
    """Download `url` and return an ordered list of visible text blocks from
    its main content area, with navigation/footer/script noise removed."""

    if not re.match(r"^https?://", url.strip(), re.IGNORECASE):
        url = "https://" + url.strip()

    try:
        response = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=timeout)
        response.raise_for_status()
    except requests.RequestException as exc:
        raise FetchError(f"Could not fetch {url}: {exc}") from exc

    soup = BeautifulSoup(response.text, "lxml")

    content_root = soup.find("main") or soup.body or soup

    for tag in content_root.find_all(STRIP_TAGS):
        tag.decompose()

    blocks: list[str] = []
    seen: set[tuple[str, str]] = set()

    for element in content_root.find_all(BLOCK_TAGS):
        # Skip container elements that themselves wrap other block-level
        # elements, so we don't record the same text twice (once for the
        # wrapper, once for the nested heading/paragraph/etc).
        if element.find(BLOCK_TAGS):
            continue

        text = normalize_whitespace(element.get_text(" ", strip=True))
        if len(text) < 2:
            continue

        key = (element.name, text)
        if key in seen:
            continue
        seen.add(key)
        blocks.append(text)

    return blocks

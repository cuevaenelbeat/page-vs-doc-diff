"""Compare an ordered list of "live page" text blocks against an ordered
list of "uploaded doc" text blocks, and classify the differences.

Blocks are compared as whole units first (to line up unchanged content and
preserve order), then any run of blocks that doesn't line up exactly is
paired off by best-fuzzy-match so we can show a word-level diff for edited
paragraphs, rather than just "old paragraph gone, new paragraph appeared".
"""

from __future__ import annotations

import difflib
import re
from dataclasses import dataclass, field

_PUNCT_RE = re.compile(r"[^\w\s']", re.UNICODE)
_WS_RE = re.compile(r"\s+")

_QUOTE_MAP = str.maketrans({
    "‘": "'", "’": "'", "“": '"', "”": '"',
    "–": "-", "—": "-", " ": " ",
})


def normalize(text: str) -> str:
    text = text.translate(_QUOTE_MAP).lower()
    text = _WS_RE.sub(" ", text).strip()
    text = _PUNCT_RE.sub("", text)
    return text


@dataclass
class Change:
    kind: str  # "modified" | "new"
    old_text: str | None = None
    new_text: str | None = None
    word_diff: list[tuple[str, str]] = field(default_factory=list)


def word_level_diff(old_text: str, new_text: str) -> list[tuple[str, str]]:
    old_words = old_text.split(" ")
    new_words = new_text.split(" ")
    matcher = difflib.SequenceMatcher(None, old_words, new_words, autojunk=False)
    ops: list[tuple[str, str]] = []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            ops.append(("equal", " ".join(old_words[i1:i2])))
        elif tag == "delete":
            ops.append(("delete", " ".join(old_words[i1:i2])))
        elif tag == "insert":
            ops.append(("insert", " ".join(new_words[j1:j2])))
        elif tag == "replace":
            ops.append(("delete", " ".join(old_words[i1:i2])))
            ops.append(("insert", " ".join(new_words[j1:j2])))
    return ops


def _pair_blocks(
    old_slice: list[str], new_slice: list[str], threshold: float
) -> tuple[list[tuple[str, str]], list[str], list[str]]:
    """Greedily pair the most-similar old/new blocks within a small window,
    so an edited paragraph is shown as one modification instead of an
    unrelated deletion plus an unrelated insertion."""
    candidates = []
    for oi, old_block in enumerate(old_slice):
        for ni, new_block in enumerate(new_slice):
            ratio = difflib.SequenceMatcher(
                None, normalize(old_block), normalize(new_block), autojunk=False
            ).ratio()
            candidates.append((ratio, oi, ni))
    candidates.sort(key=lambda item: -item[0])

    used_old: set[int] = set()
    used_new: set[int] = set()
    pairs: list[tuple[str, str]] = []
    for ratio, oi, ni in candidates:
        if ratio < threshold:
            break
        if oi in used_old or ni in used_new:
            continue
        used_old.add(oi)
        used_new.add(ni)
        pairs.append((old_slice[oi], new_slice[ni]))

    leftover_old = [b for i, b in enumerate(old_slice) if i not in used_old]
    leftover_new = [b for i, b in enumerate(new_slice) if i not in used_new]
    return pairs, leftover_old, leftover_new


def diff_blocks(
    page_blocks: list[str], doc_blocks: list[str], match_threshold: float = 0.5
) -> tuple[list[Change], list[str]]:
    """Return (changes, removed) where `changes` covers content that's new
    or modified in the uploaded doc (in doc order), and `removed` lists page
    content that had no counterpart in the doc at all."""

    norm_page = [normalize(b) for b in page_blocks]
    norm_doc = [normalize(b) for b in doc_blocks]

    matcher = difflib.SequenceMatcher(None, norm_page, norm_doc, autojunk=False)

    changes: list[Change] = []
    removed: list[str] = []

    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            continue

        old_slice = page_blocks[i1:i2]
        new_slice = doc_blocks[j1:j2]

        if tag == "delete":
            removed.extend(old_slice)
        elif tag == "insert":
            for new_block in new_slice:
                changes.append(Change("new", new_text=new_block))
        elif tag == "replace":
            pairs, leftover_old, leftover_new = _pair_blocks(old_slice, new_slice, match_threshold)
            for old_block, new_block in pairs:
                changes.append(
                    Change(
                        "modified",
                        old_text=old_block,
                        new_text=new_block,
                        word_diff=word_level_diff(old_block, new_block),
                    )
                )
            removed.extend(leftover_old)
            for new_block in leftover_new:
                changes.append(Change("new", new_text=new_block))

    return changes, removed

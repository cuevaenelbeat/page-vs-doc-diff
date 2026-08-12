"""Pull the actual page copy out of a Databricks-style customer-story
authoring .docx, ignoring instructional/guidance text.

These authoring docs are laid out as tables with columns such as
"Placement | Notes | Content" (column count and header wording vary a bit
section to section). The real page copy always lives in the column headed
"Content", so we detect that column per-table and read from it. Any table
without a detectable header falls back to its last column, since that's
where "Content" almost always ends up in this template.
"""

from __future__ import annotations

import re

from docx import Document

MIN_LEN = 8

HEADER_LABELS = {"placement", "notes", "content", "description", "description/guidance", "guidance"}

# Phrases that mark a line as authoring guidance rather than actual page
# copy, even though it's sitting in the "Content" column (e.g. a row that
# hasn't been filled in yet, or a stray instruction left behind).
GUIDANCE_KEYWORDS = [
    "characters", "sentence case", "title case", "uppercase", "select one",
    "select all", "tbd", "add link", "provided by", "ideally,", "do not",
    "please update", "highly recommended", "if available", "this template",
    "important:", "note:", "guidance", "purpose:", "same across all pages",
    "link to story", "e.g.", "eg.", "up to 5 words", "up to 6 words",
    "shorter is better", "get customer approval", "add link/source",
    "check the box", "type your proposed url", "type partner name",
]


def _clean_line(text: str) -> str:
    text = text.strip()
    text = re.sub(r"^[●•\-\*]\s*", "", text)  # strip bullet markers
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def _is_content_like(text: str) -> bool:
    if len(text) < MIN_LEN:
        return False
    low = text.lower()
    if low in HEADER_LABELS:
        return False
    if re.match(r"^[<>]\s*\d", text):  # "< 60 characters", "> 10 characters"
        return False
    if any(keyword in low for keyword in GUIDANCE_KEYWORDS):
        return False
    if not re.search(r"[A-Za-z0-9]", text):
        return False
    return True


def _dedup_row_cells(row) -> list[str]:
    """Return each row's cell text once, collapsing horizontally merged
    cells (python-docx repeats the same cell object across a merge span)."""
    texts: list[str] = []
    prev_tc = None
    for cell in row.cells:
        if cell._tc is prev_tc:
            continue
        prev_tc = cell._tc
        texts.append(cell.text)
    return texts


def _find_content_column(cells: list[str]) -> int | None:
    for i, text in enumerate(cells):
        if text.strip().lower() == "content":
            return i
    return None


def extract_content_blocks(path: str) -> list[str]:
    """Return an ordered, de-duplicated list of page-copy text blocks found
    in the .docx at `path`."""

    document = Document(path)
    blocks: list[str] = []
    seen: set[str] = set()

    def add(raw_text: str) -> None:
        for line in raw_text.split("\n"):
            cleaned = _clean_line(line)
            if _is_content_like(cleaned) and cleaned not in seen:
                seen.add(cleaned)
                blocks.append(cleaned)

    for table in document.tables:
        content_col: int | None = None
        for row in table.rows:
            cells = _dedup_row_cells(row)
            if not cells:
                continue
            header_col = _find_content_column(cells)
            if header_col is not None:
                content_col = header_col
                continue  # header row itself is not content
            col = content_col if content_col is not None else len(cells) - 1
            col = min(col, len(cells) - 1)
            add(cells[col])

    for paragraph in document.paragraphs:
        add(paragraph.text)

    return blocks

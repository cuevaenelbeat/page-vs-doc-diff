"""Build a .docx change report from a diff_engine.diff_blocks() result."""

from __future__ import annotations

from datetime import datetime

from docx import Document
from docx.enum.text import WD_COLOR_INDEX
from docx.shared import RGBColor

from diff_engine import Change

RED = RGBColor(0xB0, 0x00, 0x00)
GREEN = RGBColor(0x00, 0x6B, 0x2E)


def _add_word_diff_paragraph(document: Document, word_diff: list[tuple[str, str]]) -> None:
    paragraph = document.add_paragraph()
    for tag, text in word_diff:
        if not text:
            continue
        run = paragraph.add_run(text + " ")
        if tag == "delete":
            run.font.strike = True
            run.font.color.rgb = RED
        elif tag == "insert":
            run.font.bold = True
            run.font.color.rgb = GREEN
            run.font.highlight_color = WD_COLOR_INDEX.BRIGHT_GREEN


def build_report(
    url: str,
    changes: list[Change],
    removed: list[str],
    output_path: str,
) -> None:
    modified = [c for c in changes if c.kind == "modified"]
    new = [c for c in changes if c.kind == "new"]

    document = Document()

    document.add_heading("Content Change Report", level=0)

    meta = document.add_paragraph()
    meta.add_run("Live page: ").bold = True
    meta.add_run(url)

    meta2 = document.add_paragraph()
    meta2.add_run("Generated: ").bold = True
    meta2.add_run(datetime.now().strftime("%B %d, %Y %I:%M %p"))

    legend = document.add_paragraph()
    legend.add_run("Legend: ").bold = True
    r = legend.add_run("removed/old text")
    r.font.strike = True
    r.font.color.rgb = RED
    legend.add_run("   ")
    r2 = legend.add_run("added/new text")
    r2.font.bold = True
    r2.font.color.rgb = GREEN
    r2.font.highlight_color = WD_COLOR_INDEX.BRIGHT_GREEN

    summary_bits = [f"{len(modified)} block(s) changed", f"{len(new)} new block(s) in the document"]
    if removed:
        summary_bits.append(f"{len(removed)} block(s) on the live page not found in the document")
    summary = document.add_paragraph()
    summary.add_run("Summary: ").bold = True
    summary.add_run(", ".join(summary_bits) + ".")

    if not modified and not new and not removed:
        document.add_paragraph(
            "No content differences were detected between the live page and the uploaded document."
        )

    if modified:
        document.add_heading("Changed content", level=1)
        for index, change in enumerate(modified, start=1):
            document.add_heading(f"Change {index}", level=2)
            _add_word_diff_paragraph(document, change.word_diff)

    if new:
        document.add_heading("New content (not found on the live page)", level=1)
        note = document.add_paragraph()
        note.add_run(
            "These blocks exist in the uploaded document but had no close match on the live "
            "page. They may be genuinely new copy, or content the page renders dynamically "
            "(e.g. via client-side JavaScript) that this tool couldn't see in the raw HTML."
        ).italic = True
        for change in new:
            paragraph = document.add_paragraph(style="List Bullet")
            run = paragraph.add_run(change.new_text)
            run.font.bold = True
            run.font.color.rgb = GREEN
            run.font.highlight_color = WD_COLOR_INDEX.BRIGHT_GREEN

    if removed:
        document.add_heading("On the live page but not in the document", level=1)
        note = document.add_paragraph()
        note.add_run(
            "Review these manually — they may be unchanged content the extraction missed, or "
            "content that was actually removed."
        ).italic = True
        for text in removed:
            paragraph = document.add_paragraph(style="List Bullet")
            run = paragraph.add_run(text)
            run.font.strike = True
            run.font.color.rgb = RED

    document.save(output_path)

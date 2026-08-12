import tempfile
from pathlib import Path

import streamlit as st

from diff_engine import diff_blocks
from docx_extract import extract_content_blocks
from report_builder import build_report
from scraper import FetchError, fetch_page_blocks

st.set_page_config(page_title="Page vs. Doc Content Diff", page_icon="📝", layout="centered")

st.title("📝 Page vs. Doc Content Diff")
st.write(
    "Paste a live Databricks customer-story URL and upload the revised .docx. "
    "This tool compares the two and hands back a Word doc highlighting exactly "
    "what copy changed."
)

with st.form("compare_form"):
    url = st.text_input("Live page URL", placeholder="https://www.databricks.com/customers/...")
    uploaded_file = st.file_uploader("Revised .docx", type=["docx"])
    with st.expander("Advanced options"):
        threshold = st.slider(
            "Match sensitivity",
            min_value=0.30,
            max_value=0.90,
            value=0.50,
            step=0.05,
            help=(
                "How similar two blocks of text must be to be treated as the same "
                "paragraph, just edited. Lower catches more edits but risks pairing "
                "unrelated blocks; higher is stricter and reports more as new/removed."
            ),
        )
    submitted = st.form_submit_button("Compare", type="primary")

if submitted:
    if not url or not uploaded_file:
        st.error("Please provide both a URL and a .docx file.")
        st.stop()

    with st.spinner("Fetching the live page..."):
        try:
            page_blocks = fetch_page_blocks(url)
        except FetchError as exc:
            st.error(str(exc))
            st.stop()

    if not page_blocks:
        st.error("Couldn't find any readable text content on that page. Double-check the URL.")
        st.stop()

    with st.spinner("Reading the uploaded document..."):
        tmp_dir = Path(tempfile.mkdtemp(prefix="page-vs-doc-"))
        doc_path = tmp_dir / "uploaded.docx"
        doc_path.write_bytes(uploaded_file.getvalue())
        try:
            doc_blocks = extract_content_blocks(str(doc_path))
        except Exception as exc:  # noqa: BLE001 - surface any python-docx parse error to the user
            st.error(f"Couldn't read that .docx file: {exc}")
            st.stop()

    if not doc_blocks:
        st.error(
            "Couldn't find any content blocks in the uploaded document. Make sure it follows "
            "the customer-story authoring template (tables with a 'Content' column)."
        )
        st.stop()

    with st.spinner("Comparing content..."):
        changes, removed = diff_blocks(page_blocks, doc_blocks, match_threshold=threshold)

    modified = [c for c in changes if c.kind == "modified"]
    new = [c for c in changes if c.kind == "new"]

    col1, col2, col3 = st.columns(3)
    col1.metric("Changed", len(modified))
    col2.metric("New", len(new))
    col3.metric("On page, not in doc", len(removed))

    if not changes and not removed:
        st.success("No differences detected — the document matches the live page.")
    else:
        st.subheader("Preview")
        preview_limit = 15
        for change in modified[:preview_limit]:
            with st.container(border=True):
                st.markdown(f"**Old:** {change.old_text}")
                st.markdown(f"**New:** {change.new_text}")
        for change in new[:preview_limit]:
            with st.container(border=True):
                st.markdown(f"**New content:** {change.new_text}")
        shown = min(preview_limit, len(modified)) + min(preview_limit, len(new))
        total = len(modified) + len(new)
        if total > shown:
            st.caption(f"...and {total - shown} more. See the full report in the downloaded file.")

    report_path = tmp_dir / "content-change-report.docx"
    build_report(url, changes, removed, str(report_path))

    st.download_button(
        "⬇️ Download change report (.docx)",
        data=report_path.read_bytes(),
        file_name="content-change-report.docx",
        mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )

st.divider()
with st.expander("How this works / limitations"):
    st.markdown(
        """
- **Live page**: fetched with a plain HTTP request and parsed for headings, paragraphs,
  list items, and quotes inside `<main>`. Navigation, footer, and script content are
  stripped out. Content that's rendered client-side by JavaScript (rather than present
  in the initial HTML) won't be seen.
- **Uploaded doc**: read with `python-docx`. For each table, the column headed
  "Content" is treated as page copy; instructional/guidance text (character counts,
  "Sentence case", etc.) is filtered out heuristically.
- **Matching**: blocks are aligned in order; near-identical blocks are treated as the
  same paragraph and diffed word-by-word, blocks with no reasonable match are flagged
  as new, and page content with no counterpart in the doc is flagged separately.
- This is a best-effort tool, not a legal diff — always skim the report before treating
  it as final.
        """
    )

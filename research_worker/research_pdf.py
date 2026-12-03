"""PDF renderer for research reports.

Converts structured markdown (with citations) into a scientific-article-style
PDF using weasyprint. The markdown is first converted to HTML, wrapped in a
styled template, then rendered to PDF bytes.
"""

import base64
import logging
import re
from datetime import datetime, timezone
from typing import Any

import markdown
from weasyprint import HTML

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# CSS — scientific article layout
# ---------------------------------------------------------------------------

_ARTICLE_CSS = """
@page {
    size: letter;
    margin: 1in 1in 1.2in 1in;
    @bottom-center {
        content: "Page " counter(page) " of " counter(pages);
        font-size: 9px;
        color: #666;
        font-family: "Helvetica Neue", Arial, sans-serif;
    }
    @bottom-right {
        content: "Seer Intel Research";
        font-size: 9px;
        color: #999;
        font-family: "Helvetica Neue", Arial, sans-serif;
    }
}

body {
    font-family: "Georgia", "Times New Roman", serif;
    font-size: 11pt;
    line-height: 1.6;
    color: #1a1a1a;
    max-width: 100%;
}

/* Title block */
.title-block {
    text-align: center;
    margin-bottom: 32px;
    padding-bottom: 16px;
    border-bottom: 2px solid #333;
}
.title-block h1 {
    font-size: 20pt;
    font-weight: bold;
    margin: 0 0 8px 0;
    color: #111;
    line-height: 1.3;
}
.title-block .meta {
    font-size: 10pt;
    color: #555;
    font-family: "Helvetica Neue", Arial, sans-serif;
}
.title-block .meta .label {
    font-weight: 600;
    color: #333;
}

/* Abstract */
.abstract {
    background: #f8f8f8;
    border-left: 3px solid #555;
    padding: 12px 16px;
    margin: 20px 0 28px 0;
    font-size: 10pt;
}
.abstract strong {
    font-size: 11pt;
    display: block;
    margin-bottom: 4px;
}

/* Section headers */
h2 {
    font-size: 14pt;
    font-weight: bold;
    color: #222;
    margin-top: 28px;
    margin-bottom: 10px;
    border-bottom: 1px solid #ccc;
    padding-bottom: 4px;
}
h3 {
    font-size: 12pt;
    font-weight: bold;
    color: #333;
    margin-top: 20px;
    margin-bottom: 8px;
}
h4 {
    font-size: 11pt;
    font-weight: bold;
    color: #444;
    margin-top: 14px;
    margin-bottom: 6px;
}

/* Body text */
p { margin: 0 0 10px 0; text-align: justify; }
ul, ol { margin: 0 0 10px 0; padding-left: 24px; }
li { margin-bottom: 4px; }

/* Inline citation markers */
sup.cite {
    font-size: 8pt;
    color: #0055aa;
    font-family: "Helvetica Neue", Arial, sans-serif;
    font-weight: 600;
}
a.cite-link {
    color: #0055aa;
    text-decoration: none;
    font-size: 8pt;
    font-weight: 600;
}

/* Bibliography */
.bibliography {
    margin-top: 36px;
    padding-top: 12px;
    border-top: 2px solid #333;
}
.bibliography h2 {
    border-bottom: none;
    margin-bottom: 16px;
}
.bib-entry {
    font-size: 9.5pt;
    margin-bottom: 8px;
    padding-left: 28px;
    text-indent: -28px;
    line-height: 1.4;
    color: #333;
}
.bib-entry .bib-num {
    font-weight: 700;
    color: #0055aa;
    margin-right: 4px;
}
.bib-entry .bib-title {
    font-style: italic;
}
.bib-entry .bib-source {
    color: #666;
    font-size: 9pt;
}
.bib-entry a {
    color: #0055aa;
    text-decoration: none;
    word-break: break-all;
    font-size: 8.5pt;
}

/* Tables */
table {
    border-collapse: collapse;
    width: 100%;
    margin: 12px 0;
    font-size: 10pt;
}
th, td {
    border: 1px solid #ccc;
    padding: 6px 10px;
    text-align: left;
}
th {
    background: #f0f0f0;
    font-weight: 600;
}

/* Code/technical terms */
code {
    font-family: "Courier New", monospace;
    font-size: 9.5pt;
    background: #f4f4f4;
    padding: 1px 4px;
    border-radius: 2px;
}

/* Disclaimer footer */
.disclaimer {
    margin-top: 32px;
    padding-top: 8px;
    border-top: 1px solid #ddd;
    font-size: 8pt;
    color: #999;
    font-family: "Helvetica Neue", Arial, sans-serif;
    font-style: italic;
}
"""


def _build_bibliography_html(sources: list[dict[str, Any]]) -> str:
    """Build a numbered bibliography section from source metadata."""
    if not sources:
        return ""

    lines = ['<div class="bibliography">', "<h2>References</h2>"]
    for i, src in enumerate(sources, 1):
        title = src.get("title", "Untitled")
        url = src.get("url", src.get("doi", ""))
        authors = src.get("authors", [])
        year = src.get("year", "")
        source_type = src.get("source", "")
        source_api = src.get("source_api", "")

        parts = [f'<span class="bib-num">[{i}]</span>']

        if authors:
            author_str = ", ".join(authors[:4])
            if len(authors) > 4:
                author_str += " et al."
            parts.append(f"{author_str}.")

        parts.append(f'<span class="bib-title">{title}</span>.')

        if year:
            parts.append(f"({year}).")

        origin = source_api or source_type
        if origin:
            parts.append(f'<span class="bib-source">[{origin}]</span>')

        if url:
            parts.append(f'<a href="{url}">{url}</a>')

        lines.append(f'<p class="bib-entry">{" ".join(parts)}</p>')

    lines.append("</div>")
    return "\n".join(lines)


def _build_title_block(
    title: str, topic: str, question: str, source_count: int, date: str
) -> str:
    return f"""<div class="title-block">
<h1>{title}</h1>
<div class="meta">
<span class="label">Research Question:</span> {question}<br/>
<span class="label">Date:</span> {date} &nbsp;|&nbsp;
<span class="label">Sources Analyzed:</span> {source_count} &nbsp;|&nbsp;
<span class="label">Prepared by:</span> Seer Intel Knowledge Research Engine
</div>
</div>"""


def render_research_pdf(
    *,
    synthesized_markdown: str,
    title: str,
    topic: str,
    question: str,
    sources: list[dict[str, Any]],
    source_count: int,
) -> bytes:
    """Render a research report as a PDF.

    Args:
        synthesized_markdown: The report body in markdown (with [N] citation markers).
        title: Report title.
        topic: Research topic.
        question: Research question.
        sources: List of source dicts for bibliography.
        source_count: Total sources analyzed.

    Returns:
        PDF file as bytes.
    """
    date_str = datetime.now(timezone.utc).strftime("%B %d, %Y")

    body_html = markdown.markdown(
        synthesized_markdown,
        extensions=["tables", "smarty"],
    )

    # Convert [N] citation markers to styled superscript links
    body_html = re.sub(
        r"\[(\d+)\]",
        r'<sup class="cite">[\1]</sup>',
        body_html,
    )

    title_block = _build_title_block(title, topic, question, source_count, date_str)
    bibliography = _build_bibliography_html(sources)

    disclaimer = (
        '<div class="disclaimer">'
        "This report was generated by the Seer Intel Knowledge Research Engine. "
        "It synthesizes information from company documents, web sources, and academic "
        "databases. Verify critical findings before making business decisions."
        "</div>"
    )

    full_html = f"""<!DOCTYPE html>
<html>
<head><meta charset="utf-8"/><style>{_ARTICLE_CSS}</style></head>
<body>
{title_block}
{body_html}
{bibliography}
{disclaimer}
</body>
</html>"""

    pdf_bytes = HTML(string=full_html).write_pdf()
    logger.info(
        "Rendered research PDF: %s (%d bytes, %d sources)",
        title[:80],
        len(pdf_bytes),
        len(sources),
    )
    return pdf_bytes


def render_research_pdf_b64(**kwargs) -> str:
    """Render PDF and return as base64 string."""
    pdf_bytes = render_research_pdf(**kwargs)
    return base64.b64encode(pdf_bytes).decode("ascii")

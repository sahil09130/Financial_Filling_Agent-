"""Docling documents -> chunks with metadata."""

import re
from collections.abc import Iterable

from docling_core.types.doc import (
    DocItemLabel,
    DoclingDocument,
    SectionHeaderItem,
    TableItem,
    TextItem,
)

from filing_agent.models import Basis, Chunk

FURNITURE = {DocItemLabel.PAGE_HEADER, DocItemLabel.PAGE_FOOTER}
# Headings that continue a set of financial statements, so they keep its basis.
STATEMENT_HEADING = re.compile(
    r"notes?\b|balance sheet|statement|cash flow|profit and loss|schedule|^\d+(\.\d+)*[.\s]",
    re.IGNORECASE,
)
UNIT = re.compile(r"(?:INR|₹|Rs\.?)\s*(?:in\s+)?(crore|lakh|million|billion)", re.IGNORECASE)


def fiscal_year(stem: str) -> str:
    """`infosys_fy2025` -> `FY2024-25`."""
    match = re.fullmatch(r"[a-z]+_fy(\d{4})", stem)
    if not match:
        raise ValueError(f"Expected a name like infosys_fy2025.pdf, got {stem!r}")
    end = int(match[1])
    return f"FY{end - 1}-{end % 100:02d}"


def detect_basis(heading: str, current: Basis) -> Basis:
    """A heading that names a basis sets it; statement headings after it inherit it."""
    lowered = heading.lower()
    consolidated, standalone = "consolidated" in lowered, "standalone" in lowered
    if consolidated and standalone:
        return "unknown"
    if consolidated:
        return "consolidated"
    if standalone:
        return "standalone"
    return current if STATEMENT_HEADING.search(heading) else "unknown"


def split_text(text: str, limit: int) -> list[str]:
    """Split at line breaks, or at spaces for one very long line."""
    parts: list[str] = []
    while len(text) > limit:
        cut = text.rfind("\n", 0, limit)
        if cut <= 0:
            cut = text.rfind(" ", 0, limit)
        if cut <= 0:
            cut = limit
        parts.append(text[:cut].strip())
        text = text[cut:].strip()
    return [p for p in [*parts, text] if p]


def split_table(markdown: str, context: str, limit: int) -> list[str]:
    """Split between rows, repeating the context line and column headers in every part."""
    lines = markdown.strip().split("\n")
    head = "\n".join([context, *lines[:2]])
    parts: list[str] = []
    rows: list[str] = []
    for row in lines[2:]:
        if rows and len("\n".join([head, *rows, row])) > limit:
            parts.append("\n".join([head, *rows]))
            rows = []
        rows.append(row)
    parts.append("\n".join([head, *rows]))
    return parts


def printed_pages(doc: DoclingDocument) -> dict[int, str]:
    """Page numbers printed in headers or footers, where Docling read them."""
    return {
        item.prov[0].page_no: item.text.strip()
        for item in doc.texts
        if item.label in FURNITURE and item.prov and item.text.strip().isdigit()
    }


def chunk_documents(
    docs: Iterable[DoclingDocument], stem: str, limit: int, table_chunks: bool = True
) -> list[Chunk]:
    """Chunk page batches in order. Section and basis carry across batches."""
    company, year = stem.split("_")[0].title(), fiscal_year(stem)
    chunks: list[Chunk] = []
    section, basis = "", "unknown"
    buffer: list[str] = []
    buffer_page = 0
    units: dict[int, str] = {}  # last money unit mentioned on each page
    printed: dict[int, str] = {}

    def add(parts: list[str], page: int, kind: str) -> None:
        for part in parts:
            chunks.append(
                Chunk(
                    id=f"{stem}-{len(chunks):05d}",
                    company=company,
                    year=year,
                    document=f"{stem}.pdf",
                    page=page,
                    printed_page=printed.get(page),
                    section=section,
                    type=kind,
                    basis=basis,
                    text=part,
                )
            )

    def flush() -> None:
        if buffer:
            add(split_text("\n".join(buffer), limit), buffer_page, "text")
            buffer.clear()

    for doc in docs:
        printed.update(printed_pages(doc))
        for item, _ in doc.iterate_items():
            if not isinstance(item, TextItem | TableItem) or not item.prov:
                continue
            if item.label in FURNITURE:
                continue
            page = item.prov[0].page_no
            if isinstance(item, TextItem) and (found := UNIT.search(item.text)):
                units[page] = found[1].lower()
            if isinstance(item, SectionHeaderItem):
                flush()
                section = item.text.strip()
                basis = detect_basis(section, basis)
                continue
            if isinstance(item, TableItem):
                flush()
                markdown = item.export_to_markdown(doc)
                if not table_chunks:
                    add(split_text(markdown, limit), page, "table")
                    continue
                named = UNIT.search(markdown)
                unit = named[1].lower() if named else units.get(page)
                context = " | ".join(
                    part
                    for part in (
                        f"{company} {year}",
                        section,
                        basis if basis != "unknown" else "",
                        f"amounts in INR {unit}" if unit else "",
                    )
                    if part
                )
                add(split_table(markdown, context, limit), page, "table")
                continue
            # A chunk never spans two pages, so its citation is exact.
            if buffer and (page != buffer_page or len("\n".join([*buffer, item.text])) > limit):
                flush()
            buffer_page = page
            buffer.append(item.text)
    flush()
    return chunks

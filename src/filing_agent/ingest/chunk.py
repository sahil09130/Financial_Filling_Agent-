"""Docling documents -> chunks with metadata. This is the phase 1 baseline chunker."""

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


def fiscal_year(stem: str) -> str:
    """`infosys_fy2025` -> `FY2024-25`."""
    match = re.fullmatch(r"[a-z]+_fy(\d{4})", stem)
    if not match:
        raise ValueError(f"Expected a name like infosys_fy2025.pdf, got {stem!r}")
    end = int(match[1])
    return f"FY{end - 1}-{end % 100:02d}"


def detect_basis(heading: str, current: Basis) -> Basis:
    """Carry the basis forward until a heading names one."""
    lowered = heading.lower()
    consolidated, standalone = "consolidated" in lowered, "standalone" in lowered
    if consolidated and standalone:
        return "unknown"
    if consolidated:
        return "consolidated"
    if standalone:
        return "standalone"
    return current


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


def printed_pages(doc: DoclingDocument) -> dict[int, str]:
    """Page numbers printed in headers or footers, where Docling read them."""
    return {
        item.prov[0].page_no: item.text.strip()
        for item in doc.texts
        if item.label in FURNITURE and item.prov and item.text.strip().isdigit()
    }


def chunk_documents(docs: Iterable[DoclingDocument], stem: str, limit: int) -> list[Chunk]:
    """Chunk page batches in order. Section and basis carry across batches."""
    company, year = stem.split("_")[0].title(), fiscal_year(stem)
    chunks: list[Chunk] = []
    section, basis = "", "unknown"
    buffer: list[str] = []
    buffer_page = 0
    printed: dict[int, str] = {}

    def add(text: str, page: int, kind: str) -> None:
        for part in split_text(text, limit):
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
            add("\n".join(buffer), buffer_page, "text")
            buffer.clear()

    for doc in docs:
        printed.update(printed_pages(doc))
        for item, _ in doc.iterate_items():
            if not isinstance(item, TextItem | TableItem) or not item.prov:
                continue
            if item.label in FURNITURE:
                continue
            page = item.prov[0].page_no
            if isinstance(item, SectionHeaderItem):
                flush()
                section = item.text.strip()
                basis = detect_basis(section, basis)
                continue
            if isinstance(item, TableItem):
                flush()
                add(item.export_to_markdown(doc), page, "table")
                continue
            # A chunk never spans two pages, so its citation is exact.
            if buffer and (page != buffer_page or len("\n".join([*buffer, item.text])) > limit):
                flush()
            buffer_page = page
            buffer.append(item.text)
    flush()
    return chunks

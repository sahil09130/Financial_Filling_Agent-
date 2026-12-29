import pytest
from docling_core.types.doc import (
    BoundingBox,
    DocItemLabel,
    DoclingDocument,
    ProvenanceItem,
    TableCell,
    TableData,
)

from filing_agent.ingest.chunk import (
    chunk_documents,
    detect_basis,
    fiscal_year,
    split_table,
    split_text,
)


def prov(page: int) -> ProvenanceItem:
    return ProvenanceItem(page_no=page, bbox=BoundingBox(l=0, t=0, r=1, b=1), charspan=(0, 1))


def make_doc() -> DoclingDocument:
    """Made-up content: it tests structure, not real figures."""
    doc = DoclingDocument(name="fixture")
    doc.add_heading("Consolidated financial statements", prov=prov(3))
    doc.add_text(DocItemLabel.TEXT, "Text on page three.", prov=prov(3))
    doc.add_text(DocItemLabel.TEXT, "Text on page four.", prov=prov(4))
    cells = [
        TableCell(
            text=text,
            start_row_offset_idx=row,
            end_row_offset_idx=row + 1,
            start_col_offset_idx=col,
            end_col_offset_idx=col + 1,
        )
        for (row, col), text in {(0, 0): "Item", (0, 1): "Value", (1, 0): "A", (1, 1): "1"}.items()
    ]
    doc.add_table(TableData(table_cells=cells, num_rows=2, num_cols=2), prov=prov(4))
    doc.add_text(DocItemLabel.PAGE_FOOTER, "2", prov=prov(4))
    return doc


def test_chunks_keep_page_type_section_and_basis() -> None:
    chunks = chunk_documents([make_doc()], "infosys_fy2025", limit=500)

    assert [(c.page, c.type) for c in chunks] == [(3, "text"), (4, "text"), (4, "table")]
    assert {c.section for c in chunks} == {"Consolidated financial statements"}
    assert {c.basis for c in chunks} == {"consolidated"}
    assert {c.year for c in chunks} == {"FY2024-25"}
    assert chunks[0].printed_page is None
    assert chunks[2].printed_page == "2"
    assert "Value" in chunks[2].text
    assert len({c.id for c in chunks}) == 3


def test_fiscal_year() -> None:
    assert fiscal_year("infosys_fy2024") == "FY2023-24"
    with pytest.raises(ValueError):
        fiscal_year("annual-report")


def test_detect_basis_carries_forward() -> None:
    assert detect_basis("Notes", "standalone") == "standalone"
    assert detect_basis("Consolidated balance sheet", "standalone") == "consolidated"
    assert detect_basis("Standalone and consolidated results", "standalone") == "unknown"


def test_basis_does_not_leak_into_unrelated_sections() -> None:
    assert detect_basis("Our people and dividend", "standalone") == "unknown"
    assert detect_basis("2.1 Property, plant and equipment", "standalone") == "standalone"


def test_split_table_repeats_context_and_header() -> None:
    markdown = "| Item | Value |\n|---|---|\n" + "\n".join(f"| row{i} | {i} |" for i in range(20))
    parts = split_table(markdown, "Company FY | INR crore", limit=100)

    assert len(parts) > 1
    assert all(p.startswith("Company FY | INR crore\n| Item | Value |\n|---|---|") for p in parts)
    assert sum(p.count("| row") for p in parts) == 20


def test_split_text_respects_limit_and_keeps_words() -> None:
    text = "alpha beta gamma\ndelta epsilon " * 20
    parts = split_text(text, 40)

    assert all(len(part) <= 40 for part in parts)
    assert " ".join(parts).split() == text.split()

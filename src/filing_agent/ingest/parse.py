"""PDF -> Docling documents, parsed in page batches and cached as JSON."""

import hashlib
import time
from collections.abc import Iterator
from pathlib import Path

import pypdfium2
from docling.datamodel.base_models import ConversionStatus, InputFormat
from docling.datamodel.pipeline_options import PdfPipelineOptions
from docling.document_converter import DocumentConverter, PdfFormatOption
from docling_core.types.doc import DoclingDocument


def page_count(pdf: Path) -> int:
    document = pypdfium2.PdfDocument(pdf)
    try:
        return len(document)
    finally:
        document.close()


def batches(first: int, last: int, size: int) -> list[tuple[int, int]]:
    """Inclusive page ranges covering first..last."""
    return [(start, min(start + size - 1, last)) for start in range(first, last + 1, size)]


def cache_dir(pdf: Path, processed_dir: Path) -> Path:
    """Keyed by file content, so a replaced PDF is parsed again."""
    with pdf.open("rb") as handle:
        digest = hashlib.file_digest(handle, "sha256").hexdigest()[:8]
    return processed_dir / f"{pdf.stem}-{digest}"


def make_converter() -> DocumentConverter:
    options = PdfPipelineOptions()
    options.do_ocr = False  # the annual reports have a text layer
    options.do_table_structure = True
    return DocumentConverter(
        format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=options)}
    )


def parse_pdf(
    pdf: Path, processed_dir: Path, first: int, last: int, batch_size: int
) -> Iterator[DoclingDocument]:
    """Yield one document per page batch, in page order."""
    out = cache_dir(pdf, processed_dir)
    out.mkdir(parents=True, exist_ok=True)
    converter: DocumentConverter | None = None
    for start, end in batches(first, last, batch_size):
        cached = out / f"pages_{start:04d}_{end:04d}.json"
        if cached.exists():
            yield DoclingDocument.load_from_json(cached)
            continue
        converter = converter or make_converter()
        began = time.perf_counter()
        result = converter.convert(pdf, page_range=(start, end))
        # A partly converted batch would silently lose pages, so do not cache it.
        if result.status != ConversionStatus.SUCCESS:
            raise RuntimeError(f"{pdf.name} pages {start}-{end}: {result.status}, {result.errors}")
        partial = cached.with_suffix(".tmp")
        result.document.save_as_json(partial)
        partial.replace(cached)
        print(f"  parsed pages {start}-{end} in {time.perf_counter() - began:.0f}s", flush=True)
        yield result.document

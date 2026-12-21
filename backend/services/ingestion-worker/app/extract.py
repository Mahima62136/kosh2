"""Turns a stored file into plain text.

PDF pages with almost no text layer are treated as scans and read with OCR (Tesseract). If OCR cannot run,
the file is retried rather than silently producing no text. A file with no readable text at all is rejected."""

import pymupdf

from app.errors import ExtractionFailed, OcrUnavailable, UnsupportedContentType

PDF = "application/pdf"
PLAIN_TEXT = "text/plain"
CSV = "text/csv"
TEXT_TYPES = {PLAIN_TEXT, CSV}
SUPPORTED = {PDF, *TEXT_TYPES}

# A page with fewer characters than this is assumed to be a scan.
MIN_CHARS_PER_PAGE = 20
OCR_DPI = 300


def _ocr_page(page) -> str:
    try:
        textpage = page.get_textpage_ocr(language="eng", dpi=OCR_DPI, full=True)
    except (RuntimeError, ValueError) as exc:  # pymupdf reports a missing or broken Tesseract this way
        raise OcrUnavailable("OCR engine is not available") from exc
    return page.get_text(textpage=textpage)


def _pdf_text(data: bytes) -> str:
    try:
        doc = pymupdf.open(stream=data, filetype="pdf")
    except Exception as exc:  # pymupdf raises several error types for broken files
        raise ExtractionFailed("could not read the PDF") from exc
    with doc:
        parts = []
        for page in doc:
            text = page.get_text()
            if len(text.strip()) < MIN_CHARS_PER_PAGE:
                text = _ocr_page(page)
            parts.append(text)
    result = "\n".join(parts).strip()
    if not result:
        raise ExtractionFailed("no readable text, even after OCR")
    return result


def extract_text(content_type: str, data: bytes) -> str:
    if content_type == PDF:
        return _pdf_text(data)
    if content_type in TEXT_TYPES:
        try:
            text = data.decode("utf-8-sig")  # -sig drops a byte-order mark, which Excel and PowerShell add
        except UnicodeDecodeError as exc:
            raise ExtractionFailed("text file is not UTF-8") from exc
        if not text.strip():
            raise ExtractionFailed("text file is empty")
        return text
    raise UnsupportedContentType(content_type)

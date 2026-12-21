import shutil

import pymupdf
import pytest

from app import extract
from app.errors import ExtractionFailed, OcrUnavailable, UnsupportedContentType
from app.extract import extract_text

requires_tesseract = pytest.mark.skipif(shutil.which("tesseract") is None, reason="needs the Tesseract binary")


def make_pdf(text: str) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), text)
    data = doc.tobytes()
    doc.close()
    return data


def make_scanned_pdf(text: str) -> bytes:
    """A PDF whose only content is a picture of the text, with no text layer, like a scan."""
    source = pymupdf.open()
    page = source.new_page()
    page.insert_text((72, 120), text, fontsize=28)
    pixmap = page.get_pixmap(dpi=300)
    scan = pymupdf.open()
    scan_page = scan.new_page()
    scan_page.insert_image(scan_page.rect, pixmap=pixmap)
    data = scan.tobytes()
    source.close()
    scan.close()
    return data


def test_pdf_text_is_extracted():
    assert "Section 80C" in extract_text("application/pdf", make_pdf("Section 80C limit"))


def test_plain_utf8_text_is_extracted():
    assert extract_text("text/plain", "₹5,00,000 invested".encode("utf-8")) == "₹5,00,000 invested"


def test_broken_pdf_is_an_extraction_failure():
    with pytest.raises(ExtractionFailed):
        extract_text("application/pdf", b"not a pdf at all")


def test_non_utf8_text_is_an_extraction_failure():
    with pytest.raises(ExtractionFailed):
        extract_text("text/plain", b"\xff\xfe\x00bad")


def test_csv_is_read_as_text():
    assert extract_text("text/csv", b"date,amount\n2026-01-01,100.00\n").startswith("date,amount")


def test_csv_with_a_byte_order_mark_is_read_without_it():
    text = extract_text("text/csv", b"\xef\xbb\xbfdate,description,debit,credit,balance\n")
    assert text.startswith("date,description")


def test_blank_text_file_is_an_extraction_failure():
    with pytest.raises(ExtractionFailed):
        extract_text("text/plain", b"   \n  ")


def test_unsupported_type_is_refused():
    with pytest.raises(UnsupportedContentType):
        extract_text("image/png", b"\x89PNG")


@requires_tesseract
def test_scanned_pdf_is_read_with_ocr():
    text = extract_text("application/pdf", make_scanned_pdf("STATEMENT"))
    assert "STATEMENT" in text.upper()


def test_scanned_page_with_no_text_found_is_rejected_not_silently_empty(monkeypatch):
    monkeypatch.setattr(extract, "_ocr_page", lambda page: "")
    with pytest.raises(ExtractionFailed):
        extract_text("application/pdf", make_scanned_pdf("x"))


def test_missing_ocr_engine_is_a_transient_failure(monkeypatch):
    def unavailable(self, **kwargs):
        raise RuntimeError("no OCR engine")

    monkeypatch.setattr(pymupdf.Page, "get_textpage_ocr", unavailable)
    with pytest.raises(OcrUnavailable):
        extract_text("application/pdf", make_scanned_pdf("x"))

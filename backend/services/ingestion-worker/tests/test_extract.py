import pymupdf
import pytest

from app.extract import ExtractionFailed, UnsupportedContentType, extract_text


def make_pdf(text: str) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), text)
    data = doc.tobytes()
    doc.close()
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


def test_unsupported_type_is_refused():
    with pytest.raises(UnsupportedContentType):
        extract_text("image/png", b"\x89PNG")

"""Turns a stored file into plain text. Only PDF and UTF-8 text are supported in this slice."""

import pymupdf

PDF = "application/pdf"
PLAIN_TEXT = "text/plain"
SUPPORTED = {PDF, PLAIN_TEXT}


class UnsupportedContentType(ValueError):
    pass


class ExtractionFailed(ValueError):
    pass


def extract_text(content_type: str, data: bytes) -> str:
    if content_type == PDF:
        try:
            with pymupdf.open(stream=data, filetype="pdf") as doc:
                return "\n".join(page.get_text() for page in doc)
        except Exception as exc:  # pymupdf raises several error types for broken files
            raise ExtractionFailed("could not read the PDF") from exc
    if content_type == PLAIN_TEXT:
        try:
            return data.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ExtractionFailed("text file is not UTF-8") from exc
    raise UnsupportedContentType(content_type)

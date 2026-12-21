"""Failure classes. The consumer uses them to decide between retrying and dead-lettering.

PermanentError: the input is bad and will stay bad. Rejected at once, straight to the dead-letter queue.
Anything else (a storage outage, a missing OCR engine) is treated as transient. It is retried, and after
RETRIES attempts the broker dead-letters it, so the failure stays visible instead of being dropped."""


class PermanentError(ValueError):
    pass


class IntegrityError(PermanentError):
    """The stored bytes do not match the sha256 in the event. The file is not processed."""


class UnsupportedContentType(PermanentError):
    pass


class ExtractionFailed(PermanentError):
    pass


class MissingObject(PermanentError):
    """The event points at a file that is not in the object store."""


class OcrUnavailable(RuntimeError):
    """The OCR engine (Tesseract) is not installed or cannot run. Infrastructure, so it is retried."""

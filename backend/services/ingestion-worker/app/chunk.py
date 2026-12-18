"""Splits text into overlapping chunks, preferring to break at whitespace so words are not cut in half."""


def chunk_text(text: str, size: int = 1000, overlap: int = 150) -> list[str]:
    if size <= 0:
        raise ValueError("size must be positive")
    if not 0 <= overlap < size:
        raise ValueError("overlap must be >= 0 and smaller than size")
    text = " ".join(text.split())  # collapse runs of whitespace, including newlines from PDFs
    if not text:
        return []
    chunks: list[str] = []
    start = 0
    while start < len(text):
        end = min(start + size, len(text))
        if end < len(text):
            cut = text.rfind(" ", start + overlap, end)  # break at a space if one exists late enough
            if cut > start:
                end = cut
        chunks.append(text[start:end].strip())
        if end >= len(text):
            break
        start = max(end - overlap, start + 1)
        # Overlap can land mid-word. Move forward to the next word start so no chunk begins with a fragment.
        if start > 0 and text[start - 1] != " ":
            space = text.find(" ", start)
            if space == -1:
                break
            start = space + 1
    return [c for c in chunks if c]

import pytest

from app.chunk import chunk_text


def test_short_text_is_one_chunk():
    assert chunk_text("hello world", size=100, overlap=10) == ["hello world"]


def test_empty_text_gives_no_chunks():
    assert chunk_text("   \n  ", size=100, overlap=10) == []


def test_chunks_respect_size_and_never_cut_words():
    words = " ".join(f"word{i}" for i in range(400))
    chunks = chunk_text(words, size=200, overlap=30)
    assert len(chunks) > 1
    assert all(len(c) <= 200 for c in chunks)
    vocabulary = set(words.split())
    assert all(set(c.split()) <= vocabulary for c in chunks)  # no half-words


def test_overlap_repeats_text_between_neighbours():
    words = " ".join(f"w{i:04d}" for i in range(300))
    chunks = chunk_text(words, size=120, overlap=30)
    assert any(chunks[i].split()[-1] in chunks[i + 1] for i in range(len(chunks) - 1))


def test_bad_parameters_are_refused():
    with pytest.raises(ValueError):
        chunk_text("x", size=0, overlap=0)
    with pytest.raises(ValueError):
        chunk_text("x", size=10, overlap=10)

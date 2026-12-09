import pytest
from app.ingest.chunker import chunk_text


def test_chunk_round_trip():
    text = "This is a test document. " * 50
    chunks = chunk_text(text, size=100, overlap=20)
    for chunk in chunks:
        assert text[chunk["start"]:chunk["end"]] == chunk["text"]


def test_short_text_single_chunk():
    text = "Short text."
    chunks = chunk_text(text, size=800, overlap=150)
    assert len(chunks) == 1
    assert chunks[0]["text"] == text
    assert chunks[0]["start"] == 0
    assert chunks[0]["end"] == len(text)


def test_unicode_and_newlines():
    text = "Line 1\nLine 2\nLine 3\n" + "αβγδε " * 100
    chunks = chunk_text(text, size=200, overlap=50)
    for chunk in chunks:
        assert text[chunk["start"]:chunk["end"]] == chunk["text"]


def test_overlap():
    text = "A" * 1000
    chunks = chunk_text(text, size=200, overlap=50)
    assert len(chunks) > 1
    for i in range(len(chunks) - 1):
        assert chunks[i]["end"] - chunks[i+1]["start"] == 50


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
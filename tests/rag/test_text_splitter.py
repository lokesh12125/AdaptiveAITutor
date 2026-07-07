from rag.text_splitter import chunk_text


def test_chunk_text_keeps_short_text_together():
    chunks = chunk_text("Photosynthesis uses sunlight.\n\nIt produces glucose.")

    assert chunks == ["Photosynthesis uses sunlight.\n\nIt produces glucose."]


def test_chunk_text_splits_long_text_with_overlap():
    text = "A" * 120 + "\n\n" + "B" * 120

    chunks = chunk_text(text, chunk_size=150, overlap=10)

    assert len(chunks) == 2
    assert chunks[0] == "A" * 120
    assert chunks[1].startswith("A" * 10)
    assert "B" * 120 in chunks[1]

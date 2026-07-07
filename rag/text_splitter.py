from __future__ import annotations


def chunk_text(text: str, chunk_size: int = 900, overlap: int = 120) -> list[str]:
    """
    Split reference text into overlapping chunks for embedding retrieval.

    The splitter keeps paragraph boundaries where possible and falls back to
    fixed-size splitting for very long paragraphs.
    """
    normalized = "\n\n".join(block.strip() for block in text.split("\n\n") if block.strip())
    if not normalized:
        return []

    chunks: list[str] = []
    current = ""

    for paragraph in normalized.split("\n\n"):
        if len(paragraph) > chunk_size:
            chunks.extend(_split_long_text(paragraph, chunk_size, overlap))
            continue

        candidate = f"{current}\n\n{paragraph}".strip() if current else paragraph
        if len(candidate) <= chunk_size:
            current = candidate
            continue

        if current:
            chunks.append(current)
        current = paragraph

    if current:
        chunks.append(current)

    return _add_overlap(chunks, overlap)


def _split_long_text(text: str, chunk_size: int, overlap: int) -> list[str]:
    chunks: list[str] = []
    start = 0
    step = max(chunk_size - overlap, 1)

    while start < len(text):
        chunks.append(text[start:start + chunk_size].strip())
        start += step

    return [chunk for chunk in chunks if chunk]


def _add_overlap(chunks: list[str], overlap: int) -> list[str]:
    if overlap <= 0 or len(chunks) <= 1:
        return chunks

    overlapped = [chunks[0]]
    for previous, current in zip(chunks, chunks[1:]):
        prefix = previous[-overlap:].strip()
        overlapped.append(f"{prefix}\n\n{current}".strip() if prefix else current)

    return overlapped

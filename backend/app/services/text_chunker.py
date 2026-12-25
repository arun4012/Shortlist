from dataclasses import dataclass
import re
from typing import List

_WHITESPACE_PATTERN = re.compile(r"[ \t]+")
_BLANK_LINES_PATTERN = re.compile(r"\n{3,}")


@dataclass(frozen=True)
class TextChunk:
    chunk_index: int
    text: str


def clean_for_chunking(text: str) -> str:
    """Normalize whitespace before chunking while preserving paragraph boundaries."""
    cleaned = text.replace("\x00", "").replace("\r\n", "\n").replace("\r", "\n")
    lines = [_WHITESPACE_PATTERN.sub(" ", line).strip() for line in cleaned.split("\n")]
    return _BLANK_LINES_PATTERN.sub("\n\n", "\n".join(lines)).strip()


def chunk_text(
    text: str,
    *,
    chunk_size: int = 700,
    chunk_overlap: int = 120,
) -> List[TextChunk]:
    """Split text into overlapping chunks preferring paragraph and word boundaries."""
    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive")
    if chunk_overlap < 0 or chunk_overlap >= chunk_size:
        raise ValueError("chunk_overlap must be >= 0 and < chunk_size")

    normalized = clean_for_chunking(text)
    if not normalized:
        return []

    if len(normalized) <= chunk_size:
        return [TextChunk(chunk_index=0, text=normalized)]

    chunks: List[TextChunk] = []
    start = 0
    text_length = len(normalized)
    chunk_index = 0

    while start < text_length:
        end = min(start + chunk_size, text_length)
        if end < text_length:
            # Prefer breaking on paragraph boundary, then newline, then whitespace.
            split_at = normalized.rfind("\n\n", start, end)
            if split_at <= start + chunk_size // 3:
                split_at = normalized.rfind("\n", start, end)
            if split_at <= start + chunk_size // 3:
                split_at = normalized.rfind(" ", start, end)
            if split_at > start:
                end = split_at

        piece = normalized[start:end].strip()
        if piece:
            chunks.append(TextChunk(chunk_index=chunk_index, text=piece))
            chunk_index += 1

        if end >= text_length:
            break

        next_start = max(end - chunk_overlap, start + 1)
        # Snap overlap start forward to a clean word boundary when feasible.
        if next_start < text_length and normalized[next_start - 1] not in {" ", "\n"}:
            space_after = normalized.find(" ", next_start, end)
            if space_after != -1:
                next_start = space_after + 1
        start = next_start

    return chunks

"""Sentence-aware text chunking with overlap.

Chunks never cross page boundaries, so every chunk can cite an exact
document + page. Within a page, sentences are packed up to ``chunk_size``
characters and the tail of one chunk is repeated at the head of the next
(``chunk_overlap`` characters) so answers that straddle a boundary still
retrieve cleanly.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

_SENTENCE_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"'(])")
_WHITESPACE_RE = re.compile(r"[ \t]+")
_BLANK_LINES_RE = re.compile(r"\n{3,}")


@dataclass(frozen=True)
class Chunk:
    text: str
    page_number: int  # 1-based
    chunk_index: int  # 0-based within the document


def normalize_text(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = _WHITESPACE_RE.sub(" ", text)
    text = _BLANK_LINES_RE.sub("\n\n", text)
    return text.strip()


def split_sentences(text: str) -> list[str]:
    parts: list[str] = []
    for paragraph in text.split("\n"):
        paragraph = paragraph.strip()
        if not paragraph:
            continue
        parts.extend(s.strip() for s in _SENTENCE_RE.split(paragraph) if s.strip())
    return parts


def _hard_split(sentence: str, chunk_size: int) -> list[str]:
    """Split an over-long sentence on word boundaries."""
    pieces: list[str] = []
    current = ""
    for word in sentence.split(" "):
        candidate = f"{current} {word}".strip()
        if len(candidate) > chunk_size and current:
            pieces.append(current)
            current = word
        else:
            current = candidate
    if current:
        pieces.append(current)
    return pieces


def chunk_page(
    text: str, page_number: int, start_index: int, chunk_size: int, chunk_overlap: int
) -> list[Chunk]:
    sentences: list[str] = []
    for sentence in split_sentences(normalize_text(text)):
        if len(sentence) > chunk_size:
            sentences.extend(_hard_split(sentence, chunk_size))
        else:
            sentences.append(sentence)

    chunks: list[Chunk] = []
    current = ""
    for sentence in sentences:
        candidate = f"{current} {sentence}".strip()
        if len(candidate) <= chunk_size:
            current = candidate
            continue
        if current:
            chunks.append(
                Chunk(text=current, page_number=page_number,
                      chunk_index=start_index + len(chunks))
            )
            tail = current[-chunk_overlap:] if chunk_overlap > 0 else ""
            # Start the overlap at a word boundary.
            if " " in tail:
                tail = tail.split(" ", 1)[1]
            current = f"{tail} {sentence}".strip() if tail else sentence
            if len(current) > chunk_size:
                current = sentence
        else:
            current = sentence
    if current.strip():
        chunks.append(
            Chunk(text=current.strip(), page_number=page_number,
                  chunk_index=start_index + len(chunks))
        )
    return chunks


def chunk_pages(
    pages: list[str], chunk_size: int = 900, chunk_overlap: int = 150
) -> list[Chunk]:
    """Chunk a list of per-page texts (index 0 = page 1)."""
    all_chunks: list[Chunk] = []
    for offset, page_text in enumerate(pages):
        if not page_text or not page_text.strip():
            continue
        all_chunks.extend(
            chunk_page(page_text, offset + 1, len(all_chunks), chunk_size, chunk_overlap)
        )
    return all_chunks

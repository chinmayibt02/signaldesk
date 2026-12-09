"""Split extracted text without dropping document, page, or section references."""

from __future__ import annotations

import hashlib
import re

from src.evidence.models import PageText, TextChunk

_HEADING_LIMIT = 80


def normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def content_hash(company_id: str, text: str) -> str:
    payload = f"{company_id}\n{normalize_text(text).casefold()}".encode()
    return hashlib.sha256(payload).hexdigest()


def chunk_pages(pages: list[PageText], *, max_chars: int = 800) -> list[TextChunk]:
    """Chunk each page on paragraph and sentence boundaries.

    Chunks do not cross pages, so the page number on a chunk is the page it came from.
    """
    chunks: list[TextChunk] = []
    index = 0
    for page in pages:
        for section, body in _sections(page.text):
            for piece in _pack(body, max_chars=max_chars):
                cleaned = piece.strip()
                if not cleaned:
                    continue
                chunks.append(
                    TextChunk(
                        page_number=page.page_number,
                        section=section,
                        text=cleaned,
                        chunk_index=index,
                    )
                )
                index += 1
    return chunks


def _sections(text: str) -> list[tuple[str | None, str]]:
    current: str | None = None
    blocks: list[tuple[str | None, list[str]]] = []
    buffer: list[str] = []
    for line in text.splitlines():
        if _is_heading(line):
            if buffer:
                blocks.append((current, buffer))
                buffer = []
            current = line.strip().rstrip(":")
            continue
        buffer.append(line)
    if buffer or not blocks:
        blocks.append((current, buffer))
    return [(section, "\n".join(lines).strip()) for section, lines in blocks if "\n".join(lines).strip()]


def _is_heading(line: str) -> bool:
    stripped = line.strip()
    if not stripped or len(stripped) > _HEADING_LIMIT:
        return False
    if stripped.endswith((".", "!", "?")):
        return False
    letters = [character for character in stripped if character.isalpha()]
    if not letters:
        return False
    return stripped.endswith(":") or stripped.isupper()


def _pack(text: str, *, max_chars: int) -> list[str]:
    paragraphs = [part.strip() for part in re.split(r"\n\s*\n", text) if part.strip()]
    if not paragraphs:
        paragraphs = [text.strip()]
    pieces: list[str] = []
    current = ""
    for paragraph in paragraphs:
        parts = _split_long(paragraph, max_chars=max_chars)
        for part in parts:
            if current and len(current) + 1 + len(part) > max_chars:
                pieces.append(current)
                current = part
            elif current:
                current = f"{current}\n{part}"
            else:
                current = part
    if current:
        pieces.append(current)
    return pieces


def _split_long(paragraph: str, *, max_chars: int) -> list[str]:
    if len(paragraph) <= max_chars:
        return [paragraph]
    sentences = re.split(r"(?<=[.!?])\s+", paragraph)
    pieces: list[str] = []
    current = ""
    for sentence in sentences:
        if len(sentence) > max_chars:
            if current:
                pieces.append(current)
                current = ""
            for start in range(0, len(sentence), max_chars):
                pieces.append(sentence[start : start + max_chars])
            continue
        if current and len(current) + 1 + len(sentence) > max_chars:
            pieces.append(current)
            current = sentence
        elif current:
            current = f"{current} {sentence}"
        else:
            current = sentence
    if current:
        pieces.append(current)
    return pieces

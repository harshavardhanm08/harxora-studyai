"""PDF ingestion: validation, per-page text extraction, chunking, embedding."""

from __future__ import annotations

import io
import re

from pypdf import PdfReader
from pypdf.errors import PdfReadError

from .chunking import chunk_pages
from .config import Settings
from .db import Database, Document

_PDF_MAGIC = b"%PDF-"
_UNSAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._ ()\-]+")


class IngestError(ValueError):
    """User-facing ingestion problem (bad file, encrypted, too large...)."""


def sanitize_filename(name: str) -> str:
    # Strip any path components, then anything outside a safe character set.
    base = name.replace("\\", "/").rsplit("/", 1)[-1].strip()
    base = _UNSAFE_FILENAME_RE.sub("_", base).strip(" .")
    if not base:
        base = "document.pdf"
    if not base.lower().endswith(".pdf"):
        base += ".pdf"
    return base[:180]


def extract_pages(data: bytes, max_pages: int) -> list[str]:
    if not data.startswith(_PDF_MAGIC):
        raise IngestError("That file is not a PDF. Please upload a .pdf document.")
    try:
        reader = PdfReader(io.BytesIO(data))
    except (PdfReadError, ValueError, OSError) as exc:
        raise IngestError("That PDF could not be read. It may be corrupt.") from exc
    if reader.is_encrypted:
        raise IngestError(
            "That PDF is password-protected. Remove the password and upload it again."
        )
    if len(reader.pages) > max_pages:
        raise IngestError(
            f"That PDF has {len(reader.pages)} pages; the limit is {max_pages} pages."
        )
    pages: list[str] = []
    for page in reader.pages:
        try:
            pages.append(page.extract_text() or "")
        except Exception:  # a single broken page should not kill the upload
            pages.append("")
    if not any(page.strip() for page in pages):
        raise IngestError(
            "No readable text was found in that PDF. Scanned/image-only PDFs "
            "need OCR first, which this app does not do yet."
        )
    return pages


def ingest_pdf(
    db: Database, embedder, settings: Settings, session_id: str,
    filename: str, data: bytes,
) -> Document:
    if len(data) == 0:
        raise IngestError("That file is empty.")
    if len(data) > settings.max_upload_bytes:
        raise IngestError(
            f"That file is larger than the {settings.max_upload_mb} MB limit."
        )
    pages = extract_pages(data, settings.max_pages)
    chunks = chunk_pages(pages, settings.chunk_size, settings.chunk_overlap)
    if not chunks:
        raise IngestError("No readable text was found in that PDF.")
    embeddings = embedder.embed([c.text for c in chunks], task="document")
    document = db.add_document(
        session_id=session_id, name=sanitize_filename(filename),
        page_count=len(pages), size_bytes=len(data),
    )
    db.add_chunks(
        document.id,
        [(c.page_number, c.chunk_index, c.text, emb)
         for c, emb in zip(chunks, embeddings)],
    )
    document.chunk_count = len(chunks)
    return document


def ingest_text_document(
    db: Database, embedder, settings: Settings, session_id: str,
    name: str, pages: list[str], is_sample: bool = False,
) -> Document:
    """Ingest already-extracted page texts (used for the bundled sample)."""
    chunks = chunk_pages(pages, settings.chunk_size, settings.chunk_overlap)
    embeddings = embedder.embed([c.text for c in chunks], task="document")
    document = db.add_document(
        session_id=session_id, name=name, page_count=len(pages),
        size_bytes=sum(len(p.encode("utf-8")) for p in pages), is_sample=is_sample,
    )
    db.add_chunks(
        document.id,
        [(c.page_number, c.chunk_index, c.text, emb)
         for c, emb in zip(chunks, embeddings)],
    )
    document.chunk_count = len(chunks)
    return document

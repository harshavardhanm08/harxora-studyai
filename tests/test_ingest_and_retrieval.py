import pytest

from app.db import Database, StoredChunk, cosine_similarity, rank_chunks
from app.embeddings import HashingEmbedder
from app.ingest import IngestError, extract_pages, ingest_pdf, sanitize_filename
from tests.conftest import make_pdf


def test_extract_pages_per_page():
    pdf = make_pdf(["Transformers use self attention.", "RAG retrieves chunks."])
    pages = extract_pages(pdf, max_pages=500)
    assert len(pages) == 2
    assert "self attention" in pages[0]
    assert "retrieves chunks" in pages[1]


def test_extract_rejects_non_pdf():
    with pytest.raises(IngestError):
        extract_pages(b"this is not a pdf at all", max_pages=500)


def test_extract_rejects_corrupt_pdf():
    with pytest.raises(IngestError):
        extract_pages(b"%PDF-1.4 garbage garbage garbage", max_pages=500)


def test_sanitize_filename_blocks_traversal():
    assert sanitize_filename("../../etc/passwd") == "passwd.pdf"
    assert sanitize_filename("..\\..\\evil.pdf") == "evil.pdf"
    assert sanitize_filename("My Notes (Unit 1).pdf") == "My Notes (Unit 1).pdf"
    assert sanitize_filename("") == "document.pdf"


def test_ingest_pdf_stores_chunks_with_metadata(settings):
    db = Database(settings.database_path)
    pdf = make_pdf(["Embeddings capture meaning as vectors. " * 5])
    doc = ingest_pdf(db, HashingEmbedder(), settings, "session-1", "notes.pdf", pdf)
    assert doc.page_count == 1
    assert doc.chunk_count >= 1
    chunks = db.document_chunks("session-1", doc.id)
    assert chunks[0].document_name == "notes.pdf"
    assert chunks[0].page_number == 1
    assert len(chunks[0].embedding) == HashingEmbedder.dimensions


def test_ingest_rejects_oversized(settings):
    db = Database(settings.database_path)
    small = settings.__class__(**{**settings.__dict__, "max_upload_mb": 0})
    with pytest.raises(IngestError):
        ingest_pdf(db, HashingEmbedder(), small, "s", "big.pdf", make_pdf(["Hello."]))


def test_cosine_similarity():
    assert cosine_similarity([1.0, 0.0], [1.0, 0.0]) == pytest.approx(1.0)
    assert cosine_similarity([1.0, 0.0], [0.0, 1.0]) == pytest.approx(0.0)
    assert cosine_similarity([], [1.0]) == 0.0


def test_retrieval_ranks_relevant_chunk_first():
    embedder = HashingEmbedder()
    texts = [
        "Photosynthesis converts sunlight into chemical energy in plants.",
        "Self attention computes queries keys and values in a Transformer.",
        "The French Revolution began in 1789 and reshaped Europe.",
    ]
    embeddings = embedder.embed(texts)
    chunks = [
        StoredChunk(id=i, document_id="d", document_name="notes.pdf",
                    page_number=i + 1, chunk_index=i, text=t, embedding=e)
        for i, (t, e) in enumerate(zip(texts, embeddings))
    ]
    query = embedder.embed(["How does self attention work in Transformers?"], task="query")[0]
    ranked = rank_chunks(chunks, query, top_k=3)
    assert ranked[0].chunk.page_number == 2
    assert ranked[0].score > ranked[-1].score

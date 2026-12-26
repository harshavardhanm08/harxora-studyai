from app.chunking import chunk_pages, split_sentences


def test_split_sentences():
    text = "Attention is all you need. It replaced recurrence! Does it scale? Yes."
    assert split_sentences(text) == [
        "Attention is all you need.",
        "It replaced recurrence!",
        "Does it scale?",
        "Yes.",
    ]


def test_chunks_keep_page_numbers_and_indexes():
    pages = ["First page sentence one. First page sentence two.",
             "Second page has different content entirely."]
    chunks = chunk_pages(pages, chunk_size=60, chunk_overlap=10)
    assert chunks
    assert [c.chunk_index for c in chunks] == list(range(len(chunks)))
    assert chunks[0].page_number == 1
    assert chunks[-1].page_number == 2


def test_chunks_respect_size_and_overlap():
    sentence = "Retrieval augmented generation grounds answers in documents. "
    pages = [sentence * 30]
    chunks = chunk_pages(pages, chunk_size=300, chunk_overlap=60)
    assert len(chunks) > 2
    assert all(len(c.text) <= 300 for c in chunks)
    # Overlap: the start of a later chunk repeats words from the previous one.
    assert "grounds answers" in chunks[1].text


def test_empty_pages_are_skipped():
    assert chunk_pages(["", "   ", "Real content here."]) != []
    assert chunk_pages(["", ""]) == []

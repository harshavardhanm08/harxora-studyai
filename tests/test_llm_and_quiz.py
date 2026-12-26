import pytest

from app.db import ScoredChunk, StoredChunk
from app.llm import DemoAnswerer, build_prompt, sources_payload, validate_quiz
from app.quiz import demo_quiz


def scored(text, page=3, score=0.8, index=0):
    chunk = StoredChunk(id=index, document_id="doc-1", document_name="notes.pdf",
                        page_number=page, chunk_index=index, text=text,
                        embedding=[1.0])
    return ScoredChunk(chunk=chunk, score=score)


def test_prompt_numbers_sources_with_doc_and_page():
    prompt = build_prompt("What is attention?", [scored("Attention mixes values.")])
    assert "[1] (notes.pdf, page 3)" in prompt
    assert "Question: What is attention?" in prompt


def test_sources_payload_shape():
    payload = sources_payload([scored("Some text.", page=7, score=0.123456)])
    assert payload[0]["index"] == 1
    assert payload[0]["page_number"] == 7
    assert payload[0]["score"] == 0.1235
    assert payload[0]["document_name"] == "notes.pdf"


def test_demo_answer_cites_sources():
    answer = DemoAnswerer().answer(
        "What is attention?", [scored("Attention mixes value vectors by relevance.")]
    )
    assert "[1]" in answer
    assert "demo mode" in answer.lower()


def test_demo_answer_refuses_when_no_relevant_sources():
    answer = DemoAnswerer().answer("What is quantum gravity?", [scored("x", score=0.0)])
    assert "don't cover this" in answer


def test_validate_quiz_accepts_good_and_rejects_bad():
    good = [{"question": "Q?", "options": ["a", "b", "c", "d"],
             "answer_index": 2, "explanation": "Because."}]
    assert validate_quiz(good)[0]["answer_index"] == 2
    with pytest.raises(Exception):
        validate_quiz([{"question": "Q?", "options": ["a"], "answer_index": 0}])
    with pytest.raises(Exception):
        validate_quiz("not a list")


def test_demo_quiz_builds_mcqs_from_chunks():
    text = (
        "Retrieval augmented generation grounds language model answers in external "
        "documents by retrieving relevant chunks before generating a response. "
        "Embeddings represent meaning as vectors so similar passages sit close "
        "together in the vector space used for semantic search and ranking. "
        "Temperature controls randomness during sampling and lower values produce "
        "more focused deterministic answers for factual question answering tasks. "
        "Hallucination happens when a model produces fluent but unsupported claims "
        "that are not backed by evidence from the retrieved source documents. "
        "Transformers rely on self attention where queries keys and values interact "
        "to mix information across every token position in the input sequence."
    )
    chunks = [scored(text, page=1).chunk]
    questions = demo_quiz(chunks, count=3)
    assert 1 <= len(questions) <= 3
    for q in questions:
        assert len(q["options"]) == 4
        assert 0 <= q["answer_index"] < 4
        assert "_____" in q["question"]

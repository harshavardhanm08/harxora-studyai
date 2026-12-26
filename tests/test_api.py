from app.security import RateLimiter, issue_session_token, verify_session_token
from tests.conftest import make_pdf


def test_health_reports_demo_mode(client):
    data = client.get("/api/health").json()
    assert data["status"] == "ok"
    assert data["demo_mode"] is True


def test_session_seeds_sample_document(client, session_headers):
    data = client.get("/api/documents", headers=session_headers).json()
    assert len(data["documents"]) == 1
    sample = data["documents"][0]
    assert sample["is_sample"] is True
    assert sample["page_count"] == 8
    assert sample["chunk_count"] >= 8


def test_documents_require_valid_session(client):
    assert client.get("/api/documents").status_code == 401
    forged = {"X-Session-Token": "0" * 32 + ".deadbeef"}
    assert client.get("/api/documents", headers=forged).status_code == 401


def test_session_token_roundtrip_and_tamper():
    _, token = issue_session_token("secret-one")
    assert verify_session_token(token, "secret-one") is not None
    assert verify_session_token(token, "secret-two") is None
    assert verify_session_token(token + "x", "secret-one") is None
    assert verify_session_token(None, "secret-one") is None


def test_upload_and_chat_with_citations(client, session_headers):
    pdf = make_pdf([
        "Mitochondria generate most of the chemical energy needed to power "
        "the cell biochemical reactions through oxidative phosphorylation."
    ])
    response = client.post(
        "/api/documents", headers=session_headers,
        files=[("files", ("biology.pdf", pdf, "application/pdf"))],
    )
    assert response.status_code == 201
    assert response.json()["added"][0]["name"] == "biology.pdf"

    chat = client.post(
        "/api/chat", headers=session_headers,
        json={"question": "What do mitochondria generate?"},
    )
    assert chat.status_code == 200
    data = chat.json()
    assert "[1]" in data["answer"]
    assert data["sources"]
    assert data["sources"][0]["document_name"] in {"biology.pdf",
                                                   "Generative AI Basics (sample)"}
    assert data["sources"][0]["page_number"] >= 1


def test_chat_stream_emits_sources_tokens_done(client, session_headers):
    with client.stream(
        "POST", "/api/chat/stream", headers=session_headers,
        json={"question": "How does RAG reduce hallucination?"},
    ) as response:
        assert response.status_code == 200
        body = "".join(response.iter_text())
    assert "event: sources" in body
    assert "event: token" in body
    assert "event: done" in body
    assert "Generative AI Basics (sample)" in body


def test_upload_rejects_non_pdf(client, session_headers):
    response = client.post(
        "/api/documents", headers=session_headers,
        files=[("files", ("notes.txt", b"plain text, not a pdf", "text/plain"))],
    )
    assert response.status_code == 400
    assert response.json()["errors"]


def test_delete_document_removes_it(client, session_headers):
    docs = client.get("/api/documents", headers=session_headers).json()["documents"]
    doc_id = docs[0]["id"]
    assert client.delete(f"/api/documents/{doc_id}",
                         headers=session_headers).status_code == 200
    remaining = client.get("/api/documents", headers=session_headers).json()["documents"]
    assert remaining == []
    assert client.delete(f"/api/documents/{doc_id}",
                         headers=session_headers).status_code == 404


def test_history_persisted_and_clearable(client, session_headers):
    client.post("/api/chat", headers=session_headers,
                json={"question": "What is an embedding?"})
    history = client.get("/api/history", headers=session_headers).json()["messages"]
    assert [m["role"] for m in history] == ["user", "assistant"]
    assert history[1]["sources"]
    client.delete("/api/history", headers=session_headers)
    assert client.get("/api/history", headers=session_headers).json()["messages"] == []


def test_quiz_from_sample_document(client, session_headers):
    docs = client.get("/api/documents", headers=session_headers).json()["documents"]
    response = client.post("/api/quiz", headers=session_headers,
                           json={"document_id": docs[0]["id"], "count": 5})
    assert response.status_code == 200
    questions = response.json()["questions"]
    assert 1 <= len(questions) <= 5
    assert all(len(q["options"]) == 4 for q in questions)


def test_security_headers_present(client):
    response = client.get("/api/health")
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert "default-src 'self'" in response.headers["content-security-policy"]
    assert "script-src 'self'" in response.headers["content-security-policy"]


def test_rate_limiter_blocks_after_limit():
    limiter = RateLimiter()
    assert all(limiter.allow("chat", "1.2.3.4", 3) for _ in range(3))
    assert limiter.allow("chat", "1.2.3.4", 3) is False
    assert limiter.allow("chat", "5.6.7.8", 3) is True
    assert limiter.allow("upload", "1.2.3.4", 3) is True


def test_index_page_served(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "Harxora" in response.text
    assert "StudyAI" in response.text

"""Harxora StudyAI — FastAPI application.

Ask your notes. Get answers with sources.

Endpoints:
  GET    /api/health                 liveness + mode
  POST   /api/session                issue an anonymous signed session token
  GET    /api/documents              list the session's library
  POST   /api/documents              upload one or more PDFs
  DELETE /api/documents/{id}         delete a document and its vectors
  POST   /api/chat                   ask a question (JSON answer + sources)
  POST   /api/chat/stream            ask a question (SSE: sources, tokens, done)
  GET    /api/history                conversation history for the session
  DELETE /api/history                clear conversation history
  POST   /api/quiz                   5 MCQs from a document
"""

from __future__ import annotations

import json
import logging
import time
import uuid
from pathlib import Path

from fastapi import FastAPI, File, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import __version__
from .config import Settings, load_settings
from .db import Database, rank_chunks
from .embeddings import EmbeddingError, build_embedder
from .ingest import IngestError, ingest_pdf, ingest_text_document
from .llm import LLMError, build_answerer, sources_payload
from .quiz import make_quiz
from .sample import SAMPLE_NAME, SAMPLE_PAGES, SUGGESTED_QUESTIONS
from .security import (
    RateLimiter,
    client_ip,
    effective_secret,
    error_response,
    issue_session_token,
    log_request,
    security_headers,
    verify_session_token,
)

logging.basicConfig(level=logging.INFO, format="%(message)s")
STATIC_DIR = Path(__file__).parent / "static"
MIN_RELEVANCE = 0.05


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    document_ids: list[str] | None = None


class QuizRequest(BaseModel):
    document_id: str
    count: int = Field(default=5, ge=1, le=10)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or load_settings()
    secret = effective_secret(settings.token_secret)
    db = Database(settings.database_path)
    embedder = build_embedder(settings)
    answerer = build_answerer(settings)
    limiter = RateLimiter()

    app = FastAPI(title="Harxora StudyAI", version=__version__)
    app.state.settings = settings
    app.state.db = db

    origins = [o.strip() for o in settings.allowed_origins.split(",") if o.strip()]
    if origins:
        app.add_middleware(
            CORSMiddleware, allow_origins=origins,
            allow_methods=["GET", "POST", "DELETE"], allow_headers=["*"],
        )

    @app.middleware("http")
    async def add_security_headers(request: Request, call_next):
        request_id = uuid.uuid4().hex[:12]
        started = time.monotonic()
        response = await call_next(request)
        for name, value in security_headers(settings.is_production).items():
            response.headers.setdefault(name, value)
        response.headers["X-Request-Id"] = request_id
        log_request(request_id, request.method, request.url.path,
                    response.status_code, (time.monotonic() - started) * 1000)
        return response

    def require_session(request: Request) -> str | JSONResponse:
        session_id = verify_session_token(request.headers.get("x-session-token"), secret)
        if session_id is None:
            return error_response(401, "Missing or invalid session. Reload the page.")
        return session_id

    def seed_sample(session_id: str) -> None:
        if db.count_documents(session_id) == 0:
            ingest_text_document(
                db, embedder, settings, session_id, SAMPLE_NAME, SAMPLE_PAGES,
                is_sample=True,
            )

    def retrieve(session_id: str, question: str, document_ids: list[str] | None):
        chunks = db.session_chunks(session_id, document_ids)
        if not chunks:
            return []
        query_embedding = embedder.embed([question], task="query")[0]
        return rank_chunks(chunks, query_embedding, settings.top_k)

    # -- meta / session ---------------------------------------------------
    @app.get("/api/health")
    async def health() -> dict:
        return {
            "status": "ok",
            "version": __version__,
            "demo_mode": settings.demo_mode,
            "model": None if settings.demo_mode else settings.gemini_model,
            "suggested_questions": SUGGESTED_QUESTIONS,
        }

    @app.post("/api/session")
    async def create_session() -> dict:
        session_id, token = issue_session_token(secret)
        seed_sample(session_id)
        return {
            "session_token": token,
            "demo_mode": settings.demo_mode,
            "suggested_questions": SUGGESTED_QUESTIONS,
        }

    # -- documents ----------------------------------------------------------
    @app.get("/api/documents")
    async def list_documents(request: Request):
        session_id = require_session(request)
        if isinstance(session_id, JSONResponse):
            return session_id
        return {
            "documents": [
                {
                    "id": d.id, "name": d.name, "page_count": d.page_count,
                    "chunk_count": d.chunk_count, "size_bytes": d.size_bytes,
                    "is_sample": d.is_sample, "created_at": d.created_at,
                }
                for d in db.list_documents(session_id)
            ]
        }

    @app.post("/api/documents")
    async def upload_documents(request: Request, files: list[UploadFile] = File(...)):
        session_id = require_session(request)
        if isinstance(session_id, JSONResponse):
            return session_id
        if not limiter.allow("upload", client_ip(request), settings.upload_rate_per_min):
            return error_response(429, "Too many uploads. Wait a minute and try again.")
        if not files:
            return error_response(400, "Choose at least one PDF to upload.")
        if db.count_documents(session_id) + len(files) > settings.max_documents_per_session:
            return error_response(
                400,
                f"Library limit reached ({settings.max_documents_per_session} documents). "
                "Delete a document first.",
            )
        added, errors = [], []
        for upload in files:
            data = await upload.read(settings.max_upload_bytes + 1)
            try:
                document = ingest_pdf(
                    db, embedder, settings, session_id,
                    upload.filename or "document.pdf", data,
                )
                added.append(
                    {"id": document.id, "name": document.name,
                     "page_count": document.page_count,
                     "chunk_count": document.chunk_count}
                )
            except IngestError as exc:
                errors.append({"file": upload.filename, "error": str(exc)})
            except EmbeddingError:
                errors.append(
                    {"file": upload.filename,
                     "error": "Embedding failed. Check the API key and try again."}
                )
        status = 201 if added else 400
        return JSONResponse(status_code=status, content={"added": added, "errors": errors})

    @app.delete("/api/documents/{document_id}")
    async def delete_document(request: Request, document_id: str):
        session_id = require_session(request)
        if isinstance(session_id, JSONResponse):
            return session_id
        if not db.delete_document(session_id, document_id):
            return error_response(404, "Document not found.")
        return {"deleted": document_id}

    # -- chat -----------------------------------------------------------------
    def prepare_chat(request: Request, payload: ChatRequest):
        session_id = require_session(request)
        if isinstance(session_id, JSONResponse):
            return session_id, None, None
        if not limiter.allow("chat", client_ip(request), settings.chat_rate_per_min):
            return error_response(429, "Too many questions. Wait a minute and try again."), None, None
        question = payload.question.strip()
        if not question:
            return error_response(400, "Ask a question first."), None, None
        try:
            scored = retrieve(session_id, question, payload.document_ids)
        except EmbeddingError:
            return error_response(502, "Embedding failed. Check the API key and try again."), None, None
        scored = [s for s in scored if s.score > MIN_RELEVANCE]
        return session_id, question, scored

    @app.post("/api/chat")
    async def chat(request: Request, payload: ChatRequest):
        session_id, question, scored = prepare_chat(request, payload)
        if isinstance(session_id, JSONResponse):
            return session_id
        try:
            answer = answerer.answer(question, scored)
        except LLMError:
            return error_response(502, "The answer service failed. Try again in a moment.")
        sources = sources_payload(scored)
        db.add_message(session_id, "user", question)
        db.add_message(session_id, "assistant", answer, sources)
        return {"answer": answer, "sources": sources, "demo_mode": settings.demo_mode}

    @app.post("/api/chat/stream")
    async def chat_stream(request: Request, payload: ChatRequest):
        session_id, question, scored = prepare_chat(request, payload)
        if isinstance(session_id, JSONResponse):
            return session_id
        sources = sources_payload(scored)

        def events():
            yield f"event: sources\ndata: {json.dumps({'sources': sources, 'demo_mode': settings.demo_mode})}\n\n"
            collected: list[str] = []
            try:
                for piece in answerer.stream(question, scored):
                    collected.append(piece)
                    yield f"event: token\ndata: {json.dumps({'text': piece})}\n\n"
            except LLMError:
                yield f"event: error\ndata: {json.dumps({'detail': 'The answer service failed. Try again in a moment.'})}\n\n"
                return
            answer = "".join(collected).strip()
            db.add_message(session_id, "user", question)
            db.add_message(session_id, "assistant", answer, sources)
            yield f"event: done\ndata: {json.dumps({'answer': answer})}\n\n"

        return StreamingResponse(
            events(), media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    @app.get("/api/history")
    async def history(request: Request):
        session_id = require_session(request)
        if isinstance(session_id, JSONResponse):
            return session_id
        return {"messages": db.list_messages(session_id)}

    @app.delete("/api/history")
    async def clear_history(request: Request):
        session_id = require_session(request)
        if isinstance(session_id, JSONResponse):
            return session_id
        db.clear_messages(session_id)
        return {"cleared": True}

    # -- quiz -------------------------------------------------------------------
    @app.post("/api/quiz")
    async def quiz(request: Request, payload: QuizRequest):
        session_id = require_session(request)
        if isinstance(session_id, JSONResponse):
            return session_id
        if not limiter.allow("chat", client_ip(request), settings.chat_rate_per_min):
            return error_response(429, "Too many requests. Wait a minute and try again.")
        document = db.get_document(session_id, payload.document_id)
        if document is None:
            return error_response(404, "Document not found.")
        chunks = db.document_chunks(session_id, payload.document_id)
        try:
            questions = make_quiz(answerer, chunks, count=payload.count)
        except LLMError as exc:
            return error_response(422, str(exc))
        return {"document_name": document.name, "questions": questions,
                "demo_mode": settings.demo_mode}

    # -- frontend -----------------------------------------------------------------
    @app.get("/")
    async def index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
    return app


app = create_app()

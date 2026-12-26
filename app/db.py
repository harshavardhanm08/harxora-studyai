"""SQLite storage for documents, chunks (with embeddings) and chat history.

Embeddings are stored as compact JSON arrays in SQLite and ranked with
cosine similarity in Python. For a personal study library (thousands of
chunks, not millions) this is fast, needs no external vector service, and
keeps the whole app deployable as a single container.
"""

from __future__ import annotations

import json
import math
import os
import sqlite3
import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class Document:
    id: str
    session_id: str
    name: str
    page_count: int
    chunk_count: int
    size_bytes: int
    is_sample: bool
    created_at: str


@dataclass
class StoredChunk:
    id: int
    document_id: str
    document_name: str
    page_number: int
    chunk_index: int
    text: str
    embedding: list[float]


@dataclass
class ScoredChunk:
    chunk: StoredChunk
    score: float


class Database:
    def __init__(self, path: str):
        self.path = path
        if path != ":memory:":
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA foreign_keys=ON")
        self._create_tables()

    def _create_tables(self) -> None:
        with self._lock, self._conn:
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS documents (
                    id TEXT PRIMARY KEY,
                    session_id TEXT NOT NULL,
                    name TEXT NOT NULL,
                    page_count INTEGER NOT NULL,
                    chunk_count INTEGER NOT NULL DEFAULT 0,
                    size_bytes INTEGER NOT NULL DEFAULT 0,
                    is_sample INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_documents_session
                    ON documents(session_id);

                CREATE TABLE IF NOT EXISTS chunks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
                    page_number INTEGER NOT NULL,
                    chunk_index INTEGER NOT NULL,
                    text TEXT NOT NULL,
                    embedding TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_chunks_document
                    ON chunks(document_id);

                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    role TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
                    content TEXT NOT NULL,
                    sources TEXT NOT NULL DEFAULT '[]',
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_messages_session
                    ON messages(session_id, id);
                """
            )

    # -- documents ------------------------------------------------------
    def add_document(
        self, session_id: str, name: str, page_count: int, size_bytes: int,
        is_sample: bool = False,
    ) -> Document:
        doc = Document(
            id=uuid.uuid4().hex, session_id=session_id, name=name,
            page_count=page_count, chunk_count=0, size_bytes=size_bytes,
            is_sample=is_sample, created_at=_now(),
        )
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO documents (id, session_id, name, page_count, chunk_count,"
                " size_bytes, is_sample, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (doc.id, doc.session_id, doc.name, doc.page_count, 0,
                 doc.size_bytes, int(doc.is_sample), doc.created_at),
            )
        return doc

    def add_chunks(self, document_id: str, chunks: list[tuple[int, int, str, list[float]]]) -> int:
        """chunks: (page_number, chunk_index, text, embedding) tuples."""
        with self._lock, self._conn:
            self._conn.executemany(
                "INSERT INTO chunks (document_id, page_number, chunk_index, text, embedding)"
                " VALUES (?, ?, ?, ?, ?)",
                [(document_id, page, idx, text, json.dumps([round(v, 6) for v in emb]))
                 for page, idx, text, emb in chunks],
            )
            self._conn.execute(
                "UPDATE documents SET chunk_count = chunk_count + ? WHERE id = ?",
                (len(chunks), document_id),
            )
        return len(chunks)

    def list_documents(self, session_id: str) -> list[Document]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM documents WHERE session_id = ? ORDER BY created_at, name",
                (session_id,),
            ).fetchall()
        return [self._row_to_document(r) for r in rows]

    def get_document(self, session_id: str, document_id: str) -> Document | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM documents WHERE session_id = ? AND id = ?",
                (session_id, document_id),
            ).fetchone()
        return self._row_to_document(row) if row else None

    def delete_document(self, session_id: str, document_id: str) -> bool:
        with self._lock, self._conn:
            cursor = self._conn.execute(
                "DELETE FROM documents WHERE session_id = ? AND id = ?",
                (session_id, document_id),
            )
        return cursor.rowcount > 0

    def count_documents(self, session_id: str) -> int:
        with self._lock:
            row = self._conn.execute(
                "SELECT COUNT(*) AS n FROM documents WHERE session_id = ?", (session_id,)
            ).fetchone()
        return int(row["n"])

    @staticmethod
    def _row_to_document(row: sqlite3.Row) -> Document:
        return Document(
            id=row["id"], session_id=row["session_id"], name=row["name"],
            page_count=row["page_count"], chunk_count=row["chunk_count"],
            size_bytes=row["size_bytes"], is_sample=bool(row["is_sample"]),
            created_at=row["created_at"],
        )

    # -- retrieval ------------------------------------------------------
    def session_chunks(
        self, session_id: str, document_ids: list[str] | None = None
    ) -> list[StoredChunk]:
        query = (
            "SELECT c.id, c.document_id, d.name AS document_name, c.page_number,"
            " c.chunk_index, c.text, c.embedding"
            " FROM chunks c JOIN documents d ON d.id = c.document_id"
            " WHERE d.session_id = ?"
        )
        params: list[object] = [session_id]
        if document_ids:
            placeholders = ",".join("?" for _ in document_ids)
            query += f" AND c.document_id IN ({placeholders})"
            params.extend(document_ids)
        with self._lock:
            rows = self._conn.execute(query, params).fetchall()
        return [
            StoredChunk(
                id=r["id"], document_id=r["document_id"],
                document_name=r["document_name"], page_number=r["page_number"],
                chunk_index=r["chunk_index"], text=r["text"],
                embedding=json.loads(r["embedding"]),
            )
            for r in rows
        ]

    def document_chunks(self, session_id: str, document_id: str) -> list[StoredChunk]:
        return self.session_chunks(session_id, [document_id])

    # -- chat history ---------------------------------------------------
    def add_message(self, session_id: str, role: str, content: str,
                    sources: list[dict] | None = None) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO messages (session_id, role, content, sources, created_at)"
                " VALUES (?, ?, ?, ?, ?)",
                (session_id, role, content, json.dumps(sources or []), _now()),
            )

    def list_messages(self, session_id: str, limit: int = 100) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT role, content, sources, created_at FROM messages"
                " WHERE session_id = ? ORDER BY id DESC LIMIT ?",
                (session_id, limit),
            ).fetchall()
        messages = [
            {"role": r["role"], "content": r["content"],
             "sources": json.loads(r["sources"]), "created_at": r["created_at"]}
            for r in reversed(rows)
        ]
        return messages

    def clear_messages(self, session_id: str) -> None:
        with self._lock, self._conn:
            self._conn.execute("DELETE FROM messages WHERE session_id = ?", (session_id,))

    def close(self) -> None:
        with self._lock:
            self._conn.close()


def cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


def rank_chunks(
    chunks: list[StoredChunk], query_embedding: list[float], top_k: int
) -> list[ScoredChunk]:
    scored = [
        ScoredChunk(chunk=c, score=cosine_similarity(query_embedding, c.embedding))
        for c in chunks
    ]
    scored.sort(key=lambda s: s.score, reverse=True)
    return scored[:top_k]

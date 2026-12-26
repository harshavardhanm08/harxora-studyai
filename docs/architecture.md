# Architecture — Harxora StudyAI

## Overview

One FastAPI process serves the API and the static frontend. SQLite holds
documents, chunks (text + embedding + page metadata), and chat history.
There is no external vector database and no frontend build step, so the
whole product ships as a single Docker container.

```
Browser (vanilla JS)
   │  X-Session-Token (HMAC-signed anonymous session)
   ▼
FastAPI (app/main.py)
   ├── ingest.py     PDF validation → per-page extraction (pypdf)
   ├── chunking.py   sentence-aware chunks, never crossing pages
   ├── embeddings.py Gemini embeddings | local hashing embedder (demo)
   ├── db.py         SQLite: documents, chunks+vectors, messages
   ├── llm.py        Gemini answers (streamed) | extractive demo answers
   ├── quiz.py       LLM MCQs | cloze MCQs from chunks (demo)
   └── security.py   session tokens, rate limits, headers, JSON logs
```

## Request flows

**Upload** — `POST /api/documents` (multipart, multiple files).
Each file is validated (magic bytes `%PDF-`, size cap, page cap, not
encrypted), text is extracted per page, chunked (900 chars, 150 overlap,
sentence-aware), embedded in batches, and stored with document name, page
number, and chunk index. Per-file results are returned so one bad file
never blocks the rest.

**Ask** — `POST /api/chat/stream` (SSE).
The question is embedded, cosine similarity ranks every chunk in the
session's library (optionally restricted to selected documents), chunks
below a relevance floor are dropped, and the top-k are numbered into a
prompt. The model is instructed to answer only from those sources and cite
every claim as `[n]`. Events stream back as `sources` → `token`* → `done`,
so citation chips render against known sources while text is still arriving.
In demo mode the same flow returns quoted passages with citations instead
of a synthesised answer.

**Quiz** — `POST /api/quiz`.
With a key, the model writes MCQs from document excerpts and the JSON is
strictly validated before it reaches the client. In demo mode, cloze
(fill-in-the-blank) questions are generated locally from document sentences.

## Why SQLite + in-Python cosine?

A personal study library is thousands of chunks, not millions. Ranking a
few thousand 384–3072-dim vectors in Python takes milliseconds, and keeping
vectors beside their metadata in one file removes an entire class of
deployment problems (no extra service, no sync bugs, trivial backup).
The `Database.session_chunks` + `rank_chunks` seam is where a real vector
store (pgvector, sqlite-vec) would slot in if the library ever outgrows it.

## Sessions and isolation

There are no accounts. `POST /api/session` issues
`<uuid>.<hmac-sha256>`; every query is scoped by the verified session id,
so one visitor can never read another's documents by guessing ids.
Production refuses to boot with a weak/missing `TOKEN_SECRET`.

## Failure behaviour

- Corrupt/encrypted/image-only PDFs → friendly per-file error, nothing stored.
- Embedding/LLM provider failure → 502 with a retry message; the question is
  not saved to history half-answered.
- No relevant chunks → the model is still constrained to sources, and demo
  mode answers "Your documents don't cover this yet."
- Rate limits return 429 before any expensive work happens.

## Scaling limits (honest)

- One uvicorn worker: rate-limit state is in memory and SQLite is
  single-writer. Fine for a personal/demo deployment.
- Retrieval loads the session's chunks per question; comfortable to
  ~50k chunks, after which an ANN index would be the next step.
- Render free tier filesystem is ephemeral: library resets on restart
  unless a persistent disk is attached.

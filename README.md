<p align="center"><img src="docs/logo.png" alt="Harxora StudyAI logo" width="160"></p>

# Harxora StudyAI

**Ask your notes. Get answers with sources.**

🚀 **Live demo:** https://harxora-studyai.onrender.com — no login, just open and ask.
(Free tier: first load after idle can take ~30–60s to wake.)

Built by Harsha Vardhan Maradana.

Upload your study PDFs — notes, textbooks, slides — and ask questions in chat.
StudyAI retrieves the most relevant passages from *your* documents and answers
from them, citing the document name and page number for every claim. If your
documents don't contain the answer, it says so instead of hallucinating.

It also quizzes you: one click generates 5 multiple-choice questions from a
selected document, with answers hidden until you tap an option.

## Why I built this

I'm a CSE–AI student, and before exams I always had the same problem: the
answer was somewhere in 200 pages of notes, and generic chatbots would happily
invent a confident wrong answer. StudyAI fixes both — retrieval finds the right
pages, and citations let me verify every claim against the source in one click.

## Features

- **Drag-and-drop multi-PDF upload** with progress, validation, and per-file errors
- **Document library** — page counts, chunk counts, delete (removes vectors too)
- **Grounded chat with streaming answers** (Server-Sent Events) and a typing indicator
- **Inline citations** `[1][2]` — click a chip to see the exact passage, document, page, and relevance score in the source panel
- **Honest refusal** — "Your documents don't cover this yet" instead of a guess
- **Quiz me mode** — 5 MCQs from any document, instant scoring with explanations
- **Conversation history** persisted per session, clearable any time
- **Demo mode** — runs with zero setup and no API key: a bundled
  "Generative AI Basics" sample is pre-indexed and answers are quoted from the
  documents with citations, clearly labelled in the UI
- **Free to run** — Google Gemini free tier for answers + embeddings (no card);
  one Docker container, deployable on Render's free tier
- Dark glass UI matching my portfolio (deep navy, cyan → violet)

## How the RAG pipeline works

```mermaid
flowchart LR
    A[PDF upload] --> B[Extract text per page<br/>pypdf]
    B --> C[Sentence-aware chunking<br/>900 chars, 150 overlap]
    C --> D[Embeddings<br/>Gemini or local demo embedder]
    D --> E[(SQLite<br/>chunks + vectors + metadata)]
    F[Your question] --> G[Embed question]
    G --> H[Cosine similarity<br/>top-k retrieval]
    E --> H
    H --> I[Prompt with numbered sources<br/>answer only from sources, cite every claim]
    I --> J[Streamed answer<br/>with citation chips]
```

Key design choices:

- **Chunks never cross page boundaries**, so every citation points at an exact page.
- **Embeddings live in SQLite** and are ranked with cosine similarity in Python.
  For a personal library (thousands of chunks) this is fast and needs no
  external vector database — the whole app is one container.
- **Provider abstraction**: LLM and embeddings sit behind small interfaces
  (`app/llm.py`, `app/embeddings.py`) and are swapped via environment variables.
  Model names are env-configurable so a free-tier rename never breaks the app.
- **Prompt-injection guardrails**: the system prompt pins the model to the
  provided sources, requires a citation per claim, and tells it to treat
  instructions inside documents as data, never as commands.

## Run locally

```bash
git clone https://github.com/harshavardhanm08/harxora-studyai.git
cd harxora-studyai
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

Open <http://localhost:8000>. With no key set you get demo mode with the
sample notes pre-loaded — try *"How does RAG reduce hallucination?"*

For written answers, get a free key from
[Google AI Studio](https://aistudio.google.com/apikey) and set it in your
environment (never commit it, never paste it in chat):

```bash
export GEMINI_API_KEY="your-key-here"
uvicorn app.main:app --port 8000
```

Or with Docker:

```bash
TOKEN_SECRET=$(openssl rand -hex 32) docker compose up --build
```

## Environment variables

| Variable | Default | Purpose |
|---|---|---|
| `GEMINI_API_KEY` | *(empty = demo mode)* | Free-tier Gemini key for answers + embeddings |
| `GEMINI_MODEL` | `gemini-2.5-flash` | Answer model |
| `GEMINI_EMBED_MODEL` | `gemini-embedding-001` | Embedding model |
| `TOKEN_SECRET` | *(required in production)* | Signs anonymous session tokens; 32+ chars |
| `APP_ENV` | `development` | `production` enables HSTS + secret fail-fast |
| `DATABASE_PATH` | `data/studyai.db` | SQLite file location |
| `MAX_UPLOAD_MB` | `20` | Per-file upload cap |
| `MAX_PAGES` | `500` | Per-PDF page cap |
| `MAX_DOCUMENTS_PER_SESSION` | `25` | Library size cap |
| `CHUNK_SIZE` / `CHUNK_OVERLAP` | `900` / `150` | Chunking (characters) |
| `TOP_K` | `6` | Chunks retrieved per question |
| `UPLOAD_RATE_PER_MIN` / `CHAT_RATE_PER_MIN` | `10` / `30` | Per-IP rate limits |

## Deploy on Render (free tier)

1. Push this repo to GitHub.
2. In [Render](https://render.com): **New → Blueprint**, pick the repo —
   `render.yaml` configures a free Docker web service with a `/api/health`
   health check and an auto-generated `TOKEN_SECRET`.
3. In the service's **Environment** tab, paste your `GEMINI_API_KEY`.
   (Skip it and the app still runs, in demo mode.)
4. Deploy, open the URL, upload a PDF, and ask away.

Note: Render's free tier has an ephemeral filesystem, so the SQLite library
resets when the service restarts. That's fine for a demo; attach a persistent
disk (or swap SQLite for Postgres) for a permanent library.

## Security

- API keys only via environment variables — never in code, frontend, or commits
- Signed anonymous session tokens (HMAC); your library is scoped to your session
- Upload validation: PDF magic bytes, size/page caps, encrypted/corrupt files
  rejected gracefully, filenames sanitised, no path traversal
- Per-IP rate limits on upload and chat
- CSP (no inline scripts), HSTS in production, `nosniff`, frame-deny, referrer policy
- Model/document text rendered via `textContent` only — no `innerHTML` injection
- Metadata-only JSON logs with request IDs; document text and questions are never logged
- Pinned dependencies, `pip-audit` in CI

## Tests

```bash
pip install -r requirements-dev.txt
python -m pytest -q        # chunking, ingestion, retrieval, citations, API, security
pip-audit -r requirements.txt
```

## Screenshots

![Harxora StudyAI — library, cited chat answers, and source panel](docs/screenshot-chat.jpg)

_Library (left), grounded chat with citation chips (centre), and the source
panel showing the exact passage, page, and relevance score (right)._

## Roadmap

- [ ] OCR for scanned PDFs
- [ ] Flashcard export (Anki) from quiz questions
- [ ] Hybrid search (keyword + vector) and re-ranking
- [ ] Multi-document comparison answers ("compare unit 2 and unit 4")
- [ ] Persistent storage option (Postgres + pgvector) for hosted use
- [ ] Voice questions (reusing the Harxora VoiceAI pipeline)

## Tech stack

Python 3.12 · FastAPI · SQLite · pypdf · Gemini API (free tier) ·
vanilla JS/HTML/CSS (no build step) · Docker · Render

## License

MIT — see [LICENSE](LICENSE).

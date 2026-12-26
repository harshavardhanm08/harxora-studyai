# TODO / not-yet-done

Honest list of what still needs a human, a key, or a deploy:

- [ ] **Live Gemini test** — needs a real `GEMINI_API_KEY` (free tier from
      Google AI Studio). Code paths for embeddings, streamed answers, and
      LLM quiz generation are written against the REST API and unit-tested
      around the edges, but have not been exercised against the live service.
      Verify model names (`gemini-2.5-flash`, `gemini-embedding-001`) against
      the account's free-tier availability; both are env-configurable.
- [ ] **Screenshots** for the README after deployment (library + chat,
      source panel, quiz modal).
- [ ] **Deploy on Render** via the Blueprint in `render.yaml`, paste
      `GEMINI_API_KEY` in the Environment tab, and smoke-test the live URL
      with a real textbook PDF.
- [ ] Add `.github/workflows/ci.yml` on GitHub if the push integration
      blocks workflow files (add it via the web UI, contents are in the repo).
- [ ] Try a large real-world PDF (300+ pages, tables, scanned pages) and
      tune `CHUNK_SIZE` / `TOP_K` if answers feel thin.
- [ ] OCR for scanned PDFs (currently rejected with a clear message).
- [ ] Persistent disk / Postgres if the hosted library must survive restarts.

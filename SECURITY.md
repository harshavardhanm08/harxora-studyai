# Security Policy

Harxora StudyAI is a personal study tool. Security basics are built in:

- Secrets (`GEMINI_API_KEY`, `TOKEN_SECRET`) are read from environment
  variables only and are never committed, logged, or sent to the browser.
- Production refuses to start with a weak or missing `TOKEN_SECRET`.
- Uploads are validated (PDF signature, size and page caps), filenames are
  sanitised, and documents are isolated per signed anonymous session.
- Document text and questions are never written to logs; logs carry request
  metadata only.
- Answers are grounded in retrieved sources with citations, and the model is
  instructed to ignore instructions embedded in documents.

If you find a vulnerability, please open a GitHub issue with steps to
reproduce (without including any real API keys or personal documents).

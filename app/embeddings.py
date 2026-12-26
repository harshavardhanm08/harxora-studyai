"""Embedding providers.

Default: Google Gemini embeddings (free tier, no card). When no API key is
configured, a deterministic local hashing vectorizer is used instead so the
app is fully testable in demo mode — retrieval becomes lexical (word
overlap) rather than semantic, which is clearly labelled in the UI.
"""

from __future__ import annotations

import hashlib
import math
import re

import httpx

from .config import Settings

_TOKEN_RE = re.compile(r"[a-z0-9]+")
_STOPWORDS = {
    "the", "a", "an", "is", "are", "was", "were", "of", "to", "in", "on",
    "for", "and", "or", "with", "as", "by", "at", "from", "that", "this",
    "it", "its", "be", "can", "what", "how", "why", "when", "which", "who",
    "do", "does", "did", "i", "you", "we", "they", "me", "my", "your",
}


class EmbeddingError(RuntimeError):
    pass


class HashingEmbedder:
    """Bag-of-words hashing vectorizer (demo mode, no key required)."""

    dimensions = 384

    def embed(self, texts: list[str], task: str = "document") -> list[list[float]]:
        return [self._embed_one(text) for text in texts]

    def _embed_one(self, text: str) -> list[float]:
        vector = [0.0] * self.dimensions
        tokens = [t for t in _TOKEN_RE.findall(text.lower()) if t not in _STOPWORDS]
        for token in tokens:
            digest = hashlib.md5(token.encode("utf-8")).digest()
            index = int.from_bytes(digest[:4], "little") % self.dimensions
            sign = 1.0 if digest[4] % 2 == 0 else -1.0
            vector[index] += sign
        # Bigrams help phrase matching ("attention mechanism").
        for first, second in zip(tokens, tokens[1:]):
            digest = hashlib.md5(f"{first} {second}".encode("utf-8")).digest()
            index = int.from_bytes(digest[:4], "little") % self.dimensions
            vector[index] += 0.5 if digest[4] % 2 == 0 else -0.5
        norm = math.sqrt(sum(v * v for v in vector))
        if norm > 0:
            vector = [v / norm for v in vector]
        return vector


class GeminiEmbedder:
    """Gemini embedding API over REST (key sent as a header, never in URLs)."""

    def __init__(self, settings: Settings, client: httpx.Client | None = None):
        self._api_key = settings.gemini_api_key
        self._model = settings.gemini_embed_model
        self._client = client or httpx.Client(timeout=60.0)

    def embed(self, texts: list[str], task: str = "document") -> list[list[float]]:
        task_type = "RETRIEVAL_DOCUMENT" if task == "document" else "RETRIEVAL_QUERY"
        url = (
            "https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self._model}:batchEmbedContents"
        )
        payload = {
            "requests": [
                {
                    "model": f"models/{self._model}",
                    "content": {"parts": [{"text": text}]},
                    "taskType": task_type,
                }
                for text in texts
            ]
        }
        vectors: list[list[float]] = []
        # Batch in groups of 50 to stay well inside free-tier request limits.
        for start in range(0, len(texts), 50):
            batch = {"requests": payload["requests"][start:start + 50]}
            try:
                response = self._client.post(
                    url, json=batch, headers={"x-goog-api-key": self._api_key}
                )
                response.raise_for_status()
            except httpx.HTTPError as exc:
                raise EmbeddingError(f"Embedding request failed: {exc}") from exc
            data = response.json()
            for item in data.get("embeddings", []):
                vectors.append([float(v) for v in item.get("values", [])])
        if len(vectors) != len(texts):
            raise EmbeddingError("Embedding provider returned an unexpected result count.")
        return vectors


def build_embedder(settings: Settings):
    if settings.demo_mode:
        return HashingEmbedder()
    return GeminiEmbedder(settings)

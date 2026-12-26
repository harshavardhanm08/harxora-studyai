"""Quiz generation: LLM-written MCQs, or cloze-style MCQs in demo mode."""

from __future__ import annotations

import random
import re

from .chunking import split_sentences
from .db import StoredChunk
from .llm import GeminiAnswerer, LLMError

_KEYWORD_RE = re.compile(r"\b[A-Za-z][A-Za-z\-]{4,}\b")
_COMMON = {
    "which", "there", "their", "these", "those", "about", "would", "could",
    "should", "because", "between", "through", "before", "after", "where",
    "when", "while", "being", "other", "every", "first", "using", "used",
    "model", "models",
}


def demo_quiz(chunks: list[StoredChunk], count: int = 5, seed: int = 42) -> list[dict]:
    """Build fill-in-the-blank MCQs from document sentences (no key needed)."""
    rng = random.Random(seed)
    sentences: list[tuple[str, int]] = []
    vocabulary: set[str] = set()
    for chunk in chunks:
        for sentence in split_sentences(chunk.text):
            words = [w for w in _KEYWORD_RE.findall(sentence)
                     if w.lower() not in _COMMON]
            vocabulary.update(w.lower() for w in words)
            if 60 <= len(sentence) <= 240 and words:
                sentences.append((sentence, chunk.page_number))
    if not sentences or len(vocabulary) < 8:
        raise LLMError(
            "This document does not have enough text to build a quiz in demo mode. "
            "Add a Gemini API key for generated questions."
        )
    rng.shuffle(sentences)
    questions: list[dict] = []
    used_answers: set[str] = set()
    for sentence, page in sentences:
        if len(questions) >= count:
            break
        candidates = [w for w in _KEYWORD_RE.findall(sentence)
                      if w.lower() not in _COMMON and w.lower() not in used_answers]
        if not candidates:
            continue
        answer = max(candidates, key=len)
        distractors = [w for w in vocabulary
                       if w != answer.lower() and abs(len(w) - len(answer)) <= 4]
        if len(distractors) < 3:
            continue
        rng.shuffle(distractors)
        options = [answer] + [d.capitalize() if answer[:1].isupper() else d
                              for d in distractors[:3]]
        rng.shuffle(options)
        blanked = re.sub(rf"\b{re.escape(answer)}\b", "_____", sentence, count=1)
        questions.append(
            {
                "question": f"Fill in the blank (page {page}): {blanked}",
                "options": options,
                "answer_index": options.index(answer),
                "explanation": f"The document says: \"{sentence}\" (page {page}).",
            }
        )
        used_answers.add(answer.lower())
    if not questions:
        raise LLMError("Could not build a quiz from this document.")
    return questions


def make_quiz(answerer, chunks: list[StoredChunk], count: int = 5) -> list[dict]:
    if isinstance(answerer, GeminiAnswerer):
        excerpts = "\n\n".join(
            f"(page {c.page_number}) {c.text}" for c in chunks[:12]
        )
        return answerer.quiz(excerpts, count=count)
    return demo_quiz(chunks, count=count)

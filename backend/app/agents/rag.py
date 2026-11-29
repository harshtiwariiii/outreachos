"""Per-account knowledge base for Retrieval-Augmented Generation.

Documents are split into overlapping word windows and embedded with an Ollama
embedding model. At query time chunks are ranked by cosine similarity; if
embeddings are unavailable we fall back to keyword overlap so retrieval still
works offline.
"""

from __future__ import annotations

import logging
import math
import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import models
from ..services import llm

log = logging.getLogger(__name__)

CHUNK_WORDS = 120
OVERLAP_WORDS = 25
_WORD = re.compile(r"[a-z0-9]+")
_STOP = {
    "the", "and", "for", "with", "that", "this", "are", "was", "from", "have", "has",
    "their", "they", "our", "its", "into", "about", "will", "can", "you", "your", "not",
}


def chunk_text(text: str, size: int = CHUNK_WORDS, overlap: int = OVERLAP_WORDS) -> list[str]:
    words = text.split()
    if not words:
        return []
    step = max(1, size - overlap)
    chunks = []
    for start in range(0, len(words), step):
        chunks.append(" ".join(words[start : start + size]))
        if start + size >= len(words):
            break
    return chunks


def cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=False))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


def _tokens(text: str) -> set[str]:
    return {t for t in _WORD.findall(text.lower()) if len(t) > 2 and t not in _STOP}


def keyword_score(query: str, chunk: str) -> float:
    q, c = _tokens(query), _tokens(chunk)
    return len(q & c) / math.sqrt(len(c) or 1) if q else 0.0


def add_document(db: Session, account: models.Account, title: str, content: str) -> models.KnowledgeDoc:
    doc = models.KnowledgeDoc(account_id=account.id, title=title, content=content)
    pieces = chunk_text(content)
    try:
        vectors: list[list[float] | None] = list(llm.embed(pieces))
    except llm.LLMError as exc:
        log.info("Storing knowledge without embeddings: %s", exc)
        vectors = [None] * len(pieces)
    doc.chunks = [
        models.KnowledgeChunk(account_id=account.id, content=p, embedding=v)
        for p, v in zip(pieces, vectors, strict=True)
    ]
    db.add(doc)
    db.commit()
    db.refresh(doc)
    return doc


def retrieve(db: Session, account_id: int, query: str, k: int = 4) -> list[str]:
    chunks = db.scalars(
        select(models.KnowledgeChunk).where(models.KnowledgeChunk.account_id == account_id)
    ).all()
    if not chunks:
        return []

    embedded = [c for c in chunks if c.embedding]
    if embedded:
        try:
            [qvec] = llm.embed([query])
            ranked = sorted(embedded, key=lambda c: cosine(qvec, c.embedding), reverse=True)
            return [c.content for c in ranked[:k]]
        except llm.LLMError as exc:
            log.info("Query embedding failed, using keyword retrieval: %s", exc)

    ranked = sorted(chunks, key=lambda c: keyword_score(query, c.content), reverse=True)
    return [c.content for c in ranked[:k]]

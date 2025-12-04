from typing import List, Tuple
import math

# Very small in-memory vector store: list of (embedding, chunk)
_STORE: List[Tuple[List[float], str]] = []


def add_to_store(embedding: List[float], chunk: str) -> None:
    _STORE.append((embedding, chunk))


def _cosine(a: List[float], b: List[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na * nb == 0:
        return 0.0
    return dot / (na * nb)


def search(query_embedding: List[float], top_k: int = 3) -> List[str]:
    """Return top_k most similar chunks."""
    scored = [(_cosine(query_embedding, e), c) for e, c in _STORE]
    scored.sort(reverse=True, key=lambda x: x[0])
    return [c for _, c in scored[:top_k]]

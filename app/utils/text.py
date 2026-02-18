import math
from typing import Iterable


def chunk_text(text: str, chunk_size: int, overlap: int) -> list[str]:
    clean = text.strip()
    if not clean:
        return []

    if chunk_size <= 0:
        return [clean]

    chunks: list[str] = []
    step = max(1, chunk_size - max(overlap, 0))
    start = 0

    while start < len(clean):
        piece = clean[start : start + chunk_size].strip()
        if piece:
            chunks.append(piece)
        start += step

    return chunks


def cosine_similarity(a: Iterable[float], b: Iterable[float]) -> float:
    va = list(a)
    vb = list(b)
    if not va or not vb or len(va) != len(vb):
        return 0.0

    dot = sum(x * y for x, y in zip(va, vb, strict=True))
    norm_a = math.sqrt(sum(x * x for x in va))
    norm_b = math.sqrt(sum(y * y for y in vb))
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)

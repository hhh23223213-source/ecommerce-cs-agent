"""Hybrid policy retrieval: keyword scoring (0.74 threshold) + embedding similarity.

Only chunks from documents in status 「已生效」 take part. The retrieval contract mirrors
the RAG design in the project doc: top-k + score threshold + source metadata.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

MIN_RELEVANCE = 0.74
VEC_MIN_SIMILARITY = 0.62


@dataclass
class ChunkRecord:
    chunk_id: str
    doc_id: str
    doc_title: str
    doc_category: str
    doc_version: str
    doc_effective_at: str
    heading: str
    text: str
    terms: list[str] = field(default_factory=list)
    embedding: list[float] | None = None


def normalize(text: str) -> str:
    return "".join(text.split()).lower()


def cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)


def retrieve_policy(
    query: str,
    category: str | None,
    chunks: list[ChunkRecord],
    top_k: int = 2,
    *,
    query_embedding: list[float] | None = None,
    min_relevance: float = MIN_RELEVANCE,
    vec_min_similarity: float = VEC_MIN_SIMILARITY,
) -> list[dict]:
    q = normalize(query)
    scored: list[tuple[float, ChunkRecord]] = []

    for chunk in chunks:
        raw = 0.0
        hits = 0
        for term in chunk.terms:
            normalized_term = normalize(term)
            if normalized_term and normalized_term in q:
                raw += 2.4
                hits += 1
        if category and chunk.doc_category == category:
            raw += 1.2

        kw_score = 0.0
        kw_pass = False
        if hits > 0:
            kw_score = round(min(0.96, 0.55 + 0.44 * (1 - math.exp(-raw / 8))), 2)
            kw_pass = kw_score >= min_relevance

        vec_score = 0.0
        vec_pass = False
        if query_embedding and chunk.embedding and len(query_embedding) == len(chunk.embedding):
            similarity = cosine_similarity(query_embedding, chunk.embedding)
            if similarity >= vec_min_similarity:
                vec_score = round(0.74 + min(0.22, (similarity - vec_min_similarity) / 0.28 * 0.22), 2)
                vec_pass = True

        if not (kw_pass or vec_pass):
            continue

        score = max(kw_score if kw_pass else 0.0, vec_score if vec_pass else 0.0)
        if kw_pass and vec_pass:
            score = min(0.97, score + 0.02)
        scored.append((round(score, 2), chunk))

    scored.sort(key=lambda pair: (-pair[0], pair[1].chunk_id))
    return [
        {
            "docId": chunk.doc_id,
            "docTitle": chunk.doc_title,
            "chunkId": chunk.chunk_id,
            "section": chunk.heading,
            "version": chunk.doc_version,
            "snippet": chunk.text,
            "score": score,
            "effectiveAt": chunk.doc_effective_at,
        }
        for score, chunk in scored[:top_k]
    ]

from __future__ import annotations

from app.rag import embeddings as embeddings_module
from app.rag.retrieval import ChunkRecord, cosine_similarity, retrieve_policy
from app.services import knowledge as knowledge_service


def _chunk(chunk_id: str, doc: str, category: str, text: str, terms: list[str], embedding=None) -> ChunkRecord:
    return ChunkRecord(
        chunk_id=chunk_id,
        doc_id=doc,
        doc_title="测试文档",
        doc_category=category,
        doc_version="v1.0",
        doc_effective_at="2026-12-01",
        heading=chunk_id,
        text=text,
        terms=terms,
        embedding=embedding,
    )


def test_keyword_scores_respect_threshold_and_ranking():
    chunks = [
        _chunk("d-1", "k-digital", "数码", "主机未激活可申请", ["耳机", "激活", "拆封"]),
        _chunk("d-2", "k-digital", "数码", "已激活不支持无理由", ["激活", "已激活", "不支持"]),
        _chunk("l-1", "k-logistics", "物流", "物流签收异常", ["物流", "没收到"]),
    ]
    hits = retrieve_policy("耳机 拆封 激活 能退吗", "数码", chunks, top_k=2)
    assert [hit["chunkId"] for hit in hits] == ["d-1"]
    assert all(hit["score"] >= 0.74 for hit in hits)

    # One keyword hit alone stays below the 0.74 threshold; a second hit clears it.
    assert retrieve_policy("激活", None, chunks, top_k=3) == []
    assert any(hit["chunkId"] == "d-2" for hit in retrieve_policy("激活 已激活", None, chunks, top_k=3))

    # Irrelevant query returns nothing instead of guessing.
    assert retrieve_policy("价保 差价 补差", None, chunks, top_k=3) == []


def test_vector_similarity_can_recall_without_keyword_overlap():
    chunks = [
        _chunk("sem-1", "k-x", "数码", "语义相关片段", ["毫不相关"], embedding=[1.0, 0.0, 0.0]),
        _chunk("sem-2", "k-x", "数码", "语义无关片段", ["毫不相关"], embedding=[0.0, 1.0, 0.0]),
    ]
    assert cosine_similarity([1.0, 0.0, 0.0], [1.0, 0.0, 0.0]) == 1.0
    hits = retrieve_policy("something else entirely", None, chunks, top_k=2, query_embedding=[1.0, 0.0, 0.0])
    assert [hit["chunkId"] for hit in hits] == ["sem-1"]
    assert hits[0]["score"] >= 0.96  # 0.74 + 0.22 cap


def test_hybrid_bonus_and_vector_threshold():
    chunks = [
        _chunk("mix-1", "k-x", "数码", "拆封 激活", ["拆封", "激活"], embedding=[0.9, 0.1]),
    ]
    keyword_only = retrieve_policy("拆封 激活", "数码", chunks, top_k=1)
    hybrid = retrieve_policy("拆封 激活", "数码", chunks, top_k=1, query_embedding=[0.9, 0.1])
    assert keyword_only and hybrid
    assert hybrid[0]["score"] >= keyword_only[0]["score"]
    # Below the vector threshold (cosine 0.55 here) the embedding must not contribute.
    below = retrieve_policy("完全无关查询", None, chunks, top_k=1, query_embedding=[0.1, 0.9])
    assert below == []


def test_seeded_knowledge_base_retrieval_contract(db_session, client):
    from conftest import auth_header

    admin = auth_header(client, "admin")
    search = client.get("/api/v1/admin/knowledge/search", headers=admin, params={"q": "耳机 拆封 还能退吗"})
    assert search.status_code == 200
    body = search.json()
    assert body["threshold"] == 0.74
    assert body["hits"][0]["chunkId"] == "d-2.1"
    assert body["hits"][0]["docId"] == "k-digital"
    assert all(hit["score"] >= 0.74 for hit in body["hits"])

    draft_only = client.get("/api/v1/admin/knowledge/search", headers=admin, params={"q": "赠品 折抵 价保"})
    assert draft_only.json()["hits"] == []  # draft document k-promo never participates

    documents = client.get("/api/v1/admin/knowledge/documents", headers=admin).json()["documents"]
    assert len(documents) == 6
    assert sum(len(doc["sections"]) for doc in documents) == 18
    effective_chunks = knowledge_service.load_chunks(db_session, effective_only=True)
    assert all(chunk.doc_id != "k-promo" for chunk in effective_chunks)

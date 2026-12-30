"""Knowledge base: chunking, embedding/indexing, status changes and hybrid retrieval."""

from __future__ import annotations

import re
import uuid
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from ..agent.llm import LLMClient
from ..core.clock import now_iso
from ..core.errors import api_error, not_found
from ..models import KnowledgeChunk, KnowledgeDocument
from ..rag.embeddings import EmbeddingService
from ..rag.retrieval import MIN_RELEVANCE, VEC_MIN_SIMILARITY, ChunkRecord, retrieve_policy
from . import audit as audit_service
from .serializers import serialize_doc

DOC_CATEGORIES = ("退换货", "数码", "家电", "物流", "退款", "活动")
DOC_STATUSES = ("已生效", "索引中", "草稿", "已停用")


def embed_text_for(doc_title: str, heading: str, text: str) -> str:
    return f"{doc_title} · {heading}\n{text}"


def parse_sections(content: str, title: str, keywords: list[str], category: str) -> list[dict]:
    """Split markdown-ish content by `#`/`##`/`###` headings, mirroring the frontend parser."""
    lines = content.replace("\r\n", "\n").split("\n")
    sections: list[dict] = []
    heading = ""
    buffer: list[str] = []

    def flush() -> None:
        nonlocal heading, buffer
        text = "\n".join(buffer).strip()
        buffer = []
        if not text:
            return
        index = len(sections) + 1
        heading_text = heading or f"{title} · 正文 {index}"
        heading_terms = [
            part.strip()
            for part in re.split(r"[\s、，,：:（）()]+", heading_text)
            if len(part.strip()) >= 2
        ]
        terms = list(dict.fromkeys([*keywords, category, *heading_terms]))
        sections.append({"id": f"c-{index}", "heading": heading_text, "text": text, "terms": [t for t in terms if t]})
        heading = ""

    for line in lines:
        matched = re.match(r"^#{1,3}\s+(.+)$", line)
        if matched:
            flush()
            heading = matched.group(1).strip()
        else:
            buffer.append(line)
    flush()

    if not sections:
        sections.append(
            {
                "id": "c-1",
                "heading": f"{title} · 正文",
                "text": content.strip() or "（空文档）",
                "terms": list(dict.fromkeys([*keywords, category])),
            }
        )
    return sections


def parse_keywords(raw: str | None) -> list[str]:
    if not raw:
        return []
    return [word for word in re.split(r"[,，、\s]+", raw) if len(word.strip()) >= 2]


def list_docs(db: Session, *, include_embeddings: bool = False) -> list[dict]:
    docs = db.scalars(
        select(KnowledgeDocument).options(selectinload(KnowledgeDocument.chunks)).order_by(KnowledgeDocument.sort)
    ).all()
    return [serialize_doc(doc, include_embeddings=include_embeddings) for doc in docs]


def get_doc_or_404(db: Session, doc_id: str) -> KnowledgeDocument:
    doc = db.scalar(
        select(KnowledgeDocument).options(selectinload(KnowledgeDocument.chunks)).where(KnowledgeDocument.id == doc_id)
    )
    if doc is None:
        raise not_found("知识文档不存在")
    return doc


def create_document(
    db: Session,
    *,
    title: str,
    category: str,
    version: str,
    effective_at: str | None,
    content: str,
    keywords: str | None,
    source: str | None,
    owner: str,
) -> KnowledgeDocument:
    if category not in DOC_CATEGORIES:
        raise api_error(422, "invalid_category", f"不支持的文档分类：{category}")
    title = title.strip()
    if not title:
        raise api_error(422, "invalid_title", "请填写文档标题")
    if len(content.strip()) < 20:
        raise api_error(422, "content_too_short", "正文至少需要 20 个字，才能切分为可检索片段")

    doc_id = f"k-up-{uuid.uuid4().hex[:8]}"
    keyword_list = parse_keywords(keywords)
    parsed = parse_sections(content, title, keyword_list, category)
    min_sort = db.scalar(select(func.min(KnowledgeDocument.sort))) or 0
    now = now_iso()
    doc = KnowledgeDocument(
        id=doc_id,
        title=title,
        category=category,
        version=(version or "v0.1").strip(),
        status="索引中",
        effective_at=effective_at or date.today().isoformat(),
        updated_at=now,
        owner=owner,
        source=(source or "手动上传").strip(),
        usage_count=0,
        sort=int(min_sort) - 1,
    )
    for index, section in enumerate(parsed, start=1):
        chunk_id = f"{doc_id}-c-{index}"
        doc.chunks.append(
            KnowledgeChunk(
                id=chunk_id,
                seq=index,
                heading=section["heading"],
                text=section["text"],
                terms=section["terms"],
                embedding=None,
            )
        )
    db.add(doc)
    db.flush()
    return doc


def index_document(db: Session, doc: KnowledgeDocument, llm: LLMClient, embeddings: EmbeddingService) -> dict:
    """Compute embeddings for chunks that lack them. Degrades to keyword-only when unavailable."""
    pending = [chunk for chunk in doc.chunks if not chunk.embedding]
    embedded = 0
    warning: str | None = None
    if pending and llm.enabled:
        texts = [embed_text_for(doc.title, chunk.heading, chunk.text) for chunk in pending]
        vectors = embeddings.embed_texts(texts)
        if vectors is not None:
            now = now_iso()
            for chunk, vector in zip(pending, vectors):
                chunk.embedding = vector
                chunk.embedding_model = llm.embedding_model
                chunk.embedded_at = now
                embedded += 1
        else:
            warning = "向量服务暂时不可用，已启用关键词检索回退"
    elif pending:
        warning = "LLM 未启用，仅启用关键词检索"
    total_embedded = len([chunk for chunk in doc.chunks if chunk.embedding])
    return {
        "doc": doc,
        "total_chunks": len(doc.chunks),
        "embedded_chunks": total_embedded,
        "newly_embedded": embedded,
        "embedding_model": llm.embedding_model if total_embedded else None,
        "warning": warning,
    }


def set_document_status(
    db: Session,
    doc: KnowledgeDocument,
    status: str,
    *,
    actor: str,
    llm: LLMClient,
    embeddings: EmbeddingService,
) -> dict:
    if status not in DOC_STATUSES:
        raise api_error(422, "invalid_status", f"不支持的文档状态：{status}")
    previous = doc.status
    result: dict = {"doc": doc, "index": None}
    if status == "已生效":
        index_result = index_document(db, doc, llm, embeddings)
        result["index"] = {key: value for key, value in index_result.items() if key != "doc"}
        doc.status = "已生效"
        doc.updated_at = now_iso()
        audit_service.record_audit(
            db,
            actor=actor,
            tool="knowledge_index" if previous in ("索引中", "草稿") else "knowledge_enable",
            target=f"{doc.id} · {doc.version}",
            summary=(
                f"《{doc.title}》{doc.version} 已生效：{index_result['total_chunks']} 个切片，"
                f"{index_result['embedded_chunks']} 个已向量化（{llm.embedding_model if llm.enabled else '未启用 LLM'}）"
            ),
            kind="tool",
            risk="低",
        )
    elif status == "已停用":
        doc.status = "已停用"
        doc.updated_at = now_iso()
        audit_service.record_audit(
            db,
            actor=actor,
            tool="knowledge_disable",
            target=doc.id,
            summary=f"《{doc.title}》{doc.version} 已停用，不再参与检索",
            kind="tool",
            risk="低",
        )
    else:
        doc.status = status
        doc.updated_at = now_iso()
    db.flush()
    return result


def load_chunks(db: Session, *, effective_only: bool = True) -> list[ChunkRecord]:
    stmt = (
        select(KnowledgeChunk, KnowledgeDocument)
        .join(KnowledgeDocument, KnowledgeChunk.document_id == KnowledgeDocument.id)
        .order_by(KnowledgeDocument.sort, KnowledgeChunk.seq)
    )
    if effective_only:
        stmt = stmt.where(KnowledgeDocument.status == "已生效")
    records: list[ChunkRecord] = []
    for chunk, doc in db.execute(stmt).all():
        records.append(
            ChunkRecord(
                chunk_id=chunk.id,
                doc_id=doc.id,
                doc_title=doc.title,
                doc_category=doc.category,
                doc_version=doc.version,
                doc_effective_at=doc.effective_at,
                heading=chunk.heading,
                text=chunk.text,
                terms=list(chunk.terms or []),
                embedding=list(chunk.embedding) if chunk.embedding else None,
            )
        )
    return records


def search_policy(
    db: Session,
    query: str,
    *,
    category: str | None = None,
    top_k: int = 3,
    embeddings: EmbeddingService,
) -> dict:
    query = query.strip()
    if not query:
        return {
            "query": query,
            "threshold": MIN_RELEVANCE,
            "vectorThreshold": VEC_MIN_SIMILARITY,
            "hybrid": False,
            "hits": [],
        }
    chunks = load_chunks(db, effective_only=True)
    query_embedding = embeddings.embed_query(query)
    hits = retrieve_policy(
        query,
        category,
        chunks,
        top_k,
        query_embedding=query_embedding,
        min_relevance=MIN_RELEVANCE,
        vec_min_similarity=VEC_MIN_SIMILARITY,
    )
    return {
        "query": query,
        "threshold": MIN_RELEVANCE,
        "vectorThreshold": VEC_MIN_SIMILARITY,
        "hybrid": query_embedding is not None,
        "hits": hits,
    }


def increment_usage(db: Session, citations: list[dict]) -> None:
    doc_ids = {citation.get("docId") for citation in citations if citation.get("docId")}
    for doc_id in doc_ids:
        doc = db.get(KnowledgeDocument, doc_id)
        if doc is not None:
            doc.usage_count = (doc.usage_count or 0) + 1

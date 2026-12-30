"""Knowledge base management: documents, indexing (embeddings), status, retrieval test."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from ...agent.llm import get_llm
from ...core.db import get_db
from ...core.errors import api_error
from ...models import User
from ...rag.retrieval import MIN_RELEVANCE, VEC_MIN_SIMILARITY
from ...schemas import DocCreateRequest, DocStatusRequest
from ...services import audit as audit_service
from ...services import chat as chat_service
from ...services import knowledge as knowledge_service
from ...services.serializers import serialize_doc
from ..deps import require_roles

router = APIRouter(prefix="/admin/knowledge", tags=["knowledge"])

STAFF = require_roles("agent", "admin")
ADMIN = require_roles("admin")


@router.get("/documents")
def list_documents(user: User = Depends(STAFF), db: Session = Depends(get_db)) -> dict:
    return {
        "documents": knowledge_service.list_docs(db, include_embeddings=True),
        "threshold": MIN_RELEVANCE,
        "vectorThreshold": VEC_MIN_SIMILARITY,
        "embeddingModel": get_llm().embedding_model,
    }


@router.post("/documents", status_code=status.HTTP_201_CREATED)
def create_document(
    payload: DocCreateRequest, user: User = Depends(ADMIN), db: Session = Depends(get_db)
) -> dict:
    doc = knowledge_service.create_document(
        db,
        title=payload.title,
        category=payload.category,
        version=payload.version,
        effective_at=payload.effectiveAt,
        content=payload.content,
        keywords=payload.keywords,
        source=payload.source,
        owner=user.display_name,
    )
    audit_service.record_audit(
        db,
        actor=f"运营 {user.display_name}",
        tool="knowledge_upload",
        target=f"{doc.id} · {doc.version}",
        summary=f"上传《{doc.title}》，按标题切分为 {len(doc.chunks)} 个片段，状态：索引中",
        kind="tool",
        risk="低",
    )
    db.commit()
    return {"document": serialize_doc(doc, include_embeddings=True)}


@router.post("/documents/{doc_id}/index")
def index_document(doc_id: str, user: User = Depends(ADMIN), db: Session = Depends(get_db)) -> dict:
    doc = knowledge_service.get_doc_or_404(db, doc_id)
    previous = doc.status
    llm = get_llm()
    index_result = knowledge_service.index_document(db, doc, llm, chat_service.get_embeddings())
    if previous in ("索引中", "草稿"):
        doc.status = "已生效"
        doc.updated_at = knowledge_service.now_iso()
    audit_service.record_audit(
        db,
        actor=f"运营 {user.display_name}",
        tool="knowledge_index",
        target=f"{doc.id} · {doc.version}",
        summary=(
            f"《{doc.title}》{doc.version} 完成索引：{index_result['embedded_chunks']}/{index_result['total_chunks']} 个切片已向量化"
            + (f"（{index_result['warning']}）" if index_result["warning"] else "")
        ),
        kind="tool",
        risk="低",
    )
    db.commit()
    return {
        "document": serialize_doc(doc, include_embeddings=True),
        "index": {key: value for key, value in index_result.items() if key != "doc"},
    }


@router.patch("/documents/{doc_id}")
def update_document_status(
    doc_id: str, payload: DocStatusRequest, user: User = Depends(ADMIN), db: Session = Depends(get_db)
) -> dict:
    doc = knowledge_service.get_doc_or_404(db, doc_id)
    result = knowledge_service.set_document_status(
        db,
        doc,
        payload.status,
        actor=f"运营 {user.display_name}",
        llm=get_llm(),
        embeddings=chat_service.get_embeddings(),
    )
    db.commit()
    return {
        "document": serialize_doc(doc, include_embeddings=True),
        "index": result.get("index"),
    }


@router.get("/search")
def search(
    q: str = Query(..., min_length=1, max_length=200),
    top_k: int = Query(3, ge=1, le=8),
    category: str | None = None,
    user: User = Depends(STAFF),
    db: Session = Depends(get_db),
) -> dict:
    if not q.strip():
        raise api_error(422, "empty_query", "检索词不能为空")
    return knowledge_service.search_policy(db, q, category=category, top_k=top_k, embeddings=chat_service.get_embeddings())

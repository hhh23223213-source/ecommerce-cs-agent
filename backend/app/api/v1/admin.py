"""System endpoints: health, metadata and demo data reset."""

from __future__ import annotations

from pathlib import Path
from urllib.parse import urlparse

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ...agent.policy import RULE_VERSION
from ...core.config import settings
from ...core.db import get_db
from ...core.errors import api_error
from ...models import User
from ...rag.retrieval import MIN_RELEVANCE, VEC_MIN_SIMILARITY
from ...seed import seed_database
from ..deps import require_roles

router = APIRouter(tags=["system"])


@router.get("/health")
def health() -> dict:
    from ...agent.llm import get_llm

    llm = get_llm()
    parsed = urlparse(llm.base_url)
    return {
        "status": "ok",
        "service": settings.app_name,
        "version": settings.app_version,
        "llm": {
            "enabled": llm.enabled,
            "model": llm.model,
            "embeddingModel": llm.embedding_model,
            "endpointHost": parsed.netloc,
        },
        "demoAuth": settings.demo_auth_enabled,
        "database": "sqlite" if settings.resolved_database_url.startswith("sqlite") else "external",
    }


@router.get("/meta")
def meta() -> dict:
    import json

    seed_path = Path(__file__).resolve().parents[3] / "seed" / "seed.json"
    try:
        seed_meta = json.loads(seed_path.read_text(encoding="utf-8"))
        today = seed_meta.get("analytics", {}).get("today", {})
    except (OSError, ValueError):
        today = {}
    return {
        "storeName": "栖岸优选",
        "productName": "澄舟售后",
        "workspaceScope": "栖岸优选 · 售后中心",
        "ruleVersion": RULE_VERSION,
        "retrieval": {
            "minRelevance": MIN_RELEVANCE,
            "vectorMinSimilarity": VEC_MIN_SIMILARITY,
            "llmModel": settings.llm_model,
            "embeddingModel": settings.llm_embedding_model,
            "llmEnabled": settings.llm_ready,
        },
        "snapshotAt": today.get("date"),
    }


@router.post("/admin/demo/reset")
def reset_demo(user: User = Depends(require_roles("agent", "admin")), db: Session = Depends(get_db)) -> dict:
    """Demo utility: rebuild the SQLite database from the seed snapshot."""
    try:
        counts = seed_database(db, embed=settings.llm_ready, reset_schema=True)
    except Exception as exc:  # pragma: no cover - defensive
        db.rollback()
        raise api_error(500, "reset_failed", f"重置演示数据失败：{exc}") from exc
    return {"ok": True, "resetBy": user.display_name, "counts": counts}

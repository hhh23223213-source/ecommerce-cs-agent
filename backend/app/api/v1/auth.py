"""Authentication: password login + demo role session (for the local showcase)."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from ...core.config import settings
from ...core.db import get_db
from ...core.errors import api_error
from ...core.security import create_access_token, verify_password
from ...models import Customer, User
from ...schemas import DemoSessionRequest, LoginRequest
from ...services.serializers import serialize_user
from ..deps import get_current_user

router = APIRouter(prefix="/auth", tags=["auth"])

DEMO_ACCOUNTS = {
    "customer": {"username": "linzhixia", "hint": "消费者 · 林知夏（订单 / 在线售后 / 我的工单）"},
    "agent": {"username": "zhouyuan", "hint": "客服 · 周予安（会话工作台）"},
    "admin": {"username": "shenyan", "hint": "运营 · 沈砚（看板 / 知识库 / 规则 / 审计）"},
}


def _session_payload(db: Session, user: User) -> dict:
    token, expires_in = create_access_token(user.id, user.role)
    customer = db.get(Customer, user.customer_id) if user.customer_id else None
    return {
        "accessToken": token,
        "tokenType": "bearer",
        "expiresIn": expires_in,
        "user": serialize_user(user, customer),
    }


@router.post("/login")
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> dict:
    user = db.scalar(select(User).where(User.username == payload.username.strip()))
    if user is None or not user.is_active or not verify_password(payload.password, user.password_hash):
        raise api_error(401, "invalid_credentials", "用户名或密码不正确")
    return _session_payload(db, user)


@router.post("/demo-session")
def demo_session(payload: DemoSessionRequest, db: Session = Depends(get_db)) -> dict:
    if not settings.demo_auth_enabled:
        raise api_error(403, "demo_disabled", "演示账号登录已关闭，请使用账号密码登录")
    account = DEMO_ACCOUNTS.get(payload.role)
    if account is None:
        raise api_error(422, "invalid_role", "不支持的演示角色")
    user = db.scalar(select(User).where(User.username == account["username"]))
    if user is None or not user.is_active:
        raise api_error(404, "demo_account_missing", "演示账号不存在，请先初始化数据库")
    return _session_payload(db, user)


@router.get("/demo-accounts")
def demo_accounts() -> dict:
    if not settings.demo_auth_enabled:
        return {"enabled": False, "accounts": []}
    return {
        "enabled": True,
        "passwordHint": settings.demo_password,
        "accounts": [
            {"role": role, "username": item["username"], "hint": item["hint"]}
            for role, item in DEMO_ACCOUNTS.items()
        ],
    }


@router.get("/me")
def me(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    customer = db.get(Customer, user.customer_id) if user.customer_id else None
    return {"user": serialize_user(user, customer)}

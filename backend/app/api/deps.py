"""Shared FastAPI dependencies: DB session, current user, role guards."""

from __future__ import annotations

from collections.abc import Callable

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from ..core.db import get_db
from ..core.errors import api_error
from ..core.security import decode_access_token
from ..models import Customer, User

_bearer = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None or credentials.scheme.lower() != "bearer" or not credentials.credentials:
        raise api_error(401, "unauthorized", "请先登录后再访问")
    payload = decode_access_token(credentials.credentials)
    if not payload or not payload.get("sub"):
        raise api_error(401, "unauthorized", "登录状态已失效，请重新登录")
    user = db.get(User, payload["sub"])
    if user is None or not user.is_active:
        raise api_error(401, "unauthorized", "账号不存在或已停用")
    return user


def require_roles(*roles: str) -> Callable[..., User]:
    allowed = set(roles)

    def dependency(user: User = Depends(get_current_user)) -> User:
        if user.role not in allowed:
            raise api_error(403, "forbidden", "当前账号无权执行该操作")
        return user

    return dependency


def customer_for(db: Session, user: User) -> Customer:
    if user.role != "customer" or not user.customer_id:
        raise api_error(403, "customer_only", "该接口仅面向消费者账号")
    customer = db.get(Customer, user.customer_id)
    if customer is None:
        raise api_error(404, "customer_missing", "客户档案不存在")
    return customer


__all__ = ["customer_for", "get_current_user", "get_db", "require_roles"]

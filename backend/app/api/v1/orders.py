"""Orders & logistics: customers only see their own orders; staff can view all."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ...core.db import get_db
from ...core.errors import not_found
from ...models import User
from ...services import orders as orders_service
from ..deps import customer_for, get_current_user

router = APIRouter(prefix="/orders", tags=["orders"])


def _scope_customer_id(db: Session, user: User) -> str | None:
    if user.role == "customer":
        return customer_for(db, user).id
    return None


@router.get("")
def list_orders(
    customer_id: str | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    scope = _scope_customer_id(db, user)
    filter_id = scope or (customer_id if user.role in ("agent", "admin") else None)
    return {"orders": orders_service.list_orders_for(db, customer_id=filter_id)}


@router.get("/{order_id}")
def get_order(order_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    scope = _scope_customer_id(db, user)
    order = orders_service.get_order_or_404(db, order_id, customer_id=scope)
    return {"order": orders_service.serialize_one(db, order)}


@router.get("/{order_id}/logistics")
def get_logistics(order_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    scope = _scope_customer_id(db, user)
    order = orders_service.get_order_or_404(db, order_id, customer_id=scope)
    payload = orders_service.serialize_one(db, order)
    logistics = payload.get("logistics")
    if logistics is None:
        raise not_found("该订单暂无物流轨迹")
    return {
        "orderId": order.id,
        "orderNo": order.order_no,
        "orderStatus": order.status,
        "signedAt": order.signed_at,
        "logistics": logistics,
    }

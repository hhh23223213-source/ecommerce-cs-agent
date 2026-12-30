"""Order data access + ownership enforcement + conversion to agent dataclasses."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..agent.data import AfterSalesData, ItemData, LogisticsData, LogisticsEventData, OrderData
from ..core.errors import not_found
from ..models import Customer, Logistics, Order, Product
from .serializers import serialize_order, serialize_orders

_ORDER_LOAD = (
    selectinload(Order.items),
    selectinload(Order.logistics).selectinload(Logistics.events),
    selectinload(Order.after_sales),
)


def _with_relations(stmt):
    return stmt.options(*_ORDER_LOAD)


def list_orders(db: Session, *, customer_id: str | None = None) -> list[Order]:
    stmt = _with_relations(select(Order))
    if customer_id:
        stmt = stmt.where(Order.customer_id == customer_id)
    stmt = stmt.order_by(Order.placed_at.desc())
    return list(db.scalars(stmt).all())


def list_orders_for(db: Session, *, customer_id: str | None = None) -> list[dict]:
    return serialize_orders(db, list_orders(db, customer_id=customer_id))


def get_order_or_404(db: Session, order_id: str, *, customer_id: str | None) -> Order:
    stmt = _with_relations(select(Order).where(Order.id == order_id))
    order = db.scalar(stmt)
    if order is None or (customer_id is not None and order.customer_id != customer_id):
        # Never reveal whether someone else's order exists.
        raise not_found("订单不存在")
    return order


def serialize_one(db: Session, order: Order) -> dict:
    customer = db.get(Customer, order.customer_id)
    return serialize_order(order, customer.name if customer else "")


def order_data_from_orm(order: Order, warranty_days: dict[str, int]) -> OrderData:
    items = [
        ItemData(
            product_id=item.product_id,
            name=item.name,
            short_name=item.short_name,
            art=item.art,
            category=item.category,
            spec=item.spec,
            qty=item.qty,
            unit_price=float(item.unit_price),
            warranty_days=warranty_days.get(item.product_id, 0),
        )
        for item in order.items
    ]
    logistics = None
    if order.logistics is not None:
        logistics = LogisticsData(
            company=order.logistics.company,
            tracking_no=order.logistics.tracking_no,
            status=order.logistics.status,
            events=[
                LogisticsEventData(at=event.at, text=event.text, location=event.location)
                for event in order.logistics.events
            ],
        )
    after_sales = None
    if order.after_sales is not None:
        after_sales = AfterSalesData(
            type=order.after_sales.type,
            status=order.after_sales.status,
            applied_at=order.after_sales.applied_at,
            refund_amount=float(order.after_sales.refund_amount)
            if order.after_sales.refund_amount is not None
            else None,
            note=order.after_sales.note,
        )
    return OrderData(
        id=order.id,
        order_no=order.order_no,
        customer_id=order.customer_id,
        customer_name="",
        items=items,
        shipping_fee=float(order.shipping_fee),
        discount=float(order.discount),
        total=float(order.total),
        status=order.status,
        placed_at=order.placed_at,
        paid_at=order.paid_at,
        signed_at=order.signed_at,
        receiver_masked=order.receiver_masked,
        address_masked=order.address_masked,
        logistics=logistics,
        after_sales=after_sales,
    )


def load_order_data(db: Session, *, customer_id: str | None = None) -> list[OrderData]:
    warranty = {product.id: product.warranty_days for product in db.scalars(select(Product)).all()}
    orders = list_orders(db, customer_id=customer_id)
    return [order_data_from_orm(order, warranty) for order in orders]


def all_order_nos(db: Session) -> set[str]:
    return set(db.scalars(select(Order.order_no)).all())


def product_short_names(db: Session) -> dict[str, str]:
    return {product.id: product.short_name for product in db.scalars(select(Product)).all()}


def serialize_products(db: Session) -> list[dict]:
    from .serializers import serialize_product

    return [serialize_product(product) for product in db.scalars(select(Product)).all()]


__all__ = [
    "all_order_nos",
    "get_order_or_404",
    "list_orders",
    "list_orders_for",
    "load_order_data",
    "serialize_one",
    "serialize_products",
]

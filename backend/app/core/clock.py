"""Time helpers. All timestamps are ISO-8601 strings in +08:00, matching the seed data."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

CST = timezone(timedelta(hours=8))


def now_iso() -> str:
    return datetime.now(CST).strftime("%Y-%m-%dT%H:%M:%S+08:00")


def now_dt() -> datetime:
    return datetime.now(CST).replace(microsecond=0)


def parse_iso(value: str) -> datetime:
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=CST)
    return parsed.astimezone(CST)


def to_iso(dt: datetime) -> str:
    return dt.astimezone(CST).strftime("%Y-%m-%dT%H:%M:%S+08:00")


def add_minutes(iso: str, minutes: int) -> str:
    return to_iso(parse_iso(iso) + timedelta(minutes=minutes))


def add_hours(iso: str, hours: int) -> str:
    return to_iso(parse_iso(iso) + timedelta(hours=hours))


def minutes_between(start_iso: str, end_iso: str) -> int:
    return round((parse_iso(end_iso) - parse_iso(start_iso)).total_seconds() / 60)


def hours_since(iso: str, now: str) -> float:
    return (parse_iso(now) - parse_iso(iso)).total_seconds() / 3600


def date_of(iso: str) -> str:
    return iso[5:10]


def time_of(iso: str) -> str:
    return iso[11:16]


def date_time_of(iso: str) -> str:
    return f"{iso[5:10]} {iso[11:16]}"


def format_money(value: float | Decimal | int) -> str:
    number = float(value)
    sign = "-" if number < 0 else ""
    return f"{sign}¥{abs(number):,.2f}"


def money(value: float | Decimal | int) -> float:
    """JSON-friendly money value rounded to cents."""
    return float(Decimal(str(value)).quantize(Decimal("0.01")))

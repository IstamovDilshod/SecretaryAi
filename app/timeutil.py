from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo


def parse_local(value: str, tz: str) -> datetime:
    """ISO satrni foydalanuvchi vaqt zonasida o'qib, UTC'ga o'tkazadi."""
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=ZoneInfo(tz))
    return dt.astimezone(timezone.utc)


def fmt(dt: datetime | None, tz: str) -> str | None:
    return dt.astimezone(ZoneInfo(tz)).strftime("%Y-%m-%d %H:%M") if dt else None


def day_bounds(day: date, tz: str) -> tuple[datetime, datetime]:
    start = datetime.combine(day, time.min, tzinfo=ZoneInfo(tz))
    return start.astimezone(timezone.utc), (start + timedelta(days=1)).astimezone(timezone.utc)


def valid_tz(name: str) -> bool:
    try:
        ZoneInfo(name)
        return True
    except (KeyError, ValueError, OSError):
        return False
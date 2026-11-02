"""Idade da coleta local; não determina segurança nem atualização do órgão."""
from datetime import datetime, timezone

REFRESH_AFTER_HOURS = 24


def parsed_timestamp(value):
    try:
        stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return stamp.astimezone(timezone.utc) if stamp.tzinfo is not None else None
    except (AttributeError, TypeError, ValueError, OverflowError):
        return None


def freshness(collected_at, now=None):
    stamp = parsed_timestamp(collected_at)
    now = now or datetime.now(timezone.utc)
    hours = (now - stamp).total_seconds() / 3600 if stamp else None
    status = "unknown" if hours is None or hours < 0 else (
        "stale" if hours >= REFRESH_AFTER_HOURS else "recent")
    return {"status": status, "collected_at": collected_at,
            "age_hours": round(hours, 1) if hours is not None and hours >= 0 else None,
            "refresh_after_hours": REFRESH_AFTER_HOURS}


def failed_since(attempt, collected_at):
    attempted = parsed_timestamp(attempt.get("collected_at") or attempt.get("attempted_at"))
    collected = parsed_timestamp(collected_at)
    return bool(attempted and collected and attempted >= collected)

from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo


def next_run(now: datetime, at: time, timezone: ZoneInfo) -> datetime:
    """The next moment it is `at` o'clock in `timezone`, strictly after `now`
    (aware). Daylight saving changes are handled by the time zone."""
    local_now = now.astimezone(timezone)
    candidate = datetime.combine(local_now.date(), at, tzinfo=timezone)
    if candidate <= local_now:
        candidate = datetime.combine(
            local_now.date() + timedelta(days=1), at, tzinfo=timezone
        )
    return candidate

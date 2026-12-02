from datetime import UTC, datetime, time
from zoneinfo import ZoneInfo

import pytest

from apps.worker.schedule import next_run

HELSINKI = ZoneInfo("Europe/Helsinki")
AT_4 = time(4, 0)


@pytest.mark.parametrize(
    ("now_utc", "expected_local"),
    [
        # 23:00 local the day before -> 04:00 tonight
        (datetime(2026, 12, 2, 21, 0, tzinfo=UTC), datetime(2026, 12, 3, 4, 0)),
        # 03:59 local -> in a minute
        (datetime(2026, 12, 3, 1, 59, tzinfo=UTC), datetime(2026, 12, 3, 4, 0)),
        # exactly 04:00 local -> tomorrow (strictly after now)
        (datetime(2026, 12, 3, 2, 0, tzinfo=UTC), datetime(2026, 12, 4, 4, 0)),
        # the night summer time starts (03:00 -> 04:00 on 29 March 2026)
        (datetime(2026, 3, 28, 22, 0, tzinfo=UTC), datetime(2026, 3, 29, 4, 0)),
    ],
)
def test_next_run_is_the_next_4am_in_helsinki(
    now_utc: datetime, expected_local: datetime
) -> None:
    run_at = next_run(now_utc, AT_4, HELSINKI)

    assert run_at == expected_local.replace(tzinfo=HELSINKI)
    assert run_at > now_utc

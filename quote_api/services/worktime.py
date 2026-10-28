"""Working hours between two moments (analyst queue, phase 10).

Counted Monday to Friday between office_start and office_end (config/api.yaml), without
national public holidays, in the API's time zone. Example: created Friday 16:00, now
Monday 10:00 -> 1 h (Friday) + 2 h (Monday) = 3 working hours.
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal
from zoneinfo import ZoneInfo

from common.contracts.validation import is_working_day


def working_hours(
    start: datetime, end: datetime, office_start: time, office_end: time, time_zone: str
) -> Decimal:
    zone = ZoneInfo(time_zone)
    start, end = start.astimezone(zone), end.astimezone(zone)
    if end <= start:
        return Decimal("0.0")
    seconds = 0.0
    day: date = start.date()
    while day <= end.date():
        if is_working_day(day, None):
            open_at = datetime.combine(day, office_start, zone)
            close_at = datetime.combine(day, office_end, zone)
            begin, finish = max(open_at, start), min(close_at, end)
            if finish > begin:
                seconds += (finish - begin).total_seconds()
        day += timedelta(days=1)
    return (Decimal(seconds) / Decimal(3600)).quantize(Decimal("0.1"), ROUND_HALF_UP)

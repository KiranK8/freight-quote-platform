"""Today's date for the API: the date in Europe/Berlin, or a fixed date (tests, demos).

Quotes depend on "today" (earliest pickup, validity, expiry). The clock is a FastAPI
dependency, so tests replace it with a fixed date (decision 99).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from zoneinfo import ZoneInfo


@dataclass(frozen=True)
class Clock:
    time_zone: str = "Europe/Berlin"
    fixed: date | None = None

    def today(self) -> date:
        if self.fixed is not None:
            return self.fixed
        return datetime.now(ZoneInfo(self.time_zone)).date()

"""Period (节次) tables and week arithmetic for timetables.

Design borrowed from how mature schedule apps model this — the idea, not code:

* A course stores **periods**, not clock times. Period 1-2 maps to 08:00-09:40
  through a per-school table, so changing a school's bell schedule does not
  rewrite every course.
* Weeks are a **set**, not a range. "1-8,10-16" and odd-only weeks both fit,
  and a course can meet different rooms in different weeks.

Everything here is plain arithmetic on user data; nothing is inferred.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any, Iterable, Optional

# 常见作息。学校不同，这是默认值，导入时可由用户校正。
DEFAULT_PERIODS: dict[int, tuple[str, str]] = {
    1: ("08:00", "08:45"),
    2: ("08:55", "09:40"),
    3: ("10:00", "10:45"),
    4: ("10:55", "11:40"),
    5: ("14:00", "14:45"),
    6: ("14:55", "15:40"),
    7: ("16:00", "16:45"),
    8: ("16:55", "17:40"),
    9: ("18:30", "19:15"),
    10: ("19:25", "20:10"),
    11: ("20:20", "21:05"),
    12: ("21:15", "22:00"),
}


@dataclass
class PeriodTable:
    """A school's bell schedule: period number → (start, end)."""
    periods: dict[int, tuple[str, str]] = field(default_factory=lambda: dict(DEFAULT_PERIODS))

    def span(self, start_period: int, end_period: int) -> Optional[tuple[str, str]]:
        """Clock span covering periods start..end, or None if unmapped."""
        first = self.periods.get(int(start_period or 0))
        last = self.periods.get(int(end_period or 0))
        if not first or not last:
            return None
        return first[0], last[1]

    def as_json(self) -> list[dict[str, Any]]:
        return [{"period": n, "start": s, "end": e}
                for n, (s, e) in sorted(self.periods.items())]


def parse_week_spec(raw: Any) -> list[int]:
    """Turn "1-8,10-16单" / [1,2,3] / "1,3,5" into an explicit sorted week list.

    Handles the notations Chinese timetables actually use:
    ``1-16``、``1-16周``、``1,3,5``、``1-16单``、``1-16双``、``2-16双周``.
    """
    if raw is None or raw == "":
        return []
    if isinstance(raw, (list, tuple, set)):
        out: set[int] = set()
        for item in raw:
            try:
                out.add(int(item))
            except (TypeError, ValueError):
                continue
        return sorted(out)

    text = str(raw).strip()
    odd_only = bool(re.search(r"单(?:周)?", text))
    even_only = bool(re.search(r"双(?:周)?", text))
    text = re.sub(r"[单双]周?", "", text).replace("周", "")

    weeks: set[int] = set()
    for chunk in re.split(r"[,，;；、\s]+", text):
        if not chunk:
            continue
        match = re.fullmatch(r"(\d+)\s*[-–~]\s*(\d+)", chunk)
        if match:
            a, b = int(match.group(1)), int(match.group(2))
            weeks.update(range(min(a, b), max(a, b) + 1))
        elif chunk.isdigit():
            weeks.add(int(chunk))
    if not weeks:
        return []
    if odd_only:
        weeks = {w for w in weeks if w % 2 == 1}
    elif even_only:
        weeks = {w for w in weeks if w % 2 == 0}
    return sorted(weeks)


def weeks_from_range(start_week: int, end_week: int, week_type: int = 0) -> list[int]:
    """Expand (start, end, type) into a list. type: 0=all 1=odd 2=even."""
    if not start_week or not end_week:
        return []
    lo, hi = min(start_week, end_week), max(start_week, end_week)
    weeks = list(range(lo, hi + 1))
    if week_type == 1:
        weeks = [w for w in weeks if w % 2 == 1]
    elif week_type == 2:
        weeks = [w for w in weeks if w % 2 == 0]
    return weeks


def week_type_of(weeks: Iterable[int]) -> int:
    """0 all, 1 odd-only, 2 even-only — inferred from a concrete week list."""
    items = sorted(set(int(w) for w in weeks))
    if not items:
        return 0
    odd = all(w % 2 == 1 for w in items)
    even = all(w % 2 == 0 for w in items)
    if odd and len(items) > 1:
        # A single week is "all" by convention, not "odd weeks".
        return 1
    if even:
        return 2
    return 0


def week_number_on(day: date, term_start: date) -> int:
    """Teaching week containing ``day``, 1-based. Week 1 is the week of term start."""
    if day < term_start:
        return 0
    delta = (day - term_start).days
    # Align to the week containing term_start (Monday-based).
    return delta // 7 + 1


def date_for_weekday_in_week(term_start: date, weekday: int, week: int) -> date:
    """The actual date of ``weekday`` (1=Mon) in teaching ``week``."""
    first_monday = term_start - timedelta(days=term_start.isoweekday() - 1)
    return first_monday + timedelta(days=(week - 1) * 7 + (weekday - 1))


def total_weeks(term_start: date, term_end: Optional[date]) -> int:
    if not term_end or term_end < term_start:
        return 0
    return (term_end - term_start).days // 7 + 1

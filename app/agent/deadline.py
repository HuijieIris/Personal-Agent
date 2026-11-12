"""Deterministic Chinese time-expression parsing for assignments.

Why this exists: an LLM given "后天下午四点" will usually get it right and
occasionally get it very wrong, and a wrong deadline is worse than asking. So we
parse the common patterns in code and only fall back to the model when the text
matches nothing here.

Scope is deliberately narrow — relative days, partial dates, clock times. It does
not try to understand "下周有空的时候" because that has no single right answer.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from typing import Optional

# Chinese numerals used in clock times ("四点", "十一点半").
_CN_DIGITS = {"零": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5,
              "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}

_RELATIVE_DAYS = {
    "今天": 0, "今日": 0, "今晚": 0, "今早": 0,
    "明天": 1, "明日": 1, "明晚": 1, "明早": 1,
    "后天": 2, "後天": 2, "大后天": 3,
    "昨天": -1, "前天": -2,
}

_WEEKDAY = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "日": 7, "天": 7}


@dataclass(frozen=True)
class ParsedTime:
    value: datetime
    matched: str          # the substring we consumed, for user confirmation
    has_time: bool        # False means we only resolved a date
    confident: bool       # False when we had to assume a default clock time


def _cn_number(text: str) -> Optional[int]:
    """'十' → 10, '十一' → 11, '二十' → 20, '4' → 4."""
    text = text.strip()
    if not text:
        return None
    if text.isdigit():
        return int(text)
    if "十" in text:
        head, _, tail = text.partition("十")
        tens = _CN_DIGITS.get(head, 1) if head else 1
        ones = _CN_DIGITS.get(tail, 0) if tail else 0
        return tens * 10 + ones
    if len(text) == 1 and text in _CN_DIGITS:
        return _CN_DIGITS[text]
    return None


def _strip_non_time(text: str) -> str:
    """Drop the parts that look like times but are not.

    "第78页" must not become 8 点, and "星期五" must not become 五 点.
    """
    cleaned = re.sub(r"第\s*\d+\s*[页章题节条]", "", text)
    cleaned = re.sub(r"\d+\s*[页章题节条]", "", cleaned)
    cleaned = re.sub(r"(?:下下|下|本|这|这个|本个)?\s*(?:周|星期|礼拜)\s*[一二三四五六日天]", "", cleaned)
    return cleaned


def _parse_clock(text: str) -> Optional[tuple[int, int]]:
    """Extract a time-of-day from phrases like 下午四点 / 16:00 / 晚8点 / 中午."""
    if not text:
        return None
    body = text
    period = ""
    for marker in ("凌晨", "早上", "早晨", "上午", "中午", "下午", "傍晚", "晚上", "晚", "早"):
        if marker in body:
            period = marker
            body = body.replace(marker, "", 1)
            break

    # Numeric clock: 16:00 / 16：00 / 16点30 / 16点
    match = re.search(r"(\d{1,2})\s*[:：]\s*(\d{2})", body)
    if match:
        hour, minute = int(match.group(1)), int(match.group(2))
    else:
        match = re.search(r"(\d{1,2})\s*[点時时]\s*(半|(\d{1,2})\s*分?)?", body)
        if match:
            hour = int(match.group(1))
            minute = 30 if match.group(2) == "半" else int(match.group(3) or 0)
        else:
            # Chinese numeral clock: 四点 / 十一点半
            match = re.search(r"([一二两三四五六七八九十]{1,3})\s*[点時时]\s*(半|([一二三四五六七八九十]{1,3})\s*分?)?", body)
            if not match:
                if period in ("中午",):
                    return 12, 0
                return None
            hour = _cn_number(match.group(1))
            if hour is None:
                return None
            if match.group(2) == "半":
                minute = 30
            else:
                minute = _cn_number(match.group(3) or "") or 0

    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        return None
    # 下午四点 → 16:00. 12 点 with 下午 stays 12 (noon-ish convention).
    if period in ("下午", "傍晚", "晚上", "晚") and hour < 12:
        hour += 12
    elif period == "中午" and hour < 11:
        hour += 12
    elif period in ("凌晨", "早上", "早晨", "上午") and hour == 12:
        hour = 0
    return hour, minute


def _weekday_target(base: date, weekday: int, *, next_week: bool = False) -> date:
    """Next occurrence of `weekday` (1=Mon). `next_week` forces the following week."""
    current = base.isoweekday()
    delta = (weekday - current) % 7
    if delta == 0:
        delta = 7 if next_week else 0
    elif next_week and delta < 7:
        delta += 7
    return base + timedelta(days=delta)


def parse(text: str, *, now: Optional[datetime] = None, default_hour: int = 23,
          default_minute: int = 59) -> Optional[ParsedTime]:
    """Resolve a Chinese deadline phrase to a concrete datetime.

    Returns None when nothing recognisable is present — the caller must then ask
    rather than invent a date.
    """
    raw = (text or "").strip()
    if not raw:
        return None
    tz = timezone(timedelta(hours=8))          # student-facing default: Asia/Shanghai
    current = (now or datetime.now(timezone.utc)).astimezone(tz)
    base_date: Optional[date] = None
    consumed = ""

    # 1) Relative days. Longest keyword wins so "大后天" is not read as "后天",
    # and the *last* mention wins: "今天留了作业，截止到后天" means 后天.
    hits = [(raw.rfind(word), len(word), word, offset)
            for word, offset in _RELATIVE_DAYS.items() if word in raw]
    if hits:
        _, _, word, offset = max(hits, key=lambda h: (h[0], h[1]))
        base_date = current.date() + timedelta(days=offset)
        consumed = word

    # 2) 下周X / 本周X / 周X / 星期X
    if base_date is None:
        match = re.search(r"(下下|下|本|这|这个|本个)?\s*(?:周|星期|礼拜)\s*([一二三四五六日天])", raw)
        if match:
            prefix, day_char = match.group(1), match.group(2)
            weekday = _WEEKDAY[day_char]
            next_week = prefix in ("下", "下下")
            base_date = _weekday_target(current.date(), weekday, next_week=next_week)
            if prefix == "下下":
                base_date += timedelta(days=7)
            consumed = match.group(0)

    # 3) Explicit month/day: 11月20日 / 11-20 / 2026年11月20日
    if base_date is None:
        match = re.search(r"(?:(\d{4})\s*年)?\s*(\d{1,2})\s*[月\-/]\s*(\d{1,2})\s*[日号]?", raw)
        if match:
            year = int(match.group(1)) if match.group(1) else current.year
            month, day_no = int(match.group(2)), int(match.group(3))
            try:
                base_date = date(year, month, day_no)
            except ValueError:
                return None
            # A past date with no year given almost certainly means next year.
            if match.group(1) is None and base_date < current.date():
                try:
                    base_date = date(year + 1, month, day_no)
                except ValueError:
                    return None
            consumed = match.group(0)

    # 4) Trailing day-of-month: 20号 / 三号
    if base_date is None:
        match = re.search(r"(\d{1,2})\s*[日号]|([一二三四五六七八九十]{1,3})\s*[日号]", raw)
        if match:
            day_no = int(match.group(1)) if match.group(1) else _cn_number(match.group(2))
            if day_no is None:
                return None
            try:
                base_date = current.date().replace(day=day_no)
            except ValueError:
                return None
            if base_date < current.date():
                month = current.month + 1
                year = current.year + (1 if month > 12 else 0)
                month = 1 if month > 12 else month
                try:
                    base_date = date(year, month, day_no)
                except ValueError:
                    return None
            consumed = match.group(0)

    if base_date is None:
        return None

    clock = _parse_clock(_strip_non_time(raw))
    has_time = clock is not None
    hour, minute = clock if clock else (default_hour, default_minute)
    value = datetime.combine(base_date, time(hour=hour, minute=minute), tzinfo=tz)
    return ParsedTime(value=value, matched=consumed, has_time=has_time,
                      confident=has_time and bool(consumed))


def humanize(moment: datetime, *, now: Optional[datetime] = None) -> str:
    """'后天 16:00' style label for confirmation cards."""
    tz = timezone(timedelta(hours=8))
    local = moment.astimezone(tz)
    current = (now or datetime.now(timezone.utc)).astimezone(tz)
    delta = (local.date() - current.date()).days
    clock = local.strftime("%H:%M")
    if delta == 0:
        return f"今天 {clock}"
    if delta == 1:
        return f"明天 {clock}"
    if delta == 2:
        return f"后天 {clock}"
    if 0 < delta < 7:
        names = ("周一", "周二", "周三", "周四", "周五", "周六", "周日")
        return f"{names[local.weekday()]} {clock}"
    return local.strftime("%m-%d %H:%M")

"""Parse a timetable from an uploaded file into a common row shape.

Supported: xlsx (教务导出的表格), JSON (本应用自己的格式), ICS (日历订阅).

Every parser returns the same normalised rows and, crucially, a list of
*warnings* for anything it could not read. We never fill a missing classroom or
week range with a guess: an incomplete row is reported to the user, who fixes it
in the preview before anything is saved.
"""
from __future__ import annotations

import io
import json
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from typing import Any, Optional

from app.data_access import period_table

WEEKDAY_ALIASES = {
    "一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "日": 7, "天": 7,
    "mon": 1, "tue": 2, "wed": 3, "thu": 4, "fri": 5, "sat": 6, "sun": 7,
    "monday": 1, "tuesday": 2, "wednesday": 3, "thursday": 4,
    "friday": 5, "saturday": 6, "sunday": 7,
}

SECTION_RE = re.compile(r"第?\s*(\d{1,2})\s*[-–~至]\s*(\d{1,2})\s*节|(\d{1,2})\s*[-–~至]\s*(\d{1,2})")
DAY_RE = re.compile(r"(?:周|星期|礼拜)\s*([一二三四五六日天])")


@dataclass
class ParsedCourse:
    """One row of a timetable, as read from a file. All fields optional but name."""
    name: str
    teacher: str = ""
    classroom: str = ""
    weekday: int = 0                       # 1-7, 0 = unknown
    start_section: int = 0                 # 0 = unknown
    end_section: int = 0
    start_time: str = ""                   # "HH:MM" when the file gives clocks
    end_time: str = ""
    weeks: list[int] = field(default_factory=list)   # empty = every week
    week_spec: str = ""                    # original text, for the preview
    note: str = ""
    source_row: int = 0

    def as_dict(self) -> dict[str, Any]:
        return {"name": self.name, "teacher": self.teacher, "classroom": self.classroom,
                "weekday": self.weekday, "start_section": self.start_section,
                "end_section": self.end_section, "start_time": self.start_time,
                "end_time": self.end_time, "weeks": self.weeks,
                "week_spec": self.week_spec, "note": self.note,
                "source_row": self.source_row}


@dataclass
class ParseResult:
    courses: list[ParsedCourse] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    format: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {"courses": [c.as_dict() for c in self.courses],
                "warnings": self.warnings, "format": self.format,
                "count": len(self.courses)}


def _clock(raw: Any) -> str:
    """Accept '08:00', '8:00', '08:00:00', datetime → 'HH:MM'."""
    if raw is None:
        return ""
    if isinstance(raw, datetime):
        return raw.strftime("%H:%M")
    text = str(raw).strip()
    match = re.search(r"(\d{1,2})\s*[:：]\s*(\d{1,2})", text)
    if not match:
        return ""
    h, m = int(match.group(1)), int(match.group(2))
    if not (0 <= h <= 23 and 0 <= m <= 59):
        return ""
    return f"{h:02d}:{m:02d}"


def _weekday(raw: Any) -> int:
    if isinstance(raw, int):
        return raw if 1 <= raw <= 7 else 0
    text = str(raw or "").strip().casefold()
    if text.isdigit():
        n = int(text)
        return n if 1 <= n <= 7 else 0
    match = DAY_RE.search(text)
    if match:
        return WEEKDAY_ALIASES.get(match.group(1), 0)
    for key, value in WEEKDAY_ALIASES.items():
        if len(key) > 1 and key in text:
            return value
    return 0


def _sections(raw: Any) -> tuple[int, int]:
    text = str(raw or "")
    match = SECTION_RE.search(text)
    if not match:
        single = re.fullmatch(r"\s*(\d{1,2})\s*节?\s*", text)
        if single:
            n = int(single.group(1))
            return (n, n) if 1 <= n <= 12 else (0, 0)
        return 0, 0
    a = int(match.group(1) or match.group(3))
    b = int(match.group(2) or match.group(4))
    if not (1 <= a <= 12 and 1 <= b <= 12):
        return 0, 0
    return min(a, b), max(a, b)


# ------------------------------------------------------------------ xlsx


def _parse_xlsx(content: bytes) -> ParseResult:
    """Read a grid-style timetable.

    Two layouts exist in the wild and both are handled:
      * one row per course with columns (名称/教师/教室/星期/节次/周次)
      * a matrix with weekdays across the top and periods down the side
    """
    from openpyxl import load_workbook

    result = ParseResult(format="xlsx")
    try:
        wb = load_workbook(io.BytesIO(content), data_only=True, read_only=True)
    except Exception as exc:
        result.warnings.append(f"无法打开 Excel：{exc}")
        return result

    sheet = wb[wb.sheetnames[0]]
    rows = [list(r) for r in sheet.iter_rows(values_only=True)]
    if not rows:
        result.warnings.append("表格是空的。")
        return result

    header_idx = _find_header(rows)
    if header_idx is not None:
        result.courses = _parse_table_layout(rows, header_idx, result)
        result.format = "xlsx-table"
    else:
        result.courses = _parse_matrix_layout(rows, result)
        result.format = "xlsx-matrix"
    return result


_HEADER_WORDS = {
    "name": ("课程", "课程名称", "名称", "科目", "course"),
    "teacher": ("教师", "老师", "任课", "teacher"),
    "classroom": ("教室", "地点", "上课地点", "room", "classroom"),
    "weekday": ("星期", "周几", "上课日", "day"),
    "section": ("节次", "节", "上课节次", "section"),
    "weeks": ("周次", "教学周", "起止周", "week"),
    "time": ("时间", "上课时间", "time"),
}


def _find_header(rows: list[list[Any]]) -> Optional[int]:
    for idx, row in enumerate(rows[:10]):
        text = " ".join(str(c) for c in row if c is not None).casefold()
        if any(w in text for w in _HEADER_WORDS["name"]) and (
                any(w in text for w in _HEADER_WORDS["weekday"])
                or any(w in text for w in _HEADER_WORDS["section"])):
            return idx
    return None


def _column_map(header: list[Any]) -> dict[str, int]:
    mapping: dict[str, int] = {}
    for idx, cell in enumerate(header):
        text = str(cell or "").strip().casefold()
        if not text:
            continue
        for key, words in _HEADER_WORDS.items():
            if key in mapping:
                continue
            if any(word in text for word in words):
                mapping[key] = idx
                break
    return mapping


def _parse_table_layout(rows: list[list[Any]], header_idx: int,
                        result: ParseResult) -> list[ParsedCourse]:
    cols = _column_map(rows[header_idx])
    if "name" not in cols:
        result.warnings.append("表头里没找到课程名称列。")
        return []
    out: list[ParsedCourse] = []
    for offset, row in enumerate(rows[header_idx + 1:], start=header_idx + 2):
        if not any(c not in (None, "") for c in row):
            continue
        def cell(key: str) -> Any:
            idx = cols.get(key)
            return row[idx] if idx is not None and idx < len(row) else None

        name = str(cell("name") or "").strip()
        if not name:
            continue
        course = ParsedCourse(name=name, teacher=str(cell("teacher") or "").strip(),
                              classroom=str(cell("classroom") or "").strip(),
                              source_row=offset)
        course.weekday = _weekday(cell("weekday"))
        course.start_section, course.end_section = _sections(cell("section"))
        course.week_spec = str(cell("weeks") or "").strip()
        course.weeks = period_table.parse_week_spec(course.week_spec)
        time_cell = cell("time")
        if time_cell:
            if isinstance(time_cell, str) and "-" in time_cell:
                left, _, right = time_cell.partition("-")
                course.start_time, course.end_time = _clock(left), _clock(right)
            else:
                course.start_time = _clock(time_cell)
        if not course.weekday:
            result.warnings.append(f"第 {offset} 行「{name}」没读到星期，需要在预览里补上。")
        if not course.start_section and not course.start_time:
            result.warnings.append(f"第 {offset} 行「{name}」没读到节次或时间。")
        if not course.weeks:
            course.weeks = []
        out.append(course)
    return out


def _parse_matrix_layout(rows: list[list[Any]], result: ParseResult) -> list[ParsedCourse]:
    """Weekdays across the top, periods down the left column."""
    day_row = None
    day_cols: dict[int, int] = {}
    for idx, row in enumerate(rows[:8]):
        found = {}
        for col, cell in enumerate(row):
            day = _weekday(cell)
            if day:
                found[col] = day
        if len(found) >= 3:
            day_row, day_cols = idx, found
            break
    if day_row is None:
        result.warnings.append("没识别出表头。请确认表格第一行有「周一/周二…」或「课程名称」等列名。")
        return []

    out: list[ParsedCourse] = []
    for r_idx, row in enumerate(rows[day_row + 1:], start=day_row + 2):
        section_cell = row[0] if row else None
        start_s, end_s = _sections(section_cell)
        for col, day in day_cols.items():
            if col >= len(row):
                continue
            text = str(row[col] or "").strip()
            if not text:
                continue
            # 单元格里常见 "高等数学\n王老师\nA301\n1-16周"
            parts = [p.strip() for p in re.split(r"[\n/|]+", text) if p.strip()]
            name = parts[0] if parts else text
            rest = " ".join(parts[1:])
            course = ParsedCourse(name=name, weekday=day, start_section=start_s,
                                  end_section=end_s, source_row=r_idx)
            course.week_spec = " ".join(period_table.parse_week_spec(rest) and [rest] or [])
            course.weeks = period_table.parse_week_spec(rest)
            room = re.search(r"([A-Za-z]?\d{2,4}|\S*楼\S*|\S*室)", rest)
            if room:
                course.classroom = room.group(1)
            teacher = re.search(r"([\u4e00-\u9fa5]{2,4})(?:老师|教师)", rest)
            if teacher:
                course.teacher = teacher.group(1)
            if not start_s:
                result.warnings.append(f"第 {r_idx} 行「{name}」没读到节次。")
            out.append(course)
    return out


# ------------------------------------------------------------------ json


def _parse_json(content: bytes) -> ParseResult:
    result = ParseResult(format="json")
    try:
        data = json.loads(content.decode("utf-8-sig"))
    except Exception as exc:
        result.warnings.append(f"JSON 解析失败：{exc}")
        return result

    items = data.get("courses") if isinstance(data, dict) else data
    if not isinstance(items, list):
        result.warnings.append("JSON 结构不对，需要是一个数组或 {courses: [...]}。")
        return result

    for idx, item in enumerate(items, start=1):
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or item.get("course") or "").strip()
        if not name:
            continue
        course = ParsedCourse(
            name=name,
            teacher=str(item.get("teacher") or "").strip(),
            classroom=str(item.get("classroom") or item.get("location") or "").strip(),
            weekday=_weekday(item.get("weekday") or item.get("day")),
            source_row=idx)
        course.start_section, course.end_section = _sections(
            item.get("section") or item.get("period") or
            f"{item.get('start_section', '')}-{item.get('end_section', '')}")
        course.start_time = _clock(item.get("start_time") or item.get("start"))
        course.end_time = _clock(item.get("end_time") or item.get("end"))
        spec = item.get("weeks")
        if isinstance(spec, str):
            course.week_spec = spec
        course.weeks = period_table.parse_week_spec(spec)
        if not course.weeks and item.get("start_week") and item.get("end_week"):
            course.weeks = period_table.weeks_from_range(
                int(item["start_week"]), int(item["end_week"]),
                int(item.get("week_type") or 0))
        if not course.weekday:
            result.warnings.append(f"第 {idx} 条「{name}」缺星期。")
        result.courses.append(course)
    return result


# ------------------------------------------------------------------- ics


def _parse_ics(content: bytes) -> ParseResult:
    """Minimal RFC5545 reader: enough for a timetable subscription export."""
    result = ParseResult(format="ics")
    try:
        text = content.decode("utf-8", errors="ignore")
    except Exception as exc:
        result.warnings.append(f"无法读取 ICS：{exc}")
        return result

    if "BEGIN:VCALENDAR" not in text.upper():
        result.warnings.append("这不是一个 ICS 日历文件。")
        return result

    events: list[list[str]] = []
    current: Optional[list[str]] = None
    for raw in text.splitlines():
        line = raw.rstrip("\r")
        # 折行续接：以空格或制表符开头的行属于上一行
        if line.startswith((" ", "\t")) and current:
            current[-1] += line[1:]
            continue
        if line.upper() == "BEGIN:VEVENT":
            current = []
        elif line.upper() == "END:VEVENT":
            if current is not None:
                events.append(current)
            current = None
        elif current is not None:
            current.append(line)

    for idx, lines in enumerate(events, start=1):
        props: dict[str, str] = {}
        for line in lines:
            key, _, value = line.partition(":")
            if not _:
                continue
            props[key.split(";")[0].upper()] = value
        summary = props.get("SUMMARY", "").strip()
        if not summary:
            continue
        course = ParsedCourse(name=summary, source_row=idx)
        course.classroom = props.get("LOCATION", "").strip()
        description = props.get("DESCRIPTION", "")
        if description:
            teacher = re.search(r"(?:教师|老师)[:：]\s*([^\s;；,，]+)", description)
            if teacher:
                course.teacher = teacher.group(1)
            spec = re.search(r"([\d,\-–\s]+(?:周|单|双)[\d\s单双周,\-–]*)", description)
            if spec:
                course.week_spec = spec.group(1)
                course.weeks = period_table.parse_week_spec(course.week_spec)
        start = props.get("DTSTART", "")
        if start:
            try:
                stamp = start[:15].replace("Z", "")
                moment = datetime.strptime(stamp, "%Y%m%dT%H%M%S")
            except ValueError:
                moment = None
            if moment:
                course.weekday = moment.isoweekday()
                course.start_time = moment.strftime("%H:%M")
        end = props.get("DTEND", "")
        if end:
            try:
                stamp = end[:15].replace("Z", "")
                course.end_time = datetime.strptime(stamp, "%Y%m%dT%H%M%S").strftime("%H:%M")
            except ValueError:
                pass
        if not course.weekday:
            result.warnings.append(f"第 {idx} 个日程「{summary}」缺开始时间。")
        result.courses.append(course)
    if not events:
        result.warnings.append("ICS 里没有找到任何日程。")
    return result


# ---------------------------------------------------------------- dispatch


def parse(filename: str, content: bytes) -> ParseResult:
    """Pick a parser by extension, falling back on content sniffing."""
    name = (filename or "").lower()
    if name.endswith((".xlsx", ".xlsm")):
        return _parse_xlsx(content)
    if name.endswith((".json",)):
        return _parse_json(content)
    if name.endswith(".ics"):
        return _parse_ics(content)
    if content[:2] == b"PK":
        return _parse_xlsx(content)
    head = content[:200].lstrip()
    if head.startswith(b"{") or head.startswith(b"["):
        return _parse_json(content)
    if b"BEGIN:VCALENDAR" in content[:2000].upper():
        return _parse_ics(content)
    result = ParseResult(format="unknown")
    result.warnings.append("认不出文件格式，支持 xlsx / json / ics。")
    return result


# ------------------------------------------------- 预览：查重、冲突、补全


def _minutes(hhmm: str) -> int:
    try:
        h, m = hhmm.split(":")
        return int(h) * 60 + int(m)
    except (ValueError, AttributeError):
        return -1


def preview(parsed: ParseResult, *, existing: Optional[list[dict[str, Any]]] = None,
            table: Optional[period_table.PeriodTable] = None) -> dict[str, Any]:
    """Compare parsed rows against the current timetable.

    Returns per-row status so the UI can show "重复 / 冲突 / 缺信息" inline, plus
    aggregate counts. Nothing is written here.
    """
    table = table or period_table.PeriodTable()
    existing = existing or []
    rows: list[dict[str, Any]] = []
    duplicates = conflicts = incomplete = 0

    for course in parsed.courses:
        item = course.as_dict()
        issues: list[str] = []

        # 缺信息
        if not course.weekday:
            issues.append("缺星期")
        if not course.start_section and not course.start_time:
            issues.append("缺节次或时间")
        if not course.weeks:
            issues.append("缺教学周（将按每周处理）")

        # 换算成可比较的时间段
        start_clock, end_clock = course.start_time, course.end_time
        if not start_clock and course.start_section:
            span = table.span(course.start_section, course.end_section or course.start_section)
            if span:
                start_clock, end_clock = span
            else:
                issues.append("节次无法换算成时间")

        status = "ok"
        matched: list[int] = []
        for old in existing:
            same_day = old.get("weekday") == course.weekday
            if not same_day:
                continue
            same_name = " ".join(str(old.get("course_name", "")).split()) == " ".join(course.name.split())
            old_start, old_end = old.get("start_time", ""), old.get("end_time", "")
            overlap = (start_clock and old_start and
                       _minutes(start_clock) < _minutes(old_end) and
                       _minutes(old_start) < _minutes(end_clock or start_clock))
            old_weeks = period_table.parse_week_spec(old.get("weeks_mask", ""))
            weeks_overlap = (not old_weeks or not course.weeks or bool(set(old_weeks) & set(course.weeks)))
            if same_name and overlap and weeks_overlap:
                issues.append(f"与已有课程「{old.get('course_name')}」重复")
                status = "duplicate"
                matched.append(old.get("id", 0))
                duplicates += 1
                break
            if overlap and weeks_overlap:
                issues.append(f"与「{old.get('course_name')}」时间冲突")
                if status != "duplicate":
                    status = "conflict"
                matched.append(old.get("id", 0))
        if status == "conflict":
            conflicts += 1
        if any(i.startswith("缺") or "无法换算" in i for i in issues):
            incomplete += 1
            if status == "ok":
                status = "incomplete"

        item.update({
            "start_time": start_clock or "",
            "end_time": end_clock or "",
            "status": status,
            "issues": issues,
            "matched_session_ids": matched,
        })
        rows.append(item)

    return {
        "rows": rows,
        "warnings": parsed.warnings,
        "format": parsed.format,
        "summary": {"total": len(rows), "duplicate": duplicates,
                    "conflict": conflicts, "incomplete": incomplete},
    }

"""Timetable import: week parsing, file formats, preview and apply."""
import io
import json
from datetime import date

import pytest
from sqlalchemy import delete

from app.data_access import academic, period_table, timetable_import, user_scope


@pytest.fixture(autouse=True)
def _ready(uid):
    yield
    from app.db import SessionLocal
    with SessionLocal() as session, session.begin():
        for model in (academic.Assignment, academic.ClassSession, academic.Goal, academic.Course):
            session.execute(delete(model).where(model.user_id == uid))


# --------------------------------------------------------------- weeks


@pytest.mark.parametrize("spec,expected", [
    ("1-4", [1, 2, 3, 4]),
    ("1-8单", [1, 3, 5, 7]),
    ("2-8双", [2, 4, 6, 8]),
    ("1,3,5", [1, 3, 5]),
    ("1-4,6-8", [1, 2, 3, 4, 6, 7, 8]),
    ("3-5周", [3, 4, 5]),
    ("", []),
])
def test_week_spec_parsing(spec, expected):
    assert period_table.parse_week_spec(spec) == expected


def test_week_type_inference():
    assert period_table.week_type_of([1, 3, 5]) == 1
    assert period_table.week_type_of([2, 4, 6]) == 2
    assert period_table.week_type_of([1, 2, 3]) == 0


def test_period_table_span():
    table = period_table.PeriodTable()
    assert table.span(1, 2) == ("08:00", "09:40")
    assert table.span(99, 100) is None


def test_teaching_week_arithmetic():
    term = date(2026, 9, 7)          # Monday
    assert period_table.week_number_on(date(2026, 9, 7), term) == 1
    assert period_table.week_number_on(date(2026, 9, 14), term) == 2
    assert period_table.week_number_on(date(2026, 9, 1), term) == 0


# --------------------------------------------------------------- parsers


def test_json_roundtrip():
    payload = json.dumps({"courses": [
        {"name": "高等数学", "weekday": 1, "start_section": 1, "end_section": 2,
         "weeks": "1-4", "classroom": "A301"},
    ]}, ensure_ascii=False).encode()
    result = timetable_import.parse("t.json", payload)
    assert result.format == "json"
    assert len(result.courses) == 1
    course = result.courses[0]
    assert course.name == "高等数学"
    assert course.weeks == [1, 2, 3, 4]


def test_xlsx_table_layout():
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    ws.append(["课程名称", "教师", "教室", "星期", "节次", "周次"])
    ws.append(["数据结构", "李老师", "B203", "周三", "3-4节", "1-8单"])
    buf = io.BytesIO()
    wb.save(buf)

    result = timetable_import.parse("t.xlsx", buf.getvalue())
    assert result.format == "xlsx-table"
    course = result.courses[0]
    assert course.weekday == 3
    assert (course.start_section, course.end_section) == (3, 4)
    assert course.weeks == [1, 3, 5, 7]


def test_xlsx_matrix_layout():
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    ws.append(["节次", "周一", "周二", "周三"])
    ws.append(["1-2节", "高等数学\n王老师\nA301\n1-16", "", ""])
    buf = io.BytesIO()
    wb.save(buf)

    result = timetable_import.parse("t.xlsx", buf.getvalue())
    assert result.format == "xlsx-matrix"
    assert result.courses[0].name == "高等数学"
    assert result.courses[0].weekday == 1


def test_ics_parsing():
    ics = """BEGIN:VCALENDAR
VERSION:2.0
BEGIN:VEVENT
SUMMARY:大学英语
DTSTART:20260907T140000
DTEND:20260907T154000
LOCATION:C101
END:VEVENT
END:VCALENDAR""".encode("utf-8")
    result = timetable_import.parse("t.ics", ics)
    assert result.format == "ics"
    course = result.courses[0]
    assert course.weekday == 1
    assert course.start_time == "14:00"


def test_unknown_format_warns_rather_than_guesses():
    result = timetable_import.parse("t.txt", b"hello world")
    assert result.courses == []
    assert result.warnings


# --------------------------------------------------------------- preview


def test_preview_marks_duplicates():
    parsed = timetable_import.ParseResult(courses=[
        timetable_import.ParsedCourse(name="高等数学", weekday=1, start_section=1,
                                      end_section=2, weeks=[1, 2])])
    existing = [{"id": 5, "weekday": 1, "start_time": "08:00", "end_time": "09:40",
                 "course_name": "高等数学", "weeks_mask": "1,2"}]
    out = timetable_import.preview(parsed, existing=existing)
    assert out["rows"][0]["status"] == "duplicate"
    assert out["summary"]["duplicate"] == 1


def test_preview_marks_conflicts():
    parsed = timetable_import.ParseResult(courses=[
        timetable_import.ParsedCourse(name="线性代数", weekday=1, start_section=1,
                                      end_section=2, weeks=[1])])
    existing = [{"id": 6, "weekday": 1, "start_time": "08:30", "end_time": "10:00",
                 "course_name": "高等数学", "weeks_mask": ""}]
    out = timetable_import.preview(parsed, existing=existing)
    assert out["rows"][0]["status"] == "conflict"


def test_preview_marks_incomplete():
    parsed = timetable_import.ParseResult(courses=[
        timetable_import.ParsedCourse(name="体育", weekday=2, start_section=5, end_section=6,
                                      weeks=[])])
    out = timetable_import.preview(parsed)
    assert out["rows"][0]["status"] == "incomplete"
    assert any("缺教学周" in i for i in out["rows"][0]["issues"])


def test_disjoint_weeks_are_not_a_conflict():
    parsed = timetable_import.ParseResult(courses=[
        timetable_import.ParsedCourse(name="A课", weekday=1, start_section=1,
                                      end_section=2, weeks=[1])])
    existing = [{"id": 7, "weekday": 1, "start_time": "08:00", "end_time": "09:40",
                 "course_name": "B课", "weeks_mask": "2"}]
    out = timetable_import.preview(parsed, existing=existing)
    assert out["rows"][0]["status"] == "ok"


# ----------------------------------------------------------------- empty


def test_empty_file_is_reported():
    from openpyxl import Workbook

    wb = Workbook()
    buf = io.BytesIO()
    wb.save(buf)
    result = timetable_import.parse("empty.xlsx", buf.getvalue())
    assert result.courses == []
    assert result.warnings

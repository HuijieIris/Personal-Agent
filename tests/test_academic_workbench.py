"""Phase-1 academic workbench: course/timetable/assignment/goal contracts.

Synthetic users only, and every row is cleaned up so the shared test DB never
leaks state between runs.
"""
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import delete

from app.agent.tool_registry import ensure_defaults, invoke_tool
from app.data_access import NotFound, IdentityRequired, academic, user_scope
from app.data_access import current_user

UTC = timezone.utc


@pytest.fixture(autouse=True)
def academic_ready(uid):
    ensure_defaults()
    yield


@pytest.fixture
def other_uid():
    """A second synthetic identity, distinct from the harness `uid`."""
    return "u_academic_other"


@pytest.fixture(autouse=True)
def isolated_academic_rows(uid):
    academic_rows = [academic.Assignment, academic.ClassSession, academic.Goal, academic.Course]
    with user_scope(uid):
        academic.refresh_missed()
    yield
    from app.db import SessionLocal
    with SessionLocal() as session, session.begin():
        for model in academic_rows:
            session.execute(delete(model).where(model.user_id == uid))


def _course(name="高等数学"):
    return invoke_tool("course.add", {"name": name, "credits": 4, "classroom": "A301"})["course"]


# ------------------------------------------------------------------ courses


def test_course_create_list_and_archive(uid):
    with user_scope(uid):
        course = _course()
        assert course["name"] == "高等数学"
        assert course["user_id"] == uid
        assert [c["id"] for c in invoke_tool("course.list", {})["courses"]] == [course["id"]]

        academic.archive_course(course["id"])
        assert invoke_tool("course.list", {})["courses"] == []
        archived = invoke_tool("course.list", {"include_archived": True})["courses"]
        assert [c["id"] for c in archived] == [course["id"]]


def test_course_rejects_blank_name(uid):
    with user_scope(uid):
        result = invoke_tool("course.add", {"name": "   "})
    assert result["ok"] is False
    assert result["error"]["code"] == "academic_validation"


def test_timetable_slots_validate_and_scope(uid, other_uid):
    with user_scope(uid):
        course = _course()
        slot = invoke_tool("course.add_session", {
            "course_id": course["id"], "weekday": 3,
            "start_time": "14:00", "end_time": "15:40", "location": "B102",
        })["session"]
        assert slot["start_time"] == "14:00" and slot["weekday"] == 3

        backwards = invoke_tool("course.add_session", {
            "course_id": course["id"], "weekday": 3,
            "start_time": "15:40", "end_time": "14:00",
        })
        assert backwards["ok"] is False and backwards["error"]["code"] == "academic_validation"

        bad_day = invoke_tool("course.add_session", {
            "course_id": course["id"], "weekday": 9,
            "start_time": "08:00", "end_time": "09:00",
        })
        assert bad_day["ok"] is False

    # Another user cannot attach a slot to someone else's course.
    with user_scope(other_uid):
        foreign = invoke_tool("course.add_session", {
            "course_id": course["id"], "weekday": 1,
            "start_time": "08:00", "end_time": "09:00",
        })
    assert foreign["ok"] is False and foreign["error"]["code"] == "academic_not_found"


def test_today_sessions_respect_week_mask(uid):
    with user_scope(uid):
        course = _course()
        academic.add_class_session(course["id"], weekday=1, start_time="08:00",
                                   end_time="09:40", weeks_mask="")
        academic.add_class_session(course["id"], weekday=1, start_time="10:00",
                                   end_time="11:40", weeks_mask="2,4")
        every = academic.sessions_for_weekday(1)
        assert [s["start_time"] for s in every] == ["08:00", "10:00"]
        assert [s["start_time"] for s in academic.sessions_for_weekday(1, week_no=3)] == ["08:00"]
        assert [s["start_time"] for s in academic.sessions_for_weekday(1, week_no=4)] == ["08:00", "10:00"]


def test_today_board_uses_caller_offset(uid):
    with user_scope(uid):
        course = _course()
        # 2026-11-09 04:00 UTC is Sunday 2026-11-08 22:00 in UTC-6 and Monday noon in UTC+8.
        academic.add_class_session(course["id"], weekday=7, start_time="09:00", end_time="10:00")
        academic.add_class_session(course["id"], weekday=1, start_time="09:00", end_time="10:00")
        morning_utc = datetime(2026, 11, 9, 4, 0, tzinfo=UTC)
        west = academic.today_board(now=morning_utc, tz_offset_minutes=-360)
        east = academic.today_board(now=morning_utc, tz_offset_minutes=480)
        assert west["classes"]["weekday"] == 7
        assert east["classes"]["weekday"] == 1


# -------------------------------------------------------------- assignments


def test_assignment_lifecycle_and_due_soon(uid):
    now = datetime(2026, 11, 8, 9, 0, tzinfo=UTC)
    with user_scope(uid):
        near = academic.add_assignment(title="线代作业", due_at=now + timedelta(hours=5))
        far = academic.add_assignment(title="学期论文", due_at=now + timedelta(days=10))
        assert near["remind_offsets"] == [1440, 120]
        assert near["status"] == "todo"

        due = academic.due_soon(within_hours=24, now=now)
        assert [a["title"] for a in due] == ["线代作业"]

        done = academic.set_assignment_status(near["id"], "done")
        assert done["status"] == "done" and done["submitted_at"]
        assert academic.due_soon(within_hours=24, now=now) == []

        assert academic.set_assignment_status(far["id"], "doing")["status"] == "doing"


def test_assignment_rejects_bad_input(uid):
    with user_scope(uid):
        bad_date = invoke_tool("assignment.add", {"title": "x", "due_at": "下周三"})
        assert bad_date["ok"] is False
        orphan = invoke_tool("assignment.add", {"title": "x", "due_at": "2026-11-09T00:00:00+08:00",
                                                "course_id": 999999})
        assert orphan["ok"] is False
        created = academic.add_assignment(title="合法作业")
        with pytest.raises(ValueError):
            academic.set_assignment_status(created["id"], "submitted")


def test_refresh_missed_is_idempotent(uid):
    now = datetime(2026, 11, 8, 9, 0, tzinfo=UTC)
    with user_scope(uid):
        overdue = academic.add_assignment(title="迟交作业", due_at=now - timedelta(hours=2))
        assert academic.refresh_missed(now=now) == 1
        assert academic.refresh_missed(now=now) == 0
        assert academic.list_assignments(status="missed")[0]["id"] == overdue["id"]


def test_assignment_isolation(uid, other_uid):
    with user_scope(uid):
        mine = academic.add_assignment(title="我的作业")
    with user_scope(other_uid):
        assert academic.list_assignments() == []
        with pytest.raises(NotFound):
            academic.set_assignment_status(mine["id"], "done")
        assert academic.delete_assignment(mine["id"]) is False
    with user_scope(uid):
        assert [a["id"] for a in academic.list_assignments()] == [mine["id"]]


# -------------------------------------------------------------------- goals


def test_goal_progress_ratio_and_completion(uid):
    with user_scope(uid):
        goal = academic.create_goal(title="六级 550", target_value=550, current_value=0, unit="分")
        assert academic.goal_progress()[0]["ratio"] == 0.0
        academic.update_goal_progress(goal["id"], 275)
        assert academic.goal_progress()[0]["ratio"] == 0.5
        finished = academic.update_goal_progress(goal["id"], 560)
        assert finished["status"] == "done"
        assert academic.goal_progress() == []


def test_goal_rejects_unknown_scope(uid):
    with user_scope(uid), pytest.raises(ValueError):
        academic.create_goal(title="x", scope="random")


def test_goal_progress_clamps_overshoot(uid):
    with user_scope(uid):
        goal = academic.create_goal(title="读书 10 本", target_value=10, current_value=3)
        academic.update_goal_progress(goal["id"], 20)
        # Done goals drop out of the active board rather than showing ratio > 1.
        assert academic.goal_progress() == []


# ------------------------------------------------------------------- scoping


def test_reads_require_identity():
    """Outside any scope every read refuses instead of returning rows.

    Runs in a child process so the autouse `uid` fixture scope cannot leak in.
    """
    import subprocess
    import sys

    code = (
        "from app import db; db.init_db(); db.Base.metadata.create_all(db.ENGINE)\n"
        "from app.data_access import academic, IdentityRequired, current_user\n"
        "for call in (academic.list_courses, academic.due_soon, academic.goal_progress):\n"
        "    try:\n"
        "        call()\n"
        "    except IdentityRequired:\n"
        "        continue\n"
        "    raise SystemExit(f'{call.__name__} should have refused')\n"
        "try:\n"
        "    current_user()\n"
        "except IdentityRequired:\n"
        "    print('ok')\n"
        "else:\n"
        "    raise SystemExit('current_user should have refused')\n"
    )
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                         cwd=str(__import__("pathlib").Path(__file__).resolve().parents[1]))
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == "ok"


def test_workbench_board_shape(uid):
    with user_scope(uid):
        course = _course()
        academic.add_class_session(course["id"], weekday=1, start_time="08:00", end_time="09:40")
        academic.add_assignment(title="作业 A",
                                due_at=datetime.now(UTC) + timedelta(hours=2))
        academic.create_goal(title="目标 B", target_value=10, current_value=5)
        board = invoke_tool("workbench.today", {})
        assert set(board) == {"generated_at", "classes", "due_soon", "goals"}
        assert [a["title"] for a in board["due_soon"]] == ["作业 A"]
        assert board["goals"][0]["ratio"] == 0.5

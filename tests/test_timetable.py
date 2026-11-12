"""Timetable CRUD, conflict detection and the week view.

Pure data-layer assertions; the HTTP surface is covered in test_workbench_api.
"""
import pytest
from sqlalchemy import delete

from app.data_access import NotFound, academic, user_scope


@pytest.fixture(autouse=True)
def _clean(uid):
    yield
    from app.db import SessionLocal
    with SessionLocal() as session, session.begin():
        for model in (academic.Assignment, academic.ClassSession, academic.Goal, academic.Course):
            session.execute(delete(model).where(model.user_id == uid))


def _course(name="高等数学"):
    return academic.create_course(name=name)


# ------------------------------------------------------------------ CRUD


def test_update_course_fields(uid):
    with user_scope(uid):
        course = _course()
        updated = academic.update_course(course["id"], {"name": "高等数学 A", "teacher": "王老师",
                                                        "classroom": "A301"})
        assert updated["name"] == "高等数学 A"
        assert updated["teacher"] == "王老师"


def test_update_course_rejects_blank_name(uid):
    with user_scope(uid):
        course = _course()
        with pytest.raises(ValueError):
            academic.update_course(course["id"], {"name": "   "})


def test_update_course_ignores_unknown_fields(uid):
    with user_scope(uid):
        course = _course()
        updated = academic.update_course(course["id"], {"archived": 1, "user_id": "hacker"})
        assert updated["archived"] == 0
        assert updated["user_id"] == uid


def test_delete_course_cascades_sessions_but_keeps_assignments(uid):
    with user_scope(uid):
        course = _course()
        academic.add_class_session(course["id"], weekday=1, start_time="08:00", end_time="09:40")
        task = academic.add_assignment(title="第一次作业", course_id=course["id"])
        assert academic.delete_course(course["id"]) is True

        assert academic.list_sessions() == []
        # The assignment survives, unlinked: no silent data loss.
        survived = academic.list_assignments()
        assert [a["id"] for a in survived] == [task["id"]]
        assert survived[0]["course_id"] is None


def test_delete_course_is_scoped(uid):
    other = "u-other-timetable"
    with user_scope(uid):
        course = _course()
    with user_scope(other):
        assert academic.delete_course(course["id"]) is False
    with user_scope(uid):
        assert academic.get_course(course["id"]) is not None


def test_session_update_and_delete(uid):
    with user_scope(uid):
        course = _course()
        slot = academic.add_class_session(course["id"], weekday=2, start_time="10:00",
                                          end_time="11:40", location="B203")
        moved = academic.update_class_session(slot["id"], {"weekday": 4, "start_time": "14:00",
                                                           "end_time": "15:40"})
        assert moved["weekday"] == 4 and moved["start_time"] == "14:00"
        assert academic.delete_class_session(slot["id"]) is True
        assert academic.list_sessions() == []


def test_session_update_rejects_backwards_time(uid):
    with user_scope(uid):
        course = _course()
        slot = academic.add_class_session(course["id"], weekday=2, start_time="10:00",
                                          end_time="11:40")
        with pytest.raises(ValueError):
            academic.update_class_session(slot["id"], {"start_time": "15:00"})


# ------------------------------------------------------------ conflicts


def test_overlapping_slots_on_same_day_conflict(uid):
    with user_scope(uid):
        course = _course()
        academic.add_class_session(course["id"], weekday=1, start_time="08:00", end_time="09:40")
        found = academic.find_conflicts(weekday=1, start_time="09:00", end_time="10:40")
        assert len(found) == 1 and found[0]["course_name"] == "高等数学"


def test_touching_slots_do_not_conflict(uid):
    with user_scope(uid):
        course = _course()
        academic.add_class_session(course["id"], weekday=1, start_time="08:00", end_time="09:40")
        # 09:40 start is exactly when the previous ends.
        assert academic.find_conflicts(weekday=1, start_time="09:40", end_time="11:20") == []


def test_different_day_does_not_conflict(uid):
    with user_scope(uid):
        course = _course()
        academic.add_class_session(course["id"], weekday=1, start_time="08:00", end_time="09:40")
        assert academic.find_conflicts(weekday=2, start_time="08:00", end_time="09:40") == []


def test_disjoint_weeks_do_not_conflict(uid):
    with user_scope(uid):
        course = _course()
        academic.add_class_session(course["id"], weekday=1, start_time="08:00",
                                   end_time="09:40", weeks_mask="1,3,5")
        # Only even weeks requested: no shared week, so no clash.
        assert academic.find_conflicts(weekday=1, start_time="08:00", end_time="09:40",
                                       weeks_mask="2,4") == []
        # Odd weeks do clash.
        assert len(academic.find_conflicts(weekday=1, start_time="08:00", end_time="09:40",
                                           weeks_mask="1,2")) == 1


def test_conflict_excludes_self_when_editing(uid):
    with user_scope(uid):
        course = _course()
        slot = academic.add_class_session(course["id"], weekday=1, start_time="08:00",
                                          end_time="09:40")
        assert academic.find_conflicts(weekday=1, start_time="08:00", end_time="09:40",
                                       exclude_session_id=slot["id"]) == []


def test_conflicts_are_scoped_to_owner(uid):
    other = "u-other-conflict"
    with user_scope(other):
        course = academic.create_course(name="别人的课")
        academic.add_class_session(course["id"], weekday=1, start_time="08:00", end_time="09:40")
    with user_scope(uid):
        assert academic.find_conflicts(weekday=1, start_time="08:00", end_time="09:40") == []


# --------------------------------------------------------------- week view


def test_week_view_buckets_and_conflict_pairs(uid):
    with user_scope(uid):
        a = _course("高数")
        b = _course("英语")
        academic.add_class_session(a["id"], weekday=1, start_time="08:00", end_time="09:40")
        academic.add_class_session(b["id"], weekday=1, start_time="09:00", end_time="10:40")
        academic.add_class_session(b["id"], weekday=3, start_time="14:00", end_time="15:40")
        view = academic.week_view()
        assert view["total_sessions"] == 3
        assert len(view["days"]) == 7
        assert view["days"][0]["label"] == "周一"
        assert len(view["days"][0]["sessions"]) == 2
        assert len(view["conflicts"]) == 1


def test_week_view_filters_by_week_number(uid):
    with user_scope(uid):
        course = _course()
        academic.add_class_session(course["id"], weekday=1, start_time="08:00",
                                   end_time="09:40", weeks_mask="2")
        assert academic.week_view(week_no=1)["total_sessions"] == 0
        assert academic.week_view(week_no=2)["total_sessions"] == 1


def test_next_class_skips_past_slots(uid):
    from datetime import datetime, timedelta, timezone

    with user_scope(uid):
        course = _course()
        weekday = datetime.now(timezone.utc).isoweekday()
        academic.add_class_session(course["id"], weekday=weekday, start_time="00:01",
                                   end_time="00:02")
        # Asking late in the day: today's slot already started, so the lookup
        # rolls forward rather than returning a past class.
        late = datetime.now(timezone.utc).replace(hour=23, minute=0, second=0, microsecond=0)
        result = academic.next_class(now=late, tz_offset_minutes=0)
        assert result is None or result["days_ahead"] > 0

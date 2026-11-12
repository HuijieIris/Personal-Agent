"""Certification goals: plan generation bounds, CRUD, and the no-fake-date rule."""
from datetime import date, timedelta

import pytest
from sqlalchemy import delete

from app.agent import cert_planner
from app.agent.tool_registry import ensure_defaults, invoke_tool
from app.data_access import NotFound, catalog, cert_plan, user_scope


@pytest.fixture(autouse=True)
def _ready(uid):
    ensure_defaults()
    yield
    from app.db import SessionLocal
    with SessionLocal() as session, session.begin():
        for model in (cert_plan.StudyTask, cert_plan.CertResult, cert_plan.CertPlan):
            session.execute(delete(model).where(model.user_id == uid))


# ---------------------------------------------------------- plan generation


def test_plan_covers_exactly_the_days_until_exam():
    start, exam = date(2026, 11, 9), date(2026, 12, 19)
    plan = cert_planner.build_plan(cert_name="六级", level=2, daily_minutes=60,
                                   exam_date=exam, start=start)
    days = (exam - start).days + 1
    assert plan["total_days"] == days
    assert len(plan["tasks"]) == days
    assert plan["tasks"][0]["date"] == start.isoformat()
    assert plan["tasks"][-1]["date"] == exam.isoformat()


def test_stage_windows_are_contiguous_and_inside_range():
    start, exam = date(2026, 11, 9), date(2026, 12, 19)
    plan = cert_planner.build_plan(cert_name="六级", level=1, daily_minutes=60,
                                   exam_date=exam, start=start)
    stages = plan["stages"]
    assert stages
    assert stages[0]["start"] == start.isoformat()
    assert stages[-1]["end"] == exam.isoformat()
    for left, right in zip(stages, stages[1:]):
        gap = date.fromisoformat(right["start"]) - date.fromisoformat(left["end"])
        assert gap == timedelta(days=1)


def test_short_runway_collapses_to_one_stage():
    start = date(2026, 11, 9)
    plan = cert_planner.build_plan(cert_name="六级", level=1, daily_minutes=60,
                                   exam_date=start + timedelta(days=5), start=start)
    assert len(plan["stages"]) == 1
    assert plan["stages"][0]["name"] == "冲刺"


def test_missing_exam_date_uses_rolling_window_not_a_guess():
    start = date(2026, 11, 9)
    plan = cert_planner.build_plan(cert_name="软考", level=1, daily_minutes=60,
                                   exam_date=None, start=start)
    # 4 weeks, and it says the date is unknown rather than inventing one.
    assert plan["total_days"] == 28
    assert plan["date_precision"] == "unknown"
    assert plan["exam_date"] is None


def test_daily_minutes_are_clamped():
    start = date(2026, 11, 9)
    tiny = cert_planner.build_plan(cert_name="x", daily_minutes=1, exam_date=None, start=start)
    huge = cert_planner.build_plan(cert_name="x", daily_minutes=9999, exam_date=None, start=start)
    assert tiny["tasks"][0]["minutes"] >= 15
    assert huge["tasks"][0]["minutes"] <= 480


def test_past_exam_date_is_refused():
    start = date(2026, 11, 9)
    with pytest.raises(ValueError):
        cert_planner.build_plan(cert_name="x", exam_date=start - timedelta(days=1), start=start)


# ---------------------------------------------------------------- CRUD


def test_create_plan_rejects_duplicate(uid):
    with user_scope(uid):
        cert_plan.create_plan(cert_code="cet6", cert_name="六级")
        with pytest.raises(ValueError):
            cert_plan.create_plan(cert_code="cet6", cert_name="六级")


def test_create_plan_validates_inputs(uid):
    with user_scope(uid):
        with pytest.raises(ValueError):
            cert_plan.create_plan(cert_code="cet6", cert_name="六级", daily_minutes=1)
        with pytest.raises(ValueError):
            cert_plan.create_plan(cert_code="cet6", cert_name="六级", level=9)
        with pytest.raises(ValueError):
            cert_plan.create_plan(cert_code="", cert_name="六级")


def test_plan_without_date_has_null_countdown(uid):
    with user_scope(uid):
        cert_plan.create_plan(cert_code="ruankao", cert_name="软考")
        plans = cert_plan.list_plans()
        assert plans[0]["days_left"] is None          # never a fake number
        assert plans[0]["exam_date"] is None


def test_countdown_uses_today(uid):
    with user_scope(uid):
        today = date(2026, 11, 9)
        cert_plan.create_plan(cert_code="cet6", cert_name="六级",
                              exam_date="2026-12-19")
        plans = cert_plan.list_plans(today=today)
        assert plans[0]["days_left"] == 40


def test_progress_reflects_checkins(uid):
    with user_scope(uid):
        plan = cert_plan.create_plan(cert_code="cet6", cert_name="六级")
        cert_plan.replace_tasks(plan["id"], [
            {"date": "2026-11-10", "title": "A", "minutes": 30},
            {"date": "2026-11-11", "title": "B", "minutes": 30},
        ])
        tasks = cert_plan.list_tasks(plan["id"])
        cert_plan.set_task_done(tasks[0]["id"], True)
        progress = cert_plan.plan_progress(plan["id"])
        assert progress == {"total": 2, "done": 1, "minutes_done": 30, "progress": 0.5}


def test_delete_plan_removes_tasks(uid):
    with user_scope(uid):
        plan = cert_plan.create_plan(cert_code="cet6", cert_name="六级")
        cert_plan.replace_tasks(plan["id"], [{"date": "2026-11-10", "title": "A"}])
        assert cert_plan.delete_plan(plan["id"]) is True
        assert cert_plan.get_plan(plan["id"]) is None
        assert cert_plan.list_tasks(plan["id"]) == []


def test_plan_is_owner_scoped(uid):
    other = "u-other-certplan"
    with user_scope(uid):
        plan = cert_plan.create_plan(cert_code="cet6", cert_name="六级")
    with user_scope(other):
        assert cert_plan.get_plan(plan["id"]) is None
        assert cert_plan.delete_plan(plan["id"]) is False
        with pytest.raises(NotFound):
            cert_plan.update_plan(plan["id"], {"daily_minutes": 30})


# ------------------------------------------------------------- tool layer


def test_tool_creates_plan_from_catalog(uid):
    with user_scope(uid):
        result = invoke_tool("cert_plan.create",
                             {"cert_code": "cet6", "exam_date": "2026-12-19",
                              "level": 2, "daily_minutes": 90})
    assert result["cert_name"]
    assert result["task_count"] > 0
    assert result["official_url"].startswith("http")


def test_tool_rejects_unknown_cert(uid):
    with user_scope(uid):
        result = invoke_tool("cert_plan.create", {"cert_code": "not_a_cert"})
    assert result["ok"] is False
    assert result["error"]["code"] == "cert_plan_validation"


def test_refusals_are_not_reported_as_success():
    """A failed write must raise, never silently 'succeed'."""
    with user_scope("u-refusal-check"):
        result = invoke_tool("cert_plan.create", {"cert_code": "nope"})
        assert result["ok"] is False


def test_result_marks_plan_done(uid):
    with user_scope(uid):
        plan = cert_plan.create_plan(cert_code="cet6", cert_name="六级")
        invoke_tool("cert_plan.result", {"cert_code": "cet6", "passed": True,
                                         "plan_id": plan["id"]})
        assert cert_plan.get_plan(plan["id"])["status"] == "done"
        results = cert_plan.list_results()
        assert results[0]["passed"] is True


# ------------------------------------------------------------- catalog data


def test_every_cert_has_official_url_and_precision():
    for item in catalog.CERTS:
        assert item.official_url.startswith("http"), item.code
        assert item.date_precision in ("confirmed", "convention"), item.code


def test_confirmed_cert_has_a_date():
    for item in catalog.CERTS:
        if item.date_precision == "confirmed":
            assert item.next_exam_date, item.code


def test_eligibility_never_fabricates():
    """Unverified certs must point at the official page, not invent conditions."""
    from app.data_access.catalog import _eligibility

    for item in catalog.CERTS:
        text = _eligibility(item)
        assert text
        if item.code not in __import__("app.data_access.catalog", fromlist=["_ELIGIBILITY"])._ELIGIBILITY:
            assert "官网" in text

"""Contest projects: plan generation, task/pipeline, outcome archiving."""
from datetime import date, timedelta

import pytest
from sqlalchemy import delete

from app.agent import contest_planner
from app.agent.tool_registry import ensure_defaults, invoke_tool
from app.data_access import catalog, contest_project, user_scope


@pytest.fixture(autouse=True)
def _ready(uid):
    ensure_defaults()
    yield
    from app.db import SessionLocal
    with SessionLocal() as session, session.begin():
        for model in (contest_project.ProjectTask, contest_project.ProjectMaterial,
                      contest_project.ProjectOutcome, contest_project.ContestProject):
            session.execute(delete(model).where(model.user_id == uid))


# ------------------------------------------------------------------ planner


def test_plan_with_deadline_spans_exactly_that_window():
    start, end = date(2026, 11, 10), date(2026, 12, 20)
    plan = contest_planner.build_plan(title="蓝桥杯", deadline=end, level=2, start=start)
    assert plan["deadline_known"] is True
    dues = [date.fromisoformat(t["due_on"]) for t in plan["tasks"]]
    assert min(dues) >= start and max(dues) <= end
    assert len(plan["stages"]) >= 2


def test_missing_deadline_uses_default_runway_and_says_so():
    start = date(2026, 11, 10)
    plan = contest_planner.build_plan(title="大创", deadline=None, level=1, start=start)
    assert plan["deadline_known"] is False
    # 默认 3 周，且不假装这是官方日期
    assert plan["end"] == (start + timedelta(days=contest_planner.DEFAULT_RUNWAY_DAYS - 1)).isoformat()


def test_past_deadline_is_refused():
    start = date(2026, 11, 10)
    with pytest.raises(ValueError):
        contest_planner.build_plan(title="x", deadline=start - timedelta(days=1), start=start)


def test_short_runway_collapses_stages():
    start = date(2026, 11, 10)
    plan = contest_planner.build_plan(title="x", deadline=start + timedelta(days=5), start=start)
    assert len(plan["stages"]) == 2


def test_tasks_are_checkpoints_not_daily():
    """备赛任务按阶段拆分，不会每天一条。"""
    start = date(2026, 11, 10)
    plan = contest_planner.build_plan(title="x", deadline=start + timedelta(days=30), start=start)
    assert len(plan["tasks"]) < 30


# ------------------------------------------------------------------- CRUD


def test_create_project_defaults_to_unknown_deadline(uid):
    with user_scope(uid):
        project = contest_project.create_project(title="蓝桥杯", contest_code="lanqiao")
        assert project["deadline"] is None
        assert project["deadline_source"] == "unknown"


def test_duplicate_join_is_refused(uid):
    with user_scope(uid):
        contest_project.create_project(title="蓝桥杯", contest_code="lanqiao")
        with pytest.raises(ValueError):
            contest_project.create_project(title="蓝桥杯", contest_code="lanqiao")


def test_project_progress_tracks_tasks(uid):
    with user_scope(uid):
        project = contest_project.create_project(title="蓝桥杯")
        contest_project.replace_tasks(project["id"], [
            {"title": "A", "due_on": "2026-11-15"},
            {"title": "B", "due_on": "2026-11-20"},
        ])
        tasks = contest_project.list_tasks(project["id"])
        contest_project.set_task_done(tasks[0]["id"], True)
        refreshed = contest_project.list_projects()[0]
        assert refreshed["task_done"] == 1
        assert refreshed["progress"] == 0.5


def test_outcome_marks_project_submitted(uid):
    with user_scope(uid):
        project = contest_project.create_project(title="蓝桥杯")
        contest_project.record_outcome(title="省赛三等奖", project_id=project["id"])
        assert contest_project.get_project(project["id"])["status"] == "submitted"
        assert contest_project.list_outcomes()[0]["title"] == "省赛三等奖"


def test_delete_project_removes_children(uid):
    with user_scope(uid):
        project = contest_project.create_project(title="蓝桥杯")
        contest_project.add_task(project["id"], title="A")
        contest_project.add_material(project["id"], title="选题文档")
        assert contest_project.delete_project(project["id"]) is True
        assert contest_project.list_tasks(project["id"]) == []
        assert contest_project.list_materials(project["id"]) == []


def test_project_is_owner_scoped(uid):
    other = "u-other-contest"
    with user_scope(uid):
        project = contest_project.create_project(title="蓝桥杯")
    with user_scope(other):
        assert contest_project.get_project(project["id"]) is None
        assert contest_project.delete_project(project["id"]) is False


def test_upcoming_tasks_across_projects(uid):
    with user_scope(uid):
        p = contest_project.create_project(title="蓝桥杯")
        contest_project.add_task(p["id"], title="交初稿", due_on="2026-11-15")
        contest_project.add_task(p["id"], title="远期任务", due_on="2027-06-01")
        tasks = contest_project.upcoming_tasks(days=30, today=date(2026, 11, 10))
        assert [t["title"] for t in tasks] == ["交初稿"]
        assert tasks[0]["project_title"] == "蓝桥杯"


# ------------------------------------------------------ recommendation


def test_four_contest_buckets():
    result = catalog.recommend_contests_grouped("软件工程", 2)
    assert set(result["buckets"]) == {"subject", "innovation", "tech", "general"}
    assert result["labels"]["tech"] == "AI 与科技"


def test_joined_contest_is_hidden():
    result = catalog.recommend_contests_grouped("软件工程", 2, joined=["lanqiao"])
    codes = {i["code"] for b in result["buckets"].values() for i in b}
    assert "lanqiao" not in codes


def test_reasons_are_attached():
    result = catalog.recommend_contests_grouped("软件工程", 2)
    for bucket in result["buckets"].values():
        for item in bucket:
            assert item["reason"]


def test_search_returns_real_contests():
    hits = catalog.search_contests("建模")
    assert hits and all(h["official_url"].startswith("http") for h in hits)


def test_no_contest_invents_a_date():
    for item in catalog.CONTESTS:
        if item.date_precision == "convention":
            assert item.next_date is None, item.code


# ------------------------------------------------------------- tools


def test_join_tool_creates_project_and_tasks(uid):
    with user_scope(uid):
        result = invoke_tool("contest.join", {"contest_code": "lanqiao", "level": 2})
    assert result["project_id"]
    assert result["task_count"] > 0
    assert result["deadline_known"] is False


def test_join_unknown_contest_is_refused(uid):
    with user_scope(uid):
        result = invoke_tool("contest.join", {"contest_code": "not_real"})
    assert result["ok"] is False

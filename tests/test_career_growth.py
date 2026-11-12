"""Career directions, skill gaps, and the growth module's privacy rules."""
from datetime import date, timedelta

import pytest
from sqlalchemy import delete

from app.data_access import career, growth, user_scope


@pytest.fixture(autouse=True)
def _ready(uid):
    yield
    from app.db import SessionLocal
    with SessionLocal() as session, session.begin():
        for model in (growth.SkillLevel, growth.HabitCheck, growth.Habit,
                      growth.Diary, growth.GrowthReview):
            session.execute(delete(model).where(model.user_id == uid))


# ---------------------------------------------------------------- career


def test_every_role_has_official_free_structure():
    for role in career.ROLES:
        assert role.title and role.family and role.summary
        assert role.skills, role.code
        assert role.verified_at


def test_roles_are_major_mapped():
    hits = career.roles_for_group("accounting")
    titles = {r.title for r in hits}
    assert "审计助理" in titles
    assert "财务会计" in titles


def test_recommend_returns_two_plus_rest():
    result = career.recommend_roles(major_group="accounting", limit=2)
    assert len(result["now"]) == 2
    assert len(result["rest"]) > 0
    assert all(r["reason"] for r in result["now"])


def test_no_major_falls_back_to_empty_rather_than_junk():
    result = career.recommend_roles(major_group=None, limit=2)
    # 没有专业也没有目标时，不应硬凑推荐
    assert result["now"] == []


def test_career_goal_boosts_matching_role():
    plain = career.recommend_roles(major_group="accounting", limit=3)
    aimed = career.recommend_roles(major_group="accounting",
                                   career_goal="审计助理", limit=3)
    assert aimed["now"][0]["title"] == "审计助理"
    assert aimed["now"][0]["score"] >= plain["now"][0]["score"]


def test_skill_gap_orders_by_distance():
    gap = career.skill_gap("auditor", {"会计准则": 5, "Excel 与数据处理": 4})
    assert gap["rows"][0]["gap"] >= gap["rows"][-1]["gap"]
    assert "会计准则" not in gap["focus"]      # 已达标不进重点


def test_skill_gap_rejects_unknown_role():
    with pytest.raises(ValueError):
        career.skill_gap("not_a_role", {})


def test_job_boards_are_real_and_dated():
    boards = career.boards_for()
    assert boards
    for b in boards:
        assert b["url"].startswith("http")
        assert b["verified_at"]


# ---------------------------------------------------------------- skills


def test_skill_upsert_is_idempotent(uid):
    with user_scope(uid):
        growth.set_skill("SQL", 2)
        growth.set_skill("SQL", 4)
        skills = growth.skill_map()
        assert skills == {"SQL": 4}


def test_skill_level_is_bounded(uid):
    with user_scope(uid):
        with pytest.raises(ValueError):
            growth.set_skill("SQL", 9)


# ---------------------------------------------------------------- habits


def test_habit_check_and_streak(uid):
    today = date(2026, 11, 10)
    with user_scope(uid):
        habit = growth.create_habit("背单词")
        growth.check_habit(habit["id"], today)
        growth.check_habit(habit["id"], today - timedelta(days=1))
        items = growth.list_habits(today=today)
        assert items[0]["checked_today"] is True
        assert items[0]["streak"] == 2


def test_habit_uncheck_removes_row(uid):
    today = date(2026, 11, 10)
    with user_scope(uid):
        habit = growth.create_habit("跑步")
        growth.check_habit(habit["id"], today, True)
        growth.check_habit(habit["id"], today, False)
        assert growth.list_habits(today=today)[0]["checked_today"] is False


def test_habit_is_owner_scoped(uid):
    other = "u-other-habit"
    with user_scope(uid):
        habit = growth.create_habit("我的习惯")
    with user_scope(other):
        assert growth.list_habits() == []
        with pytest.raises(growth.NotFound):
            growth.check_habit(habit["id"])


# --------------------------------------------------------------- diaries


def test_diary_requires_content(uid):
    with user_scope(uid):
        with pytest.raises(ValueError):
            growth.add_diary(learned="", problem="")


def test_diary_hard_delete(uid):
    with user_scope(uid):
        entry = growth.add_diary(learned="学了窗口函数")
        assert growth.delete_diary(entry["id"]) is True
        assert growth.list_diaries() == []


def test_diary_delete_all(uid):
    with user_scope(uid):
        growth.add_diary(learned="a")
        growth.add_diary(learned="b")
        assert growth.delete_all_diaries() == 2
        assert growth.list_diaries() == []


def test_diary_is_private_to_owner(uid):
    other = "u-other-diary"
    with user_scope(uid):
        growth.add_diary(learned="只有我能看")
    with user_scope(other):
        assert growth.list_diaries() == []
        assert growth.delete_all_diaries() == 0


# ---------------------------------------------------------- growth report


def test_dashboard_uses_real_zeroes():
    from app.agent.growth_report import dashboard

    with user_scope("u-dash-empty"):
        metrics = dashboard(today=date(2026, 11, 10))
    assert metrics["study_minutes_week"] == 0
    assert metrics["goals"]["total"] == 0


def test_review_fallback_never_claims_model():
    from app.agent.growth_report import _fallback_review

    metrics = {"goals": {"total": 0, "done": 0, "avg_ratio": 0.0},
               "study_minutes_week": 0, "habits": {"total": 0, "checked_week": 0,
                                                   "target_week": 0, "best_streak": 0},
               "cert": {"plans": 0, "tasks_done": 0, "tasks_total": 0},
               "contest": {"projects": 0, "outcomes": 0},
               "diaries_week": 0, "upcoming_tasks": []}
    review = _fallback_review(metrics, "week")
    assert review["generated_by"] == "fallback"
    assert review["next_steps"]


def test_field_name_detection_catches_data_dumps():
    from app.agent.growth_report import _mentions_field_names, _prose_summary

    assert _mentions_field_names("本周目标总数为0，完成0")
    prose = _prose_summary({"goals": {}, "habits": {}, "study_minutes_week": 0})
    assert "目标总数为" not in prose

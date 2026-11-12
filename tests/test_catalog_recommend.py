"""Catalog recommendation contracts: major mapping, ranking, honesty about dates.

No network and no model. Every assertion here is about deterministic code.
"""
import pytest
from sqlalchemy import delete

from app.agent.tool_registry import ensure_defaults, invoke_tool
from app.data_access import catalog, user_scope
from app.agent.memory import profile as profile_api


@pytest.fixture(autouse=True)
def _ready(uid):
    ensure_defaults()
    from app.data_access import rec_feedback as rec

    with user_scope(uid):
        yield
        from app.db import SessionLocal
        with SessionLocal() as session, session.begin():
            session.execute(delete(rec.RecFeedback).where(rec.RecFeedback.user_id == uid))


# ------------------------------------------------------------ major mapping


@pytest.mark.parametrize("major,group", [
    ("软件工程", "software"),
    ("计算机科学与技术", "computer"),
    ("会计学", "accounting"),
    ("临床医学", "medicine"),
    ("汉语言文学", "chinese"),
    ("土木工程", "civil"),
    ("英语", "foreign_lang"),
])
def test_known_majors_resolve(major, group):
    assert catalog.normalize_major(major) == group


def test_substring_major_resolves():
    # Real majors carry suffixes like 卓越班 / 实验班.
    assert catalog.normalize_major("软件工程（卓越工程师班）") == "software"


def test_unknown_major_returns_none():
    assert catalog.normalize_major("星际航行学") is None
    assert catalog.normalize_major("") is None


def test_group_label_is_human_readable():
    assert catalog.group_label("software") == "计算机类（软件）"


# --------------------------------------------------------------- ranking


def test_on_major_outranks_general():
    rec = catalog.recommend_certs("会计学", 2, limit=3)
    # An accounting-family cert must lead; CET is general and must not beat it.
    assert rec.now[0]["reason_kind"] == "direct"
    assert rec.now[0]["code"] in ("shenji_初级", "kuaiji_初级")
    assert rec.major_group_label == "工商管理类（会计）"


def test_contest_on_major_outranks_general():
    rec = catalog.recommend_contests("软件工程", 2, limit=3)
    codes = {item["code"] for item in rec.now}
    assert "jsjds" in codes or "lanqiao" in codes


def test_later_bucket_holds_high_min_grade():
    rec = catalog.recommend_certs("会计学", 1, limit=10)
    later_codes = {item["code"] for item in rec.later}
    assert "cpa" in later_codes          # min_grade 4
    now_codes = {item["code"] for item in rec.now}
    assert "cpa" not in now_codes


def test_grade_changes_bucket():
    freshman = catalog.recommend_certs("会计学", 1, limit=10)
    senior = catalog.recommend_certs("会计学", 4, limit=10)
    assert "cpa" in {i["code"] for i in senior.now}
    assert "cpa" in {i["code"] for i in freshman.later}


def test_unknown_major_falls_back_to_everything():
    rec = catalog.recommend_certs("星际航行学", 2, limit=3)
    assert rec.unresolved_major is True
    assert len(rec.now) == 3          # still useful rather than empty


def test_joined_certs_are_excluded():
    rec = catalog.recommend_certs("软件工程", 2, limit=10, joined={"ncre2"})
    assert "ncre2" not in {item["code"] for item in rec.now + rec.later}


def test_dismissed_contests_are_excluded():
    rec = catalog.recommend_contests("软件工程", 2, limit=10, dismissed={"lanqiao"})
    assert "lanqiao" not in {item["code"] for item in rec.now + rec.later}


def test_ranking_is_stable_across_calls():
    first = catalog.recommend_certs("软件工程", 2, limit=5).as_dict()
    second = catalog.recommend_certs("软件工程", 2, limit=5).as_dict()
    assert first == second


# ------------------------------------------------------------ date honesty


def test_every_item_carries_source_and_precision():
    for item in list(catalog.CERTS) + list(catalog.CONTESTS):
        assert item.official_url.startswith("http"), item.code
        assert item.date_precision in {"confirmed", "convention"}, item.code
        assert item.verified_at, item.code


def test_confirmed_items_have_a_concrete_date():
    for item in list(catalog.CERTS) + list(catalog.CONTESTS):
        if item.date_precision == "confirmed":
            date = getattr(item, "next_exam_date", None) or getattr(item, "next_date", None)
            assert date, f"{item.code} claims confirmed precision without a date"


def test_codes_are_unique():
    codes = [item.code for item in list(catalog.CERTS) + list(catalog.CONTESTS)]
    assert len(codes) == len(set(codes))


# ------------------------------------------------------------------ tools


def test_recommend_uses_profile_major(uid):
    profile_api.save(uid, {"major": "会计学", "grade": "大二"})
    result = invoke_tool("cert.recommend", {})
    assert result["major_used"] == "会计学"
    assert result["grade_used"] == 2
    assert result["now"][0]["reason_kind"] == "direct"


def test_explicit_major_overrides_profile(uid):
    profile_api.save(uid, {"major": "会计学", "grade": "大二"})
    result = invoke_tool("cert.recommend", {"major": "软件工程"})
    assert result["major_used"] == "软件工程"


def test_unknown_major_exposes_group_choices(uid):
    profile_api.save(uid, {"major": "星际航行学", "grade": "大一"})
    result = invoke_tool("cert.recommend", {})
    assert result["unresolved_major"] is True
    assert len(result["major_groups"]) > 10


def test_dismissed_cert_is_hidden_from_tool(uid):
    profile_api.save(uid, {"major": "软件工程", "grade": "大二"})
    first = invoke_tool("cert.recommend", {"limit": 5})
    target = first["now"][0]["code"]
    invoke_tool("catalog.feedback", {"kind": "cert", "code": target, "action": "dismissed"})
    second = invoke_tool("cert.recommend", {"limit": 5})
    assert target not in {item["code"] for item in second["now"]}


def test_feedback_rejects_bad_action(uid):
    result = invoke_tool("catalog.feedback", {"kind": "cert", "code": "cet4", "action": "maybe"})
    assert result["ok"] is False and result["error"]["code"] == "catalog_validation"


def test_major_groups_tool_lists_choices(uid):
    groups = invoke_tool("catalog.major_groups", {})["groups"]
    assert any(g["key"] == "computer" for g in groups)
    assert all(g["label"] for g in groups)


def test_grade_parsing_handles_chinese_numerals():
    from app.tools.recommend import _grade_number

    assert _grade_number("大三") == 3
    assert _grade_number("大四") == 4
    assert _grade_number("2024级") == 5 or _grade_number("2024级") == 1
    assert _grade_number("") == 0


# ------------------------------------------------- major/year extraction


@pytest.mark.parametrize("message,major,grade", [
    ("我叫王琳，大二会计学", "会计学", "大二"),
    ("我是软件工程专业的大三学生", "软件工程", "大三"),
    ("大三汉语言文学", "汉语言文学", "大三"),
    ("我大四了，读的是临床医学专业", "临床医学", "大四"),
])
def test_academic_extraction(message, major, grade):
    assert profile_api._declared_major(message) == major
    assert profile_api._declared_grade(message) == grade


@pytest.mark.parametrize("message", [
    "我在学英语",          # no marker: not a major declaration
    "小学二年级",          # not a university year
    "我今天很高兴",
])
def test_academic_extraction_ignores_ambiguous_text(message):
    assert profile_api._declared_major(message) == ""
    assert profile_api._declared_grade(message) == ""


def test_remember_academic_persists_and_is_idempotent(uid):
    changed = profile_api.remember_academic(uid, "大二会计学")
    assert changed == {"major": "会计学", "grade": "大二"}
    assert profile_api.get(uid)["major"] == "会计学"
    # Stating the same thing again must not bump memory_rev.
    before = profile_api.get(uid)["memory_rev"]
    assert profile_api.remember_academic(uid, "大二会计学") == {}
    assert profile_api.get(uid)["memory_rev"] == before


def test_remember_academic_ignores_unrecognised_major(uid):
    assert profile_api.remember_academic(uid, "我在学英语") == {}

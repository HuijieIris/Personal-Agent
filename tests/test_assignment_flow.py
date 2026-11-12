"""Assignment loop: natural-language deadlines, CRUD, and chat↔page parity."""
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import delete

from app.agent import deadline
from app.agent.tool_registry import ensure_defaults, invoke_tool
from app.data_access import NotFound, academic, user_scope

CST = timezone(timedelta(hours=8))
NOW = datetime(2026, 11, 9, 10, 0, tzinfo=CST)   # Monday morning


@pytest.fixture(autouse=True)
def _ready(uid):
    ensure_defaults()
    yield
    from app.db import SessionLocal
    with SessionLocal() as session, session.begin():
        for model in (academic.Assignment, academic.ClassSession, academic.Goal, academic.Course):
            session.execute(delete(model).where(model.user_id == uid))


# ------------------------------------------------------- deadline parsing


@pytest.mark.parametrize("text,expect", [
    ("今天审计学留了课堂作业，第78页的课后思考，截止到后天下午四点", "2026-11-11 16:00"),
    ("明天晚上8点前交", "2026-11-10 20:00"),
    ("下周三中午12点", "2026-11-18 12:00"),
    ("周六上午10点", "2026-11-14 10:00"),
    ("今晚十一点半", "2026-11-09 23:30"),
    ("11月20号", "2026-11-20 23:59"),
])
def test_relative_and_absolute_deadlines(text, expect):
    parsed = deadline.parse(text, now=NOW)
    assert parsed is not None, text
    assert parsed.value.strftime("%Y-%m-%d %H:%M") == expect


def test_last_mention_wins():
    # "今天留了作业，截止到后天" means the day after tomorrow.
    parsed = deadline.parse("今天留了作业，截止到后天下午四点", now=NOW)
    assert parsed.value.strftime("%Y-%m-%d %H:%M") == "2026-11-11 16:00"


def test_page_number_is_not_a_clock():
    parsed = deadline.parse("第78页的课后思考，后天交", now=NOW)
    assert parsed.value.hour == 23       # default, not 08:00 from "78"
    assert parsed.value.strftime("%m-%d") == "11-11"


def test_weekday_name_is_not_a_clock():
    parsed = deadline.parse("这个星期五下午四点", now=NOW)
    assert parsed.value.strftime("%Y-%m-%d %H:%M") == "2026-11-13 16:00"


def test_unparseable_returns_none():
    for text in ("", "记得做作业", "下周有空的时候"):
        assert deadline.parse(text, now=NOW) is None


def test_humanize_labels():
    target = datetime(2026, 11, 11, 16, 0, tzinfo=CST)
    assert deadline.humanize(target, now=NOW) == "后天 16:00"


# ------------------------------------------------------------- CRUD


def test_create_update_delete_roundtrip(uid):
    with user_scope(uid):
        item = academic.add_assignment(title="审计学报告",
                                       due_at="2026-11-15T23:59:00+08:00")
        assert item["status"] == "todo"

        moved = academic.update_assignment(item["id"],
                                           {"due_at": "2026-11-20T16:00:00+08:00"})
        assert moved["due_at"].startswith("2026-11-20T08:00")

        done = academic.update_assignment(item["id"], {"status": "done"})
        assert done["status"] == "done" and done["submitted_at"]

        assert academic.delete_assignment(item["id"]) is True
        assert academic.get_assignment(item["id"]) is None


def test_update_rejects_bad_status(uid):
    with user_scope(uid):
        item = academic.add_assignment(title="x")
        with pytest.raises(ValueError):
            academic.update_assignment(item["id"], {"status": "submitted"})


def test_update_is_scoped(uid):
    other = "u-other-assignment"
    with user_scope(uid):
        item = academic.add_assignment(title="我的作业")
    with user_scope(other):
        with pytest.raises(NotFound):
            academic.update_assignment(item["id"], {"title": "改掉"})


def test_update_cannot_touch_owner(uid):
    with user_scope(uid):
        item = academic.add_assignment(title="原样")
        updated = academic.update_assignment(item["id"], {"user_id": "hacker"})
        assert updated["user_id"] == uid
        assert updated["title"] == "原样"


def test_linking_unknown_course_is_refused(uid):
    with user_scope(uid):
        item = academic.add_assignment(title="x")
        with pytest.raises(NotFound):
            academic.update_assignment(item["id"], {"course_id": 999999})


# ------------------------------------------------- duplicate detection


def test_duplicate_title_is_detectable(uid):
    with user_scope(uid):
        academic.add_assignment(title="第78页课后思考")
        assert len(academic.find_assignment_by_title("第78页课后思考")) == 1
        assert len(academic.find_assignment_by_title("第78页")) == 1
        assert academic.find_assignment_by_title("完全无关") == []


def test_finished_work_is_not_a_duplicate_candidate(uid):
    with user_scope(uid):
        item = academic.add_assignment(title="已交的作业")
        academic.set_assignment_status(item["id"], "done")
        assert academic.find_assignment_by_title("已交的作业") == []


# ------------------------------------------------------------- overdue


def test_overdue_excludes_finished(uid):
    now = datetime.now(timezone.utc)
    with user_scope(uid):
        late = academic.add_assignment(title="拖着的", due_at=now - timedelta(hours=5))
        finished = academic.add_assignment(title="做完的", due_at=now - timedelta(hours=5))
        academic.set_assignment_status(finished["id"], "done")
        assert [a["id"] for a in academic.overdue()] == [late["id"]]


# --------------------------------------------------- tools through registry


def test_tools_expose_update_and_delete(uid):
    with user_scope(uid):
        created = invoke_tool("assignment.add", {"title": "工具创建的"})["assignment"]
        updated = invoke_tool("assignment.update",
                              {"assignment_id": created["id"], "status": "doing"})
        assert updated["assignment"]["status"] == "doing"
        assert invoke_tool("assignment.delete", {"assignment_id": created["id"]})["ok"] is True
        assert academic.get_assignment(created["id"]) is None


# ------------------------------------------------------- routing rules


@pytest.mark.parametrize("message,expect", [
    ("审计学那个作业改到下周五交", "assignment.update"),
    ("把作业改到明天", "assignment.update"),
    ("审计学作业做完了", "assignment.update"),
    ("删掉审计学那个作业", "assignment.delete"),
    ("审计学留了作业，截止到后天下午四点", "assignment.add"),
    ("我有什么作业", "assignment.list"),
])
def test_assignment_rules_route_without_model(message, expect):
    from app.agent.tool_selection import rule_based_selection

    selection = rule_based_selection(message)
    assert selection is not None, message
    assert selection.tool == expect


@pytest.mark.parametrize("message", [
    "今天天气怎么样",
    "我该考什么证",
    "我叫小明",
    "",
])
def test_non_assignment_text_is_not_hijacked(message):
    from app.agent.tool_selection import rule_based_selection

    assert rule_based_selection(message) is None


def test_delete_wins_over_update_when_both_words_present():
    from app.agent.tool_selection import rule_based_selection

    assert rule_based_selection("删掉这条作业，别改成别的").tool == "assignment.delete"


def test_failure_reply_never_claims_success():
    import app.agent.academic_chat as chat

    for code in ("deadline_unresolved", "target_unresolved", "tool_error"):
        text = chat._failure_reply("assignment.add", code, "")
        assert text
        for claim in ("已保存", "记下了", "改好了", "成功"):
            assert claim not in text, (code, claim)


# ------------------------------------------------- course + slot pairing


@pytest.mark.parametrize("message,expect", [
    ("帮我加一门审计学，周一上午八点到九点四十，教室A301",
     {"weekday": 1, "start_time": "08:00", "end_time": "09:40", "location": "A301"}),
    ("帮我加一门财务会计，周三下午两点到三点四十，教室B205",
     {"weekday": 3, "start_time": "14:00", "end_time": "15:40", "location": "B205"}),
    ("加一门英语，周五晚上七点到八点半",
     {"weekday": 5, "start_time": "19:00", "end_time": "20:30", "location": ""}),
])
def test_course_slot_extraction(message, expect):
    import app.agent.academic_chat as chat

    assert chat._extract_course_slot(message) == expect


def test_course_without_weekday_has_no_slot():
    import app.agent.academic_chat as chat

    assert chat._extract_course_slot("加一门课：数据结构") is None


@pytest.mark.parametrize("message,expect", [
    ("帮我加一门财务会计，周三下午两点", "财务会计"),
    ("帮我加一门课：数据结构，周二上午十点", "数据结构"),
    ("添加课程 操作系统", "操作系统"),
    ("新增课程：高等数学", "高等数学"),
])
def test_course_name_rule_fallback(message, expect):
    import app.agent.academic_chat as chat

    assert chat._extract_course_rule(message)["name"] == expect


def test_two_is_not_three_in_chinese_numerals():
    from app.agent import deadline

    assert deadline._parse_clock("下午两点") == (14, 0)
    assert deadline._parse_clock("下午两点半") == (14, 30)


# ------------------------------------------- 关联课程与无截止时间创建


def test_assignment_links_to_course_when_named(uid):
    import app.agent.academic_chat as chat

    with user_scope(uid):
        academic.create_course(name="审计学")
        args = chat._extract_assignment(uid, "审计学留了作业，第78页")
        assert args["course_id"] is not None
        created = invoke_tool("assignment.add", args)["assignment"]
        assert created["course_id"] is not None


def test_assignment_without_deadline_is_still_created(uid):
    """没提时间也要能建，并在回复里说明缺截止时间。"""
    import app.agent.academic_chat as chat

    with user_scope(uid):
        reply, detail = chat.run("assignment.add", "审计学留了作业，第78页",
                                 {"user_id": uid})
        assert detail.get("ok") is True
        assert "还没设截止时间" in reply
        listed = academic.list_assignments()
        assert listed and listed[0]["due_at"] is None


def test_assignment_with_deadline_still_parsed(uid):
    import app.agent.academic_chat as chat

    with user_scope(uid):
        args = chat._extract_assignment(uid, "审计学作业截止到后天下午四点")
        assert args.get("due_at")


def test_unlinked_assignment_keeps_empty_course(uid):
    import app.agent.academic_chat as chat

    with user_scope(uid):
        args = chat._extract_assignment(uid, "写一份读书笔记")
        assert "course_id" not in args
        created = invoke_tool("assignment.add", args)["assignment"]
        assert created["course_id"] is None


# -------------------------------------------- 课程名匹配与回复带课程


@pytest.mark.parametrize("message,expect_course", [
    ("今天留了审计学 课后第88页的前三题", "审计学"),
    ("审计学作业", "审计学"),
    ("财务留了作业，第三章习题", "财务会计"),
    ("今天的财务会计作业", "财务会计"),
])
def test_course_matched_from_message(uid, message, expect_course):
    import app.agent.academic_chat as chat

    with user_scope(uid):
        audit = academic.create_course(name="审计学")
        finance = academic.create_course(name="财务会计")
        expected = audit["id"] if expect_course == "审计学" else finance["id"]
        assert chat._match_course_in_message(uid, message) == expected


def test_short_form_resolves_to_full_course_name(uid):
    import app.agent.academic_chat as chat

    with user_scope(uid):
        finance = academic.create_course(name="财务会计")
        assert chat._resolve_course(uid, "财务") == finance["id"]


def test_unknown_course_name_is_not_forced(uid):
    import app.agent.academic_chat as chat

    with user_scope(uid):
        academic.create_course(name="审计学")
        # 没建「高数」，不应硬套到别的课上
        assert chat._match_course_in_message(uid, "高数作业第三章") is None


def test_reply_states_the_course(uid):
    import app.agent.academic_chat as chat

    with user_scope(uid):
        academic.create_course(name="审计学")
        reply, detail = chat.run("assignment.add", "今天留了审计学 课后第88页的前三题",
                                 {"user_id": uid})
        assert detail.get("ok") is True
        assert "审计学" in reply
        assert "课后第88页" in reply


def test_reply_without_course_has_no_empty_prefix(uid):
    import app.agent.academic_chat as chat

    with user_scope(uid):
        reply, _ = chat.run("assignment.add", "写一份读书笔记", {"user_id": uid})
        assert "·" not in reply.split("「")[0]


def test_ambiguous_prefix_does_not_guess(uid):
    import app.agent.academic_chat as chat

    with user_scope(uid):
        academic.create_course(name="财务会计")
        academic.create_course(name="财务管理")
        # "财务" 同时匹配两门，不该乱猜
        assert chat._resolve_course(uid, "财务") is None
        # 说全名就能确定
        finance = [c for c in academic.list_courses() if c["name"] == "财务会計" or c["name"] == "财务会计"][0]
        assert chat._resolve_course(uid, "财务会计") == finance["id"]


# ------------------------------------- 无课程时按话里课名建课并关联


def test_missing_course_is_created_from_speech(uid):
    """用户说了「审计学」，即使课程表里没有，也要建出来并关联。"""
    import app.agent.academic_chat as chat

    with user_scope(uid):
        assert academic.list_courses() == []
        reply, detail = chat.run("assignment.add",
                                 "今天留了审计学 课后第89页的前三题",
                                 {"user_id": uid})
        assert detail.get("ok") is True
        courses = academic.list_courses()
        assert [c["name"] for c in courses] == ["审计学"]
        items = academic.list_assignments()
        assert items[0]["course_id"] == courses[0]["id"]
        assert "审计学" in reply


def test_short_form_reuses_existing_course(uid):
    """已有「财务会计」时，说「财务」不该再建一门「财务」。"""
    import app.agent.academic_chat as chat

    with user_scope(uid):
        finance = academic.create_course(name="财务会计")
        chat.run("assignment.add", "财务留了作业，第三章习题", {"user_id": uid})
        names = [c["name"] for c in academic.list_courses()]
        assert names == ["财务会计"]          # 没有多出「财务」
        items = academic.list_assignments()
        assert items[0]["course_id"] == finance["id"]


@pytest.mark.parametrize("message,expected", [
    ("今天留了审计学 课后第89页的前三题", "审计学"),
    ("审计学的作业第13页", "审计学"),
    ("留了审计学课后习题", "审计学"),
])
def test_spoken_course_extraction(uid, message, expected):
    import app.agent.academic_chat as chat

    assert chat._course_name_from_message(uid, message) == expected


# ------------------------------------------- 口语课名展开与课堂平台词


@pytest.mark.parametrize("spoken,full", [
    ("高数", "高等数学"),
    ("线代", "线性代数"),
    ("大物", "大学物理"),
    ("财会", "财务会计"),
    ("审计", "审计学"),
])
def test_shortform_expands_to_full_name(uid, spoken, full):
    import app.agent.academic_chat as chat

    assert chat._expand_course_shortform(spoken) == full


def test_gaoshu_creates_full_course_name(uid):
    import app.agent.academic_chat as chat

    with user_scope(uid):
        reply, detail = chat.run("assignment.add", "今天留了高数作业第13页前4道题目",
                                 {"user_id": uid})
        assert detail.get("ok") is True
        assert [c["name"] for c in academic.list_courses()] == ["高等数学"]
        assert "高等数学" in reply


@pytest.mark.parametrize("message", [
    "今天上财务会计课的时候，老师留了5道雨课堂的题目",
    "老师布置了课后习题第三章",
    "学习通上有个任务",
])
def test_classroom_platform_words_route_to_add(message):
    from app.agent.tool_selection import rule_based_selection

    selection = rule_based_selection(message)
    assert selection is not None, message
    assert selection.tool == "assignment.add"


def test_yuketang_assignment_is_persisted(uid):
    """「雨课堂留了题」这类说法以前只说"记下了"但不落库。"""
    import app.agent.academic_chat as chat

    with user_scope(uid):
        reply, detail = chat.run(
            "assignment.add", "今天上财务会计课的时候，老师留了5道雨课堂的题目",
            {"user_id": uid})
        assert detail.get("ok") is True
        items = academic.list_assignments()
        assert len(items) == 1
        assert items[0]["course_id"] is not None
        assert "E_NODE_FAILED" not in reply


def test_list_intent_wins_over_add(uid):
    from app.agent.tool_selection import rule_based_selection

    for message in ("我有什么作业", "有哪些作业"):
        assert rule_based_selection(message).tool == "assignment.list"

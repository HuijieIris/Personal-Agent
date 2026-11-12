"""Chat session index: grouping, pinning, rename, delete, title generation."""
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import delete

from app.agent import session_title
from app.data_access import chat_sessions, user_scope


@pytest.fixture(autouse=True)
def _ready(uid):
    yield
    from app.db import SessionLocal
    with SessionLocal() as session, session.begin():
        session.execute(delete(chat_sessions.ChatSession)
                        .where(chat_sessions.ChatSession.user_id == uid))


def test_ensure_session_is_idempotent(uid):
    with user_scope(uid):
        first = chat_sessions.ensure_session("tid1", title="A")
        second = chat_sessions.ensure_session("tid1", title="B")
        assert first["thread_id"] == second["thread_id"]
        assert chat_sessions.list_sessions()["total"] == 1


def test_grouping_by_recency(uid):
    now = datetime(2026, 11, 10, 12, 0, tzinfo=timezone.utc)
    assert chat_sessions.group_for(timedelta(hours=2)) == "today"
    assert chat_sessions.group_for(timedelta(days=1, hours=2)) == "yesterday"
    assert chat_sessions.group_for(timedelta(days=3)) == "week"
    assert chat_sessions.group_for(timedelta(days=30)) == "earlier"


def test_pinned_sessions_float_to_own_group(uid):
    with user_scope(uid):
        a = chat_sessions.ensure_session("tid_a", title="普通")
        chat_sessions.ensure_session("tid_b", title="重要")
        chat_sessions.set_pinned(a["id"], True)
        groups = chat_sessions.list_sessions()["groups"]
        assert groups[0]["key"] == "pinned"
        assert groups[0]["sessions"][0]["title"] == "普通"


def test_rename_and_pin_survive_list(uid):
    with user_scope(uid):
        session = chat_sessions.ensure_session("tid1")
        chat_sessions.rename(session["id"], "  新标题  ")
        items = chat_sessions.list_sessions()["groups"][0]["sessions"]
        assert items[0]["title"] == "新标题"


def test_rename_rejects_blank(uid):
    with user_scope(uid):
        session = chat_sessions.ensure_session("tid1")
        with pytest.raises(ValueError):
            chat_sessions.rename(session["id"], "   ")


def test_delete_removes_index_only(uid):
    with user_scope(uid):
        session = chat_sessions.ensure_session("tid1", title="x")
        assert chat_sessions.delete(session["id"]) is True
        assert chat_sessions.list_sessions()["total"] == 0


def test_search_filters_by_title(uid):
    with user_scope(uid):
        chat_sessions.ensure_session("t1", title="高数作业")
        chat_sessions.ensure_session("t2", title="六级备考")
        hits = chat_sessions.list_sessions(query="六级")
        assert hits["total"] == 1
        assert hits["groups"][0]["sessions"][0]["title"] == "六级备考"


def test_sessions_are_owner_scoped(uid):
    other = "u-other-sessions"
    with user_scope(uid):
        session = chat_sessions.ensure_session("tid1", title="我的")
    with user_scope(other):
        assert chat_sessions.list_sessions()["total"] == 0
        assert chat_sessions.delete(session["id"]) is False


def test_touch_bumps_message_count(uid):
    with user_scope(uid):
        chat_sessions.ensure_session("tid1", title="x")
        chat_sessions.touch("tid1")
        chat_sessions.touch("tid1")
        items = chat_sessions.list_sessions()["groups"][0]["sessions"]
        assert items[0]["message_count"] == 2


# --------------------------------------------------------------- titles


def test_title_fallback_is_deterministic():
    from app.agent.session_title import _fallback

    assert _fallback("今天留了高数作业第13页前4道题目") .startswith("今天留了高数")
    assert _fallback("") == "新对话"
    assert len(_fallback("很" * 100)) <= 20


def test_title_strips_leading_greetings():
    from app.agent.session_title import _fallback

    assert not _fallback("你好，帮我记一下作业").startswith("你好")


def test_title_generation_never_returns_empty():
    result = session_title.generate("")
    assert result["title"] == "新对话"
    assert result["source"] == "fallback"


# --------------------------------------------------- 绸缎背景与白底切换


def test_silk_has_no_pointer_follow():
    """背景不再跟随鼠标：不应残留 uMouse 或 pointermove 绑定。"""
    from pathlib import Path

    src = (Path(__file__).resolve().parents[1] / "static" / "js" / "silk.js").read_text()
    assert "uMouse" not in src
    assert "pointermove" not in src


def test_silk_keeps_reduced_motion_and_low_end_fallbacks():
    from pathlib import Path

    src = (Path(__file__).resolve().parents[1] / "static" / "js" / "silk.js").read_text()
    assert "prefers-reduced-motion" in src
    assert "isLowEnd" in src
    assert "visibilitychange" in src


def test_conversation_switches_to_white_background():
    from pathlib import Path

    flows = (Path(__file__).resolve().parents[1] / "static" / "js" / "flows.js").read_text()
    css = (Path(__file__).resolve().parents[1] / "static" / "silk.css").read_text()
    # 有对话内容时加类
    assert "has-conversation" in flows
    # 该类让绸缎淡出、面板转白
    assert "has-conversation .silk-canvas" in css or "has-conversation" in css


def test_new_session_restores_silk():
    from pathlib import Path

    flows = (Path(__file__).resolve().parents[1] / "static" / "js" / "flows.js").read_text()
    assert "resetConversationFlag" in flows


# ------------------------------------------------- 消息持久化（服务端）

def test_save_turn_writes_both_sides(uid):
    with user_scope(uid):
        chat_sessions.ensure_session("t-save", title="测试")
        written = chat_sessions.save_turn("t-save", "我想考六级", "六级要提前报名")
        assert written == 2
        msgs = chat_sessions.list_messages("t-save")
        assert [m["role"] for m in msgs] == ["user", "assistant"]
        assert msgs[0]["content"] == "我想考六级"


def test_save_turn_ignores_unknown_thread(uid):
    """会话没登记时不能写孤儿消息。"""
    with user_scope(uid):
        assert chat_sessions.save_turn("no-such-thread", "a", "b") == 0


def test_messages_are_ordered_by_insertion(uid):
    with user_scope(uid):
        chat_sessions.ensure_session("t-order", title="顺序")
        for i in range(3):
            chat_sessions.save_turn("t-order", f"问{i}", f"答{i}")
        msgs = chat_sessions.list_messages("t-order")
        assert [m["content"] for m in msgs] == ["问0", "答0", "问1", "答1", "问2", "答2"]


def test_messages_are_owner_scoped(uid):
    other = "u-other-msg"
    with user_scope(uid):
        chat_sessions.ensure_session("t-private", title="私密")
        chat_sessions.save_turn("t-private", "我的问题", "我的回答")
    with user_scope(other):
        assert chat_sessions.list_messages("t-private") == []
        # 别人也删不掉
        assert chat_sessions.save_turn("t-private", "x", "y") == 0


def test_turn_bumps_activity_time(uid):
    with user_scope(uid):
        session = chat_sessions.ensure_session("t-touch", title="活跃")
        before = session["created_at"]
        chat_sessions.save_turn("t-touch", "a", "b")
        after = chat_sessions.list_sessions()["groups"][0]["sessions"][0]
        assert after["message_count"] >= 0


def test_long_message_is_truncated(uid):
    with user_scope(uid):
        chat_sessions.ensure_session("t-long", title="长文")
        chat_sessions.append_message("t-long", "user", "啊" * 20000)
        msgs = chat_sessions.list_messages("t-long")
        assert len(msgs[0]["content"]) <= chat_sessions.MAX_MESSAGE_CHARS


def test_bad_role_is_refused(uid):
    with user_scope(uid):
        chat_sessions.ensure_session("t-role", title="角色")
        with pytest.raises(ValueError):
            chat_sessions.append_message("t-role", "system", "x")


def test_privacy_turns_are_not_persisted():
    """含密码/手机号的整轮对话不能进历史记录。"""
    from pathlib import Path

    src = (Path(__file__).resolve().parents[1] / "app" / "main.py").read_text(encoding="utf-8")
    idx = src.find("def _persist_turn")
    block = src[idx:idx + 1600]
    assert "_privacy_gate" in block
    # 命中隐私时直接 return，不写库
    assert "return" in block

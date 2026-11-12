"""Chat-side execution of academic tools: allowlist, extraction, rendering.

No network: the extractor is stubbed so the contracts under test are ours, not
the provider's wording of the day.
"""
import pytest

import app.agent.academic_chat as academic_chat
from app.agent import tool_registry
from app.data_access import academic, user_scope


@pytest.fixture(autouse=True)
def _ready(uid):
    tool_registry.ensure_defaults()
    yield


def test_allowlist_excludes_outward_and_foreign_tools():
    # Schedule/draft/crawl keep their own flows; nothing here may hijack them.
    for name in ("schedule.create", "draft_text", "web_fetch", "memory_forget"):
        assert academic_chat.handles(name) is False
    for name in ("course.add", "assignment.add", "workbench.today"):
        assert academic_chat.handles(name) is True


def test_unlisted_tool_never_runs(uid):
    with user_scope(uid):
        reply, detail = academic_chat.run("schedule.create", "随便", {"user_id": uid})
    assert reply is None and detail["skipped"] == "not_in_allowlist"


def test_missing_identity_is_a_refusal(uid):
    with user_scope(uid):
        reply, detail = academic_chat.run("course.list", "我有哪些课", {})
    assert reply is None and detail["skipped"] == "no_identity"


def test_write_without_extracted_args_does_not_guess(uid, monkeypatch):
    # Both the model and the rule fallback fail to yield a name.
    monkeypatch.setattr(academic_chat, "_extract", lambda *a, **k: None)
    monkeypatch.setattr(academic_chat, "_extract_course_rule", lambda *a, **k: None)
    with user_scope(uid):
        reply, detail = academic_chat.run("course.add", "加一门课", {"user_id": uid})
        assert detail["skipped"] == "args_unavailable"
        # A refusal is spoken, never left to the model to improvise.
        assert reply and "没有保存" not in reply and reply
        assert academic.list_courses() == []


def test_read_tool_runs_without_extraction(uid, monkeypatch):
    monkeypatch.setattr(academic_chat, "_extract",
                        lambda *a, **k: pytest.fail("read tools must not call the extractor"))
    with user_scope(uid):
        academic.create_course(name="编译原理")
        reply, detail = academic_chat.run("course.list", "我有哪些课", {"user_id": uid})
    assert detail == {"tool": "course.list", "ok": True}
    assert "编译原理" in reply


def test_extracted_args_are_validated_before_write(uid, monkeypatch):
    # A blank name passes JSON shape but must still be refused by the tool.
    monkeypatch.setattr(academic_chat, "_extract", lambda *a, **k: {"name": "   "})
    with user_scope(uid):
        reply, detail = academic_chat.run("course.add", "加一门课", {"user_id": uid})
        assert detail["skipped"] == "academic_validation"
        # A refusal must be stated, not silently dropped for the model to paper over.
        assert reply and "没有保存" in reply
        assert academic.list_courses() == []


def test_assignment_write_and_read_back(uid, monkeypatch):
    # assignment.add now resolves its deadline from the message itself, so the
    # fixture provides a parseable deadline instead of stubbing the extractor.
    with user_scope(uid):
        reply, detail = academic_chat.run(
            "assignment.add", "操作系统实验报告，截止到11月20号", {"user_id": uid})
        assert detail.get("ok") is True
        assert "操作系统实验报告" in reply
        listed = academic.list_assignments()
        assert [a["title"] for a in listed] == ["操作系统实验报告"]
        assert listed[0]["due_at"].startswith("2026-11-20")


def test_unknown_status_is_refused(uid, monkeypatch):
    with user_scope(uid):
        item = academic.add_assignment(title="作业 A")
    monkeypatch.setattr(academic_chat, "_extract",
                        lambda *a, **k: {"assignment_id": item["id"], "status": "submitted"})
    with user_scope(uid):
        reply, detail = academic_chat.run("assignment.set_status", "标记完成", {"user_id": uid})
        assert detail["skipped"] == "academic_validation"
        assert reply and "没有保存" in reply


def test_render_helpers_are_bounded():
    long_list = {"assignments": [{"title": f"作业{i}"} for i in range(20)]}
    text = academic_chat._describe("assignment.list", long_list)
    assert "作业0" in text and "作业19" not in text


def test_describe_returns_empty_for_unknown_shape():
    assert academic_chat._describe("course.add", {}) == ""
    assert academic_chat._describe("course.add", "not a dict") == ""

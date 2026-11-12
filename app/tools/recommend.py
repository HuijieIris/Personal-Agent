"""Certification and competition recommendation tools.

Ranking is pure code (see ``app.data_access.catalog``); the model only reads the
result. That keeps "why was this recommended" answerable without re-running a
model, and keeps dates out of model hands entirely.

This module holds no database access — it goes through ``rec_feedback`` and
``catalog``, both of which live in ``app.data_access``.
"""
from __future__ import annotations

from functools import wraps

from app.agent.tool_registry import ToolError, tool
from app.data_access import catalog, current_user, rec_feedback


def _guard(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except ValueError as exc:
            raise ToolError("catalog_validation", str(exc)) from exc
    return wrapped


def _grade_number(raw) -> int:
    text = str(raw or "").strip()
    if not text:
        return 0
    digits = "".join(ch for ch in text if ch.isdigit())
    if digits:
        return max(1, min(5, int(digits)))
    for key, value in {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5}.items():
        if key in text:
            return value
    return 0


def _profile_inputs(uid: str) -> tuple[str, int]:
    from app.agent.memory import profile as profile_api

    snapshot = profile_api.snapshot(uid)
    return str(snapshot.get("major") or ""), _grade_number(snapshot.get("grade"))


@tool("cert.recommend", risk_level="read",
      description="按本人专业和年级推荐适合报考的证书。 Recommend certifications based on the owner's major and academic year.",
      when_to_use="用户问该考什么证、有什么证书推荐时使用。 Use when the user asks which certificates to take or wants suggestions.",
      when_not_to_use="不做报名或缴费，也不保证考试日期准确。 Do not register or pay, and never assert an unverified exam date.")
@_guard
def recommend_certs(user_id: str, major: str = "", grade: int = 0, limit: int = 3) -> dict:
    uid = current_user()
    if uid is None:
        raise ToolError("identity_required", "需要登录后才能推荐")
    profile_major, profile_grade = _profile_inputs(uid)
    resolved_major = (major or profile_major).strip()
    resolved_grade = grade or profile_grade
    joined = rec_feedback.actioned(uid, "cert", "joined")
    dismissed = set(rec_feedback.actioned(uid, "cert", "dismissed"))
    rec = catalog.recommend_certs(resolved_major, resolved_grade, limit=limit, joined=joined)
    data = rec.as_dict()
    data["now"] = [item for item in data["now"] if item["code"] not in dismissed]
    data["major_used"] = resolved_major
    data["grade_used"] = resolved_grade
    if rec.unresolved_major:
        data["major_groups"] = catalog.major_groups()
    return data


@tool("contest.recommend", risk_level="read",
      description="按本人专业推荐值得参加的竞赛和科研项目。 Recommend competitions based on the owner's major and academic year.",
      when_to_use="用户问有什么比赛可参加或需要赛事推荐时使用。 Use when the user asks which contests to join or wants suggestions.",
      when_not_to_use="不代办报名，也不承诺获奖或保研加分。 Do not register on the user's behalf or promise any outcome.")
@_guard
def recommend_contests(user_id: str, major: str = "", grade: int = 0, limit: int = 3) -> dict:
    uid = current_user()
    if uid is None:
        raise ToolError("identity_required", "需要登录后才能推荐")
    profile_major, profile_grade = _profile_inputs(uid)
    resolved_major = (major or profile_major).strip()
    resolved_grade = grade or profile_grade
    dismissed = rec_feedback.actioned(uid, "contest", "dismissed")
    rec = catalog.recommend_contests(resolved_major, resolved_grade, limit=limit,
                                     dismissed=dismissed)
    data = rec.as_dict()
    data["major_used"] = resolved_major
    data["grade_used"] = resolved_grade
    if rec.unresolved_major:
        data["major_groups"] = catalog.major_groups()
    return data


@tool("catalog.feedback", risk_level="self_write",
      description="记录本人对推荐项的加入或不感兴趣反馈。 Record the owner's join or dismiss feedback on one recommendation.",
      when_to_use="用户明确表示要加入计划或对这个推荐不感兴趣时使用。 Use when the user says they will take it or are not interested.",
      when_not_to_use="不会自动报名任何考试，只记录偏好。 Do not register for anything; this only records a preference.")
@_guard
def feedback(user_id: str, kind: str, code: str, action: str) -> dict:
    uid = current_user()
    if uid is None:
        raise ToolError("identity_required", "需要登录后才能记录反馈")
    rec_feedback.record(uid, kind, code, action)
    return {"ok": True, "kind": kind, "code": code, "action": action}


@tool("catalog.major_groups", risk_level="read",
      description="列出可选的专业大类，供无法识别专业名时手动选择。 List selectable major categories for a manual pick when a major name is unknown.",
      when_to_use="专业名无法自动识别，需要用户从大类中选择时使用。 Use when a major name cannot be resolved automatically.",
      when_not_to_use="专业已能识别时不要打扰用户做选择。 Do not ask the user to pick when the major already resolves.")
@_guard
def major_groups(user_id: str) -> dict:
    return {"groups": catalog.major_groups()}

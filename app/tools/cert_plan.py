"""Certification-goal tools: create a plan, inspect progress, adjust it.

All writes are `self_write`. None of these touch an exam registration system —
"加入目标" here means "start tracking my prep", never "sign me up".
"""
from __future__ import annotations

from datetime import date
from functools import wraps
from typing import Optional

from app.agent.tool_registry import ToolError, tool
from app.data_access import catalog, cert_plan, current_user, user_scope


def _guard(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except ValueError as exc:
            raise ToolError("cert_plan_validation", str(exc)) from exc
    return wrapped


def _require_uid() -> str:
    uid = current_user()
    if uid is None:
        raise ToolError("identity_required", "需要登录后才能管理考证目标")
    return uid


def _cert_by_code(code: str):
    for item in catalog.CERTS:
        if item.code == code:
            return item
    return None


@tool("cert_plan.create", risk_level="self_write",
      description="为本人建立考证目标并生成每日备考计划。 Create a certification goal for the owner and generate a daily study plan.",
      when_to_use="用户说要考某个证、要开始备考、或者要制定备考计划时使用。 Use when the user says they will take a cert or wants a prep plan.",
      when_not_to_use="只是问问推荐哪个证不要用这个，应用 cert.recommend。 Do not use for browsing suggestions; cert.recommend is read-only.")
@_guard
def create(user_id: str, cert_code: str, exam_date: Optional[str] = None,
           level: int = 1, daily_minutes: int = 60,
           subject: str = "") -> dict:
    from app.agent import cert_planner

    uid = _require_uid()
    cert = _cert_by_code(cert_code)
    if cert is None:
        raise ValueError("没有这个证书，请从推荐列表里选")

    parsed_date: Optional[date] = None
    precision = "unknown"
    if exam_date:
        try:
            parsed_date = date.fromisoformat(str(exam_date)[:10])
        except ValueError as exc:
            raise ValueError("考试日期格式需要是 YYYY-MM-DD") from exc
        precision = cert.date_precision
    elif cert.next_exam_date:
        # Use the catalog date only when the catalog itself is confident.
        try:
            parsed_date = date.fromisoformat(cert.next_exam_date[:10])
            precision = cert.date_precision
        except ValueError:
            parsed_date = None

    plan_data = cert_planner.build_plan(
        cert_name=cert.name, subject=subject or cert.name, level=level,
        daily_minutes=daily_minutes, exam_date=parsed_date)

    with user_scope(uid):
        plan = cert_plan.create_plan(
            cert_code=cert.code, cert_name=cert.name, subject=subject,
            exam_date=parsed_date, date_precision=precision,
            level=level, daily_minutes=daily_minutes, official_url=cert.official_url)
        count = cert_plan.replace_tasks(plan["id"], plan_data["tasks"])
        cert_plan.update_plan(plan["id"], {"status": "active"})
    return {
        "plan_id": plan["id"],
        "cert_name": cert.name,
        "exam_date": parsed_date.isoformat() if parsed_date else None,
        "date_precision": precision,
        "stages": plan_data["stages"],
        "task_count": count,
        "official_url": cert.official_url,
    }


@tool("cert_plan.list", risk_level="read",
      description="查看本人所有考证目标的倒计时与进度。 List the owner's certification goals with countdown and progress.",
      when_to_use="用户问考证进度、还剩几天、今天要学什么时使用。 Use when the user asks about progress, days left or today's study.",
      when_not_to_use="不返回备考计划全文，详情用 cert_plan.detail。 Do not return the full schedule; use cert_plan.detail for that.")
@_guard
def list_plans(user_id: str) -> dict:
    uid = _require_uid()
    with user_scope(uid):
        plans = cert_plan.list_plans()
    return {"plans": [
        {"plan_id": p["id"], "cert_name": p["cert_name"], "exam_date": p["exam_date"],
         "days_left": p["days_left"], "progress": p["progress"],
         "task_done": p["task_done"], "task_total": p["task_total"],
         "today_tasks": [t["title"] for t in p["today_tasks"]]}
        for p in plans
    ]}


@tool("cert_plan.detail", risk_level="read",
      description="查看某个考证目标的阶段安排与今日任务。 Show one certification goal's stages and today's tasks.",
      when_to_use="用户问某个证的备考计划、阶段安排或今天做什么时使用。 Use when the user asks about a specific plan's schedule.",
      when_not_to_use="不要用它修改计划，改动请用 cert_plan.adjust。 Do not use to change the plan; use cert_plan.adjust.")
@_guard
def detail(user_id: str, plan_id: int) -> dict:
    uid = _require_uid()
    with user_scope(uid):
        plan = cert_plan.get_plan(plan_id)
        if plan is None:
            raise ToolError("cert_plan_not_found", "考证目标不存在")
        tasks = cert_plan.list_tasks(plan_id)
        progress = cert_plan.plan_progress(plan_id)
    today = date.today().isoformat()
    return {**plan, "progress": progress,
            "today_tasks": [t for t in tasks if t["date"] == today],
            "task_count": len(tasks)}


@tool("cert_plan.adjust", risk_level="self_write",
      description="调整本人备考计划的每日学习时间或考试日期并重新排期。 Adjust one plan's daily minutes or exam date and regenerate its schedule.",
      when_to_use="用户说每天只能学多少、考试提前或推迟、要重排计划时使用。 Use when the user changes available time or the exam date.",
      when_not_to_use="不会修改已完成打卡的记录。 Do not use to alter completed check-ins.")
@_guard
def adjust(user_id: str, plan_id: int, daily_minutes: Optional[int] = None,
           exam_date: Optional[str] = None) -> dict:
    from app.agent import cert_planner

    uid = _require_uid()
    with user_scope(uid):
        plan = cert_plan.get_plan(plan_id)
        if plan is None:
            raise ToolError("cert_plan_not_found", "考证目标不存在")
        patch: dict = {}
        if daily_minutes is not None:
            patch["daily_minutes"] = int(daily_minutes)
        if exam_date:
            patch["exam_date"] = exam_date
        if not patch:
            raise ValueError("没有要调整的内容")
        updated = cert_plan.update_plan(plan_id, patch)
        rebuilt = cert_planner.build_plan(
            cert_name=updated["cert_name"], subject=updated["subject"] or updated["cert_name"],
            level=updated["level"], daily_minutes=updated["daily_minutes"],
            exam_date=date.fromisoformat(updated["exam_date"]) if updated["exam_date"] else None)
        count = cert_plan.replace_tasks(plan_id, rebuilt["tasks"])
    return {"plan_id": plan_id, "task_count": count, "stages": rebuilt["stages"],
            "daily_minutes": updated["daily_minutes"], "exam_date": updated["exam_date"]}


@tool("cert_plan.result", risk_level="self_write",
      description="记录某次证书考试的结果并归档。 Record the outcome of a certification exam.",
      when_to_use="用户说考过了、没过、出分了多少时使用。 Use when the user reports a pass, a fail or a score.",
      when_not_to_use="不会影响他人的档案，也不验证成绩真伪。 Do not claim to verify the score or touch another user's archive.")
@_guard
def record_result(user_id: str, cert_code: str, passed: bool, plan_id: Optional[int] = None,
                  score: str = "", exam_date: Optional[str] = None) -> dict:
    uid = _require_uid()
    with user_scope(uid):
        name = cert_code
        cert = _cert_by_code(cert_code)
        if cert is not None:
            name = cert.name
        return cert_plan.record_result(cert_code=cert_code, cert_name=name, passed=passed,
                                       plan_id=plan_id, exam_date=exam_date, score=score)

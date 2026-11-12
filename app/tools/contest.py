"""Competition tools: join an event, get a prep plan, track tasks and outcomes.

Deliberately excludes anything that touches a registration site. "加入竞赛"
here means "start preparing for it", never "register me".
"""
from __future__ import annotations

from datetime import date
from functools import wraps
from typing import Optional

from app.agent.tool_registry import ToolError, tool
from app.data_access import catalog, contest_project, current_user, user_scope


def _guard(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except ValueError as exc:
            raise ToolError("contest_validation", str(exc)) from exc
    return wrapped


def _uid() -> str:
    uid = current_user()
    if uid is None:
        raise ToolError("identity_required", "需要登录后才能管理竞赛项目")
    return uid


@tool("contest.join", risk_level="self_write",
      description="把某个赛事加入本人项目并生成备赛计划。 Add one competition to the owner's projects and generate a prep plan.",
      when_to_use="用户说想参加某个比赛、要开始备赛时使用。 Use when the user says they will enter a contest or start preparing.",
      when_not_to_use="不会代替用户报名，报名仍需本人到官网完成。 Do not register on their behalf; registration stays on the official site.")
@_guard
def join(user_id: str, contest_code: str, role: str = "", level: int = 1,
         goal: str = "", deadline: Optional[str] = None) -> dict:
    from app.agent import contest_planner

    uid = _uid()
    item = next((c for c in catalog.CONTESTS if c.code == contest_code), None)
    if item is None:
        raise ValueError("没有这个赛事，请从推荐列表里选")
    parsed: Optional[date] = None
    source = "unknown"
    if deadline:
        try:
            parsed = date.fromisoformat(str(deadline)[:10])
        except ValueError as exc:
            raise ValueError("截止日期格式需要是 YYYY-MM-DD") from exc
        source = "convention"
    elif item.next_date and item.date_precision == "confirmed":
        try:
            parsed = date.fromisoformat(item.next_date[:10])
            source = "confirmed"
        except ValueError:
            parsed = None

    plan = contest_planner.build_plan(title=item.name, deadline=parsed, level=level,
                                      role=role, kind="contest")
    with user_scope(uid):
        project = contest_project.create_project(
            title=item.name, kind="contest", contest_code=item.code,
            category=catalog.CONTEST_TAGS.get(item.code, ("general", ""))[0],
            role=role, level=level, goal=goal, deadline=parsed,
            deadline_source=source, official_url=item.official_url)
        count = contest_project.replace_tasks(project["id"], plan["tasks"])
        contest_project.update_project(project["id"], {"plan": plan["stages"]})
    return {"project_id": project["id"], "title": item.name,
            "task_count": count, "stages": plan["stages"],
            "deadline": parsed.isoformat() if parsed else None,
            "deadline_known": plan["deadline_known"],
            "official_url": item.official_url}


@tool("contest.projects", risk_level="read",
      description="查看本人参与的竞赛与科研项目及进度。 List the owner's competitions and research projects with progress.",
      when_to_use="用户问在参加什么比赛、项目进度如何时使用。 Use when the user asks what they are working on or how it is going.",
      when_not_to_use="不返回任务清单，任务用 contest.tasks。 Do not return the task list; use contest.tasks.")
@_guard
def projects(user_id: str) -> dict:
    uid = _uid()
    with user_scope(uid):
        items = contest_project.list_projects()
    return {"projects": [
        {"project_id": p["id"], "title": p["title"], "kind": p["kind"],
         "status": p["status"], "deadline": p["deadline"],
         "days_left": p["days_left"], "progress": p["progress"],
         "task_done": p["task_done"], "task_total": p["task_total"]}
        for p in items]}


@tool("contest.tasks", risk_level="read",
      description="查看某个项目近期的任务与截止时间。 List one project's tasks and their due dates.",
      when_to_use="用户问某个比赛接下来要做什么时使用。 Use when the user asks what to do next for one project.",
      when_not_to_use="不修改任务状态，打卡请用 contest.task_done。 Do not change status; use contest.task_done.")
@_guard
def tasks(user_id: str, project_id: int) -> dict:
    uid = _uid()
    with user_scope(uid):
        if contest_project.get_project(project_id) is None:
            raise ToolError("contest_not_found", "项目不存在")
        items = contest_project.list_tasks(project_id)
    return {"tasks": items, "open_count": sum(1 for t in items if not t["done"])}


@tool("contest.task_done", risk_level="self_write",
      description="把本人项目中的某个任务标记完成或撤销。 Mark one project task done or not done.",
      when_to_use="用户说做完了某项备赛任务时使用。 Use when the user reports finishing a prep task.",
      when_not_to_use="不删除任务，删除请用 contest.task_delete。 Do not delete; use contest.task_delete.")
@_guard
def task_done(user_id: str, task_id: int, done: bool = True) -> dict:
    uid = _uid()
    with user_scope(uid):
        return {"task": contest_project.set_task_done(task_id, done)}


@tool("contest.outcome", risk_level="self_write",
      description="记录竞赛或科研的获奖、论文等成果并归档。 Record an award or paper from a project and archive it.",
      when_to_use="用户说拿奖了、论文录用了、项目结题时使用。 Use when the user reports an award, acceptance or completion.",
      when_not_to_use="不核实奖项真伪，只按用户陈述记录。 Do not verify the award; record it as reported.")
@_guard
def outcome(user_id: str, title: str, award_level: str = "", awarded_on: Optional[str] = None,
            project_id: Optional[int] = None, kind: str = "award") -> dict:
    uid = _uid()
    with user_scope(uid):
        return {"outcome": contest_project.record_outcome(
            title=title, kind=kind, award_level=award_level,
            awarded_on=awarded_on, project_id=project_id)}


@tool("contest.recommend_bucket", risk_level="read",
      description="按专业分四类推荐竞赛并给出理由。 Recommend competitions in four categories with reasons.",
      when_to_use="用户问有什么比赛适合自己时使用。 Use when the user asks which contests suit them.",
      when_not_to_use="不做报名，也不保证获奖。 Do not register or promise any award.")
@_guard
def recommend_bucket(user_id: str, major: str = "", grade: int = 0) -> dict:
    uid = _uid()
    from app.agent.memory import profile as profile_api
    snapshot = profile_api.snapshot(uid)
    resolved_major = (major or str(snapshot.get("major") or "")).strip()
    from app.tools.recommend import _grade_number
    resolved_grade = grade or _grade_number(snapshot.get("grade"))
    data = catalog.recommend_contests_grouped(
        resolved_major, resolved_grade, career_goal=str(snapshot.get("career_goal") or ""))
    return {"buckets": {k: [{"code": i["code"], "name": i["name"], "reason": i["reason"]}
                            for i in v] for k, v in data["buckets"].items()},
            "labels": data["labels"]}

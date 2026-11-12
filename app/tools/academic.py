"""Phase-1 academic tools: courses, timetable, assignments, goals.

Every write here is `self_write` — it touches only the caller's own rows and
never sends anything outward. Outward effects (messaging a teammate, submitting
an assignment) stay out of this module on purpose; those have to go through the
existing confirm card.
"""
from __future__ import annotations

from datetime import datetime, timezone
from functools import wraps
from typing import Optional

from app.agent.tool_registry import ToolError, tool
from app.data_access import NotFound, academic, user_scope


def _scope(user_id: str):
    return user_scope(user_id)


def _guard(fn):
    """Turn validation refusals into typed tool errors, not crashes.

    `NotFound` is included on purpose: a missing or foreign course is a known
    refusal. Letting it escape would be reported as an unknown write outcome.
    `wraps` matters too: the registry derives the JSON Schema from the signature,
    and without `__wrapped__` it would only see ``*args, **kwargs``.
    """
    @wraps(fn)
    def wrapped(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except NotFound as exc:
            raise ToolError("academic_not_found", str(exc)) from exc
        except ValueError as exc:
            raise ToolError("academic_validation", str(exc)) from exc
    return wrapped


# ------------------------------------------------------------------ courses


@tool("course.list", risk_level="read",
      description="列出本人课程清单，可选包含已归档课程。 List all courses owned by this user, including archived ones on request.",
      when_to_use="用户问自己有哪些课或要查看课程列表时使用。 Use when the user asks which courses they take or wants the course list.",
      when_not_to_use="不要用来查询他人课程或修改课程数据。 Do not use to read another user's courses or mutate course data.")
@_guard
def list_courses(user_id: str, include_archived: bool = False) -> dict:
    with _scope(user_id):
        return {"courses": academic.list_courses(include_archived=include_archived)}


@tool("course.add", risk_level="self_write",
      description="为本人新增一门课程，可带学分、教室和教师。 Add a course for the owner, optionally with credits, room and teacher.",
      when_to_use="用户说新建课程或录入本学期课程时使用。 Use when the user wants to create a course or record this semester's courses.",
      when_not_to_use="课表时段需另用 course.add_session 添加。 Do not use for class slots; those need course.add_session.")
@_guard
def add_course(user_id: str, name: str, code: str = "", teacher: str = "", credits: float = 0,
               semester: str = "", classroom: str = "") -> dict:
    with _scope(user_id):
        return {"course": academic.create_course(name=name, code=code, teacher=teacher,
                                                credits=credits, semester=semester,
                                                classroom=classroom)}


@tool("course.add_session", risk_level="self_write",
      description="给本人某门课程增加一个每周上课时段，支持单双周。 Add one weekly class slot to the owner's course, with optional week filtering.",
      when_to_use="用户在录课表、补充上课时间地点时使用。 Use when the user is building a timetable or adding class time and place.",
      when_not_to_use="课程不存在或时段倒置时应拒绝而不是猜测。 Do not guess when the course is missing or the slot runs backwards.")
@_guard
def add_session(user_id: str, course_id: int, weekday: int, start_time: str, end_time: str,
                location: str = "", weeks_mask: str = "") -> dict:
    with _scope(user_id):
        return {"session": academic.add_class_session(
            course_id, weekday=weekday, start_time=start_time, end_time=end_time,
            location=location, weeks_mask=weeks_mask)}


@tool("course.today", risk_level="read",
      description="查看本人今天要上的课，按开始时间排序。 Show the owner's classes for today, ordered by start time.",
      when_to_use="用户问今天有什么课或要出门前确认课时使用。 Use when the user asks about today's classes or checks before leaving.",
      when_not_to_use="查其他日期或修改课表不要用这个工具。 Do not use for other dates or for editing the timetable.")
@_guard
def today_classes(user_id: str, tz_offset_minutes: Optional[int] = None) -> dict:
    with _scope(user_id):
        return academic.today_sessions(tz_offset_minutes=tz_offset_minutes)


# -------------------------------------------------------------- assignments


@tool("assignment.add", risk_level="self_write",
      description="记录一项作业或截止日期，可关联课程并设置提醒提前量。 Record an assignment or deadline, optionally linked to a course with reminders.",
      when_to_use="用户提到新的作业、报告或提交截止时间时使用。 Use when the user mentions a new assignment, report or submission deadline.",
      when_not_to_use="不会代替用户提交作业，只做本地记录。 Do not use to submit work; this only records the item locally.")
@_guard
def add_assignment(user_id: str, title: str, due_at: Optional[str] = None,
                   course_id: Optional[int] = None, kind: str = "homework",
                   description: str = "", difficulty: int = 0) -> dict:
    with _scope(user_id):
        # 用户说了课名但课程表里没有：先把课程建出来，作业才不会变成无主记录。
        if course_id is None and description.startswith("课程："):
            spoken = description[len("课程："):].strip()
            if spoken:
                existing = next((c for c in academic.list_courses(include_archived=True)
                                 if c["name"] == spoken), None)
                if existing is None:
                    existing = academic.create_course(name=spoken)
                course_id = existing["id"]
                description = ""
        return {"assignment": academic.add_assignment(
            title=title, due_at=due_at, course_id=course_id, kind=kind,
            description=description, difficulty=difficulty)}


@tool("assignment.list", risk_level="read",
      description="列出本人作业，可按状态或课程筛选并限制条数。 List the owner's assignments, filtered by status or course and capped by limit.",
      when_to_use="用户想看作业清单或按未完成状态筛选时使用。 Use when the user wants the assignment list or filters by open status.",
      when_not_to_use="不要用来标记完成或删除作业。 Do not use to mark items done or delete them.")
@_guard
def list_assignments(user_id: str, status: Optional[str] = None,
                     course_id: Optional[int] = None, limit: int = 50) -> dict:
    with _scope(user_id):
        return {"assignments": academic.list_assignments(status=status, course_id=course_id,
                                                        limit=limit)}


@tool("assignment.due_soon", risk_level="read",
      description="查看本人临近截止的未完成作业，默认未来 72 小时。 List the owner's open assignments due soon, 72 hours ahead by default.",
      when_to_use="用户问最近有什么要交或做每日规划时使用。 Use when the user asks what is due soon or during daily planning.",
      when_not_to_use="已完成的作业不会返回，也不用于修改状态。 Completed assignments are excluded, and this never changes status.")
@_guard
def assignments_due_soon(user_id: str, within_hours: int = 72) -> dict:
    with _scope(user_id):
        return {"assignments": academic.due_soon(within_hours=within_hours)}


@tool("assignment.set_status", risk_level="self_write",
      description="把本人某项作业标记为待办、进行中、完成或逾期。 Mark one of the owner's assignments as pending, in progress, finished or overdue.",
      when_to_use="用户说某项作业做完了或要开始做时使用。 Use when the user reports finishing an assignment or starting one.",
      when_not_to_use="不会提交作业给任何平台，只更新本地状态。 Do not use to submit work anywhere; it only updates local state.")
@_guard
def set_assignment_status(user_id: str, assignment_id: int, status: str) -> dict:
    with _scope(user_id):
        return {"assignment": academic.set_assignment_status(assignment_id, status)}


# -------------------------------------------------------------------- goals


@tool("goal.add", risk_level="self_write",
      description="新增学期、证书或成长目标，可带指标和截止时间。 Add a semester, cert or growth goal with an optional metric and deadline.",
      when_to_use="用户设定学期目标、考证计划或成长目标时使用。 Use when the user sets a semester target, cert plan or growth goal.",
      when_not_to_use="不要用它记录普通待办或作业。 Do not use for ordinary task items or assignments.")
@_guard
def add_goal(user_id: str, title: str, scope: str = "semester", metric: str = "",
             target_value: float = 0, current_value: float = 0, unit: str = "",
             due_at: Optional[str] = None) -> dict:
    with _scope(user_id):
        return {"goal": academic.create_goal(
            title=title, scope=scope, metric=metric, target_value=target_value,
            current_value=current_value, unit=unit, due_at=due_at)}


@tool("goal.list", risk_level="read",
      description="列出本人目标及当前进度，可按状态或范围筛选。 List the owner's goals with progress, filterable by status or scope.",
      when_to_use="用户问目标进展或要查看全部目标时使用。 Use when the user asks about goal progress or wants all goals.",
      when_not_to_use="不要用来修改目标进度值。 Do not use to change a goal's progress value.")
@_guard
def list_goals(user_id: str, status: Optional[str] = None, scope: Optional[str] = None) -> dict:
    with _scope(user_id):
        return {"goals": academic.list_goals(status=status, scope=scope)}


@tool("goal.update_progress", risk_level="self_write",
      description="更新本人某个目标的当前进度值，达标后自动完成。 Update one goal's current progress value; reaching the target marks it done.",
      when_to_use="用户报告目标有新进展或完成了一个阶段时使用。 Use when the user reports progress or finishes a milestone.",
      when_not_to_use="不要改目标的总量目标值或删除目标。 Do not change the target value or delete the goal.")
@_guard
def update_goal_progress(user_id: str, goal_id: int, current_value: float) -> dict:
    with _scope(user_id):
        return {"goal": academic.update_goal_progress(goal_id, current_value)}


# -------------------------------------------------------------------- today


@tool("workbench.today", risk_level="read",
      description="汇总本人今天的课程、临近截止作业和目标进度。 Summarize the owner's classes today, assignments due soon and goal progress.",
      when_to_use="用户问今天该干什么或要做每日规划时使用。 Use when the user asks what to do today or wants daily planning.",
      when_not_to_use="不会自动创建提醒，需要时再调用 schedule 工具。 Do not create reminders here; call schedule tools when needed.")
@_guard
def today_board(user_id: str, tz_offset_minutes: Optional[int] = None,
                within_hours: int = 72) -> dict:
    with _scope(user_id):
        return academic.today_board(tz_offset_minutes=tz_offset_minutes, within_hours=within_hours)


@tool("assignment.update", risk_level="self_write",
      description="修改本人作业的截止时间、状态、标题或所属课程。 Update one of the owner's assignments: deadline, status, title or course.",
      when_to_use="用户说作业改期、忘记交了要标记、或者要改作业内容时使用。 Use when the user moves a deadline, marks work done, or corrects a title.",
      when_not_to_use="不会新建作业，新作业请用 assignment.add。 Do not use to create an assignment; use assignment.add for that.")
@_guard
def update_assignment(user_id: str, assignment_id: int, due_at: Optional[str] = None,
                      status: Optional[str] = None, title: Optional[str] = None,
                      course_id: Optional[int] = None) -> dict:
    patch: dict = {}
    if due_at is not None:
        patch["due_at"] = due_at
    if status is not None:
        patch["status"] = status
    if title is not None:
        patch["title"] = title
    if course_id is not None:
        patch["course_id"] = course_id
    if not patch:
        raise ToolError("academic_validation", "没有要修改的内容")
    with _scope(user_id):
        return {"assignment": academic.update_assignment(assignment_id, patch)}


@tool("assignment.delete", risk_level="self_write",
      description="删除本人一条作业记录，需要用户明确要求。 Delete one of the owner's assignments after an explicit request.",
      when_to_use="用户明确说某条作业记错了要删掉时使用。 Use only when the user explicitly says an entry should be removed.",
      when_not_to_use="只是完成了不要删除，应改用 assignment.set_status。 Do not delete finished work; mark it done instead.")
@_guard
def delete_assignment(user_id: str, assignment_id: int) -> dict:
    with _scope(user_id):
        removed = academic.delete_assignment(assignment_id)
    if not removed:
        raise ToolError("academic_not_found", "作业不存在")
    return {"ok": True, "deleted": assignment_id}


@tool("assignment.overdue", risk_level="read",
      description="列出本人已过期但未完成的作业。 List the owner's assignments that are past due and still open.",
      when_to_use="用户问有什么拖欠的作业或要做逾期清理时使用。 Use when the user asks what is overdue or wants to catch up.",
      when_not_to_use="已完成的作业不算逾期，不会返回。 Finished work is not overdue and is excluded.")
@_guard
def overdue_assignments(user_id: str) -> dict:
    with _scope(user_id):
        academic.refresh_missed()
        return {"assignments": academic.overdue()}

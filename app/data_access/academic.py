"""Academic workbench state: courses, timetable, assignments, goals.

Scope rule matches the rest of `app.data_access`: every read and write runs
inside a `user_scope()`, and every query carries the owner predicate. No API in
this module will return another user's rows even when ids are known.

Phase 1 covers the backbone the workbench "today" page needs. Later phases add
cert / competition / career tables alongside these, following the same shape.
"""
from __future__ import annotations

import json
from datetime import datetime, time, timedelta, timezone
from typing import Any, Optional

from sqlalchemy import DateTime, Integer, String, Text, delete, select, update
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.data_access import current_user, IdentityRequired, NotFound


def _now():
    return datetime.now(timezone.utc)


def _owner() -> str:
    uid = current_user()
    if uid is None:
        raise IdentityRequired("Academic state requires a user scope")
    return uid


def _session():
    from app.db import SessionLocal
    return SessionLocal()


def _dump(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, default=str)


def _load(raw: Optional[str], fallback: Any) -> Any:
    if not raw:
        return fallback
    try:
        return json.loads(raw)
    except (TypeError, ValueError):
        return fallback


def _clean(value: Any) -> Any:
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc).isoformat()
    return value


# --------------------------------------------------------------------- models


class Course(Base):
    __tablename__ = "academic_courses"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(256), nullable=False)
    code: Mapped[str] = mapped_column(String(64), default="")
    teacher: Mapped[str] = mapped_column(String(128), default="")
    credits: Mapped[float] = mapped_column(Integer, default=0)  # stored as tenths to stay integral
    semester: Mapped[str] = mapped_column(String(64), default="")
    classroom: Mapped[str] = mapped_column(String(128), default="")
    color: Mapped[str] = mapped_column(String(32), default="")
    materials_json: Mapped[str] = mapped_column(Text, default="[]")
    archived: Mapped[bool] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)


class ClassSession(Base):
    """One recurring slot of a course. `weeks_mask` keeps odd/even week rules."""
    __tablename__ = "academic_class_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    course_id: Mapped[int] = mapped_column(Integer, index=True, nullable=False)
    weekday: Mapped[int] = mapped_column(Integer, nullable=False)  # 1=Mon .. 7=Sun
    start_time: Mapped[str] = mapped_column(String(8), nullable=False)  # "08:00"
    end_time: Mapped[str] = mapped_column(String(8), nullable=False)    # "09:40"
    location: Mapped[str] = mapped_column(String(128), default="")
    weeks_mask: Mapped[str] = mapped_column(String(128), default="")  # "" = every week
    note: Mapped[str] = mapped_column(String(256), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class Assignment(Base):
    __tablename__ = "academic_assignments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    course_id: Mapped[Optional[int]] = mapped_column(Integer, index=True, default=None)
    title: Mapped[str] = mapped_column(String(256), nullable=False)
    kind: Mapped[str] = mapped_column(String(32), default="homework")
    description: Mapped[str] = mapped_column(Text, default="")
    due_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), index=True, default=None)
    status: Mapped[str] = mapped_column(String(32), default="todo", index=True)
    submitted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), default=None)
    grade: Mapped[str] = mapped_column(String(32), default="")
    difficulty: Mapped[int] = mapped_column(Integer, default=0)  # 0..5
    source: Mapped[str] = mapped_column(String(32), default="manual")
    remind_offsets_json: Mapped[str] = mapped_column(Text, default="[1440, 120]")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)


class Goal(Base):
    __tablename__ = "academic_goals"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    scope: Mapped[str] = mapped_column(String(32), default="semester")  # semester/cert/growth
    title: Mapped[str] = mapped_column(String(256), nullable=False)
    metric: Mapped[str] = mapped_column(String(64), default="")
    target_value: Mapped[float] = mapped_column(Integer, default=0)
    current_value: Mapped[float] = mapped_column(Integer, default=0)
    unit: Mapped[str] = mapped_column(String(32), default="")
    start_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), default=None)
    due_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), index=True, default=None)
    status: Mapped[str] = mapped_column(String(32), default="active", index=True)
    parent_id: Mapped[Optional[int]] = mapped_column(Integer, default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)


# ------------------------------------------------------------------ serialize


def _row_dict(row, json_fields: tuple[str, ...] = ()) -> dict[str, Any]:
    out = {}
    for column in row.__table__.columns:
        key = column.name
        value = getattr(row, key)
        out[key] = _clean(value)
    for key in json_fields:
        out[key[:-5]] = _load(out.pop(key, None), [])
    return out


def _course(row) -> dict[str, Any]:
    return _row_dict(row, ("materials_json",))


def _assignment(row) -> dict[str, Any]:
    # `_row_dict` already turns `remind_offsets_json` into `remind_offsets`.
    out = _row_dict(row, ("remind_offsets_json",))
    out["remind_offsets"] = out.get("remind_offsets") or []
    return out


def _parse_dt(raw: Any, field: str) -> Optional[datetime]:
    if raw in (None, ""):
        return None
    if isinstance(raw, datetime):
        value = raw
    else:
        text = str(raw).strip().replace("Z", "+00:00")
        try:
            value = datetime.fromisoformat(text)
        except ValueError as exc:
            raise ValueError(f"{field} 不是合法的 ISO 时间") from exc
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _parse_clock(raw: str, field: str) -> str:
    try:
        parsed = time.fromisoformat(str(raw).strip())
    except ValueError as exc:
        raise ValueError(f"{field} 需要 HH:MM 格式") from exc
    return parsed.strftime("%H:%M")


# ------------------------------------------------------------------- courses


def create_course(user_id: str | None = None, *, name: str, code: str = "", teacher: str = "",
                  credits: float = 0, semester: str = "", classroom: str = "",
                  color: str = "") -> dict[str, Any]:
    uid = _owner()
    name = (name or "").strip()
    if not name:
        raise ValueError("课程名不能为空")
    with _session() as session:
        row = Course(user_id=uid, name=name, code=code.strip(), teacher=teacher.strip(),
                     credits=int(round(float(credits or 0) * 10)), semester=semester.strip(),
                     classroom=classroom.strip(), color=color.strip())
        session.add(row)
        session.commit()
        session.refresh(row)
        return _course(row)


def list_courses(*, include_archived: bool = False) -> list[dict[str, Any]]:
    uid = _owner()
    with _session() as session:
        query = select(Course).where(Course.user_id == uid)
        if not include_archived:
            query = query.where(Course.archived == 0)
        rows = session.scalars(query.order_by(Course.name)).all()
        return [_course(row) for row in rows]


def get_course(course_id: int) -> Optional[dict[str, Any]]:
    uid = _owner()
    with _session() as session:
        row = session.scalar(select(Course).where(Course.id == course_id, Course.user_id == uid))
        return _course(row) if row else None


def archive_course(course_id: int) -> bool:
    uid = _owner()
    with _session() as session:
        row = session.scalar(select(Course).where(Course.id == course_id, Course.user_id == uid))
        if row is None:
            return False
        row.archived = 1
        session.commit()
        return True


def add_material(course_id: int, *, kind: str, title: str, url: str = "",
                 local_path: str = "", size: int = 0) -> dict[str, Any]:
    """Register a course material. Phase 1 stores metadata only; text extraction
    for Q&A lands with the RAG work in phase 2."""
    uid = _owner()
    title = (title or "").strip()
    if not title:
        raise ValueError("资料标题不能为空")
    with _session() as session:
        row = session.scalar(select(Course).where(Course.id == course_id, Course.user_id == uid))
        if row is None:
            raise NotFound("课程不存在")
        items = _load(row.materials_json, [])
        item = {"kind": kind or "file", "title": title, "url": url,
                "local_path": local_path, "size": int(size or 0),
                "added_at": _now().isoformat()}
        items.append(item)
        row.materials_json = _dump(items)
        session.commit()
        return item


# ---------------------------------------------------------------- timetable


def add_class_session(course_id: int, *, weekday: int, start_time: str, end_time: str,
                      location: str = "", weeks_mask: str = "", note: str = "") -> dict[str, Any]:
    uid = _owner()
    if not 1 <= int(weekday) <= 7:
        raise ValueError("weekday 需要 1-7（周一到周日）")
    start = _parse_clock(start_time, "start_time")
    end = _parse_clock(end_time, "end_time")
    if end <= start:
        raise ValueError("下课时间需要晚于上课时间")
    with _session() as session:
        course = session.scalar(select(Course).where(Course.id == course_id, Course.user_id == uid))
        if course is None:
            raise NotFound("课程不存在")
        row = ClassSession(user_id=uid, course_id=course_id, weekday=int(weekday),
                           start_time=start, end_time=end, location=location.strip(),
                           weeks_mask=weeks_mask.strip(), note=note.strip())
        session.add(row)
        session.commit()
        session.refresh(row)
        return _row_dict(row)


def week_active(weeks_mask: str, week_no: int | None) -> bool:
    """`weeks_mask` holds comma-separated week numbers; empty means every week."""
    mask = (weeks_mask or "").strip()
    if not mask:
        return True
    if week_no is None:
        return True
    wanted = {part.strip() for part in mask.split(",") if part.strip()}
    return str(int(week_no)) in wanted


def sessions_for_weekday(weekday: int, *, week_no: int | None = None) -> list[dict[str, Any]]:
    """Weekday rows joined with course names, ordered by start time."""
    uid = _owner()
    with _session() as session:
        rows = session.execute(
            select(ClassSession, Course)
            .join(Course, Course.id == ClassSession.course_id)
            .where(ClassSession.user_id == uid, ClassSession.weekday == int(weekday),
                   Course.user_id == uid, Course.archived == 0)
        ).all()
    items = []
    for slot, course in rows:
        if not week_active(slot.weeks_mask, week_no):
            continue
        items.append({**_row_dict(slot), "course_name": course.name,
                      "classroom": slot.location or course.classroom,
                      "color": course.color})
    return sorted(items, key=lambda item: (item["start_time"], item["id"]))


def today_sessions(*, now: datetime | None = None, tz_offset_minutes: int | None = None,
                   week_no: int | None = None) -> dict[str, Any]:
    """Sessions for the local weekday. The caller decides the local offset so the
    server timezone never leaks into a user's timetable."""
    now = now or _now()
    if tz_offset_minutes is None:
        local = now
    else:
        local = now.astimezone(timezone(timedelta(minutes=int(tz_offset_minutes))))
    return {"weekday": local.isoweekday(), "date": local.date().isoformat(),
            "sessions": sessions_for_weekday(local.isoweekday(), week_no=week_no)}


# -------------------------------------------------------------- assignments

OPEN_STATUSES = ("todo", "doing")
VALID_STATUSES = ("todo", "doing", "done", "missed")


def add_assignment(*, title: str, due_at: str | datetime | None = None, course_id: int | None = None,
                   kind: str = "homework", description: str = "", difficulty: int = 0,
                   remind_offsets: Optional[list[int]] = None) -> dict[str, Any]:
    uid = _owner()
    title = (title or "").strip()
    if not title:
        raise ValueError("作业标题不能为空")
    due = _parse_dt(due_at, "due_at")
    if course_id is not None:
        with _session() as session:
            if session.scalar(select(Course).where(Course.id == course_id, Course.user_id == uid)) is None:
                raise NotFound("课程不存在")
    offsets = [1440, 120] if remind_offsets is None else [int(x) for x in remind_offsets]
    if any(value < 0 for value in offsets):
        raise ValueError("提醒提前量不能为负数")
    with _session() as session:
        row = Assignment(user_id=uid, course_id=course_id, title=title, kind=kind or "homework",
                         description=description, due_at=due, difficulty=int(difficulty or 0),
                         remind_offsets_json=_dump(sorted(set(offsets), reverse=True)))
        session.add(row)
        session.commit()
        session.refresh(row)
        return _assignment(row)


def list_assignments(*, status: Optional[str] = None, course_id: Optional[int] = None,
                     due_before: Optional[str | datetime] = None,
                     due_after: Optional[str | datetime] = None,
                     limit: int = 100) -> list[dict[str, Any]]:
    uid = _owner()
    with _session() as session:
        query = select(Assignment).where(Assignment.user_id == uid)
        if status:
            if status not in VALID_STATUSES:
                raise ValueError("不支持的状态")
            query = query.where(Assignment.status == status)
        if course_id is not None:
            query = query.where(Assignment.course_id == course_id)
        before = _parse_dt(due_before, "due_before")
        after = _parse_dt(due_after, "due_after")
        if before is not None:
            query = query.where(Assignment.due_at.is_not(None), Assignment.due_at <= before)
        if after is not None:
            query = query.where(Assignment.due_at >= after)
        rows = session.scalars(query.order_by(Assignment.due_at.is_(None), Assignment.due_at,
                                              Assignment.id).limit(max(1, int(limit)))).all()
        return [_assignment(row) for row in rows]


def due_soon(*, within_hours: int = 72, now: datetime | None = None) -> list[dict[str, Any]]:
    """Open assignments due inside the window, soonest first."""
    now = now or _now()
    horizon = now + timedelta(hours=max(1, int(within_hours)))
    uid = _owner()
    with _session() as session:
        rows = session.scalars(
            select(Assignment).where(
                Assignment.user_id == uid,
                Assignment.status.in_(OPEN_STATUSES),
                Assignment.due_at.is_not(None),
                Assignment.due_at <= horizon,
            ).order_by(Assignment.due_at, Assignment.id)
        ).all()
        return [_assignment(row) for row in rows]


def set_assignment_status(assignment_id: int, status: str) -> dict[str, Any]:
    uid = _owner()
    if status not in VALID_STATUSES:
        raise ValueError("不支持的状态")
    with _session() as session:
        row = session.scalar(select(Assignment).where(Assignment.id == assignment_id,
                                                     Assignment.user_id == uid))
        if row is None:
            raise NotFound("作业不存在")
        row.status = status
        if status == "done":
            row.submitted_at = _now()
        session.commit()
        session.refresh(row)
        return _assignment(row)


def refresh_missed(*, now: datetime | None = None) -> int:
    """Mark overdue open assignments as missed. Idempotent, scoped to the owner."""
    now = now or _now()
    uid = _owner()
    changed = 0
    with _session() as session:
        rows = session.scalars(
            select(Assignment).where(
                Assignment.user_id == uid,
                Assignment.status.in_(OPEN_STATUSES),
                Assignment.due_at.is_not(None),
                Assignment.due_at < now,
            )
        ).all()
        for row in rows:
            row.status = "missed"
            changed += 1
        if changed:
            session.commit()
    return changed


def delete_assignment(assignment_id: int) -> bool:
    uid = _owner()
    with _session() as session:
        row = session.scalar(select(Assignment).where(Assignment.id == assignment_id,
                                                     Assignment.user_id == uid))
        if row is None:
            return False
        session.delete(row)
        session.commit()
        return True


# -------------------------------------------------------------------- goals


def create_goal(*, title: str, scope: str = "semester", metric: str = "",
                target_value: float = 0, current_value: float = 0, unit: str = "",
                due_at: str | datetime | None = None, parent_id: int | None = None) -> dict[str, Any]:
    uid = _owner()
    title = (title or "").strip()
    if not title:
        raise ValueError("目标标题不能为空")
    if scope not in ("semester", "cert", "growth"):
        raise ValueError("scope 需要是 semester/cert/growth")
    due = _parse_dt(due_at, "due_at")
    with _session() as session:
        if parent_id is not None:
            parent = session.scalar(select(Goal).where(Goal.id == parent_id, Goal.user_id == uid))
            if parent is None:
                raise NotFound("父目标不存在")
        row = Goal(user_id=uid, scope=scope, title=title, metric=metric,
                   target_value=int(target_value or 0), current_value=int(current_value or 0),
                   unit=unit, due_at=due, parent_id=parent_id)
        session.add(row)
        session.commit()
        session.refresh(row)
        return _row_dict(row)


def list_goals(*, status: Optional[str] = None, scope: Optional[str] = None) -> list[dict[str, Any]]:
    uid = _owner()
    with _session() as session:
        query = select(Goal).where(Goal.user_id == uid)
        if status:
            query = query.where(Goal.status == status)
        if scope:
            query = query.where(Goal.scope == scope)
        rows = session.scalars(query.order_by(Goal.due_at.is_(None), Goal.due_at, Goal.id)).all()
        return [_row_dict(row) for row in rows]


def update_goal_progress(goal_id: int, current_value: float) -> dict[str, Any]:
    uid = _owner()
    with _session() as session:
        row = session.scalar(select(Goal).where(Goal.id == goal_id, Goal.user_id == uid))
        if row is None:
            raise NotFound("目标不存在")
        row.current_value = int(current_value)
        if row.target_value and row.current_value >= row.target_value:
            row.status = "done"
        session.commit()
        session.refresh(row)
        return _row_dict(row)


def goal_progress() -> list[dict[str, Any]]:
    """Active goals with a 0..1 ratio the workbench can render directly."""
    items = []
    for goal in list_goals(status="active"):
        target = goal.get("target_value") or 0
        current = goal.get("current_value") or 0
        ratio = 0.0 if not target else max(0.0, min(1.0, current / target))
        items.append({**goal, "ratio": round(ratio, 3)})
    return items


# -------------------------------------------------------------------- today


def today_board(*, now: datetime | None = None, tz_offset_minutes: int | None = None,
                week_no: int | None = None, within_hours: int = 72) -> dict[str, Any]:
    """Everything the workbench "today" page renders, in one scoped read."""
    now = now or _now()
    return {
        "generated_at": _clean(now),
        "classes": today_sessions(now=now, tz_offset_minutes=tz_offset_minutes, week_no=week_no),
        "due_soon": due_soon(within_hours=within_hours, now=now),
        "goals": goal_progress(),
    }


# ------------------------------------------------------- timetable: CRUD


def update_course(course_id: int, patch: dict[str, Any]) -> dict[str, Any]:
    """Partial update. Only the fields a student can edit are accepted."""
    allowed = {"name", "code", "teacher", "credits", "semester", "classroom", "color"}
    uid = _owner()
    with _session() as session:
        row = session.scalar(select(Course).where(Course.id == course_id, Course.user_id == uid))
        if row is None:
            raise NotFound("课程不存在")
        for key, value in patch.items():
            if key not in allowed or value is None:
                continue
            if key == "credits":
                row.credits = int(round(float(value) * 10))
            elif key == "name":
                name = str(value).strip()
                if not name:
                    raise ValueError("课程名不能为空")
                row.name = name
            else:
                setattr(row, key, str(value).strip())
        session.commit()
        session.refresh(row)
        return _course(row)


def delete_course(course_id: int) -> bool:
    """Hard delete, cascading the timetable slots. Assignments keep their rows
    but lose the link so a student never loses track of unpaid work."""
    uid = _owner()
    with _session() as session:
        row = session.scalar(select(Course).where(Course.id == course_id, Course.user_id == uid))
        if row is None:
            return False
        session.execute(delete(ClassSession).where(ClassSession.course_id == course_id,
                                                  ClassSession.user_id == uid))
        session.execute(update(Assignment).where(Assignment.course_id == course_id,
                                                 Assignment.user_id == uid).values(course_id=None))
        session.delete(row)
        session.commit()
        return True


def update_class_session(session_id: int, patch: dict[str, Any]) -> dict[str, Any]:
    uid = _owner()
    with _session() as session:
        row = session.scalar(select(ClassSession).where(ClassSession.id == session_id,
                                                       ClassSession.user_id == uid))
        if row is None:
            raise NotFound("上课时段不存在")
        if "weekday" in patch and patch["weekday"] is not None:
            weekday = int(patch["weekday"])
            if not 1 <= weekday <= 7:
                raise ValueError("weekday 需要 1-7（周一到周日）")
            row.weekday = weekday
        if "start_time" in patch and patch["start_time"]:
            row.start_time = _parse_clock(patch["start_time"], "start_time")
        if "end_time" in patch and patch["end_time"]:
            row.end_time = _parse_clock(patch["end_time"], "end_time")
        if row.end_time <= row.start_time:
            raise ValueError("下课时间需要晚于上课时间")
        for key in ("location", "weeks_mask", "note"):
            if key in patch and patch[key] is not None:
                setattr(row, key, str(patch[key]).strip())
        session.commit()
        session.refresh(row)
        return _row_dict(row)


def delete_class_session(session_id: int) -> bool:
    uid = _owner()
    with _session() as session:
        row = session.scalar(select(ClassSession).where(ClassSession.id == session_id,
                                                       ClassSession.user_id == uid))
        if row is None:
            return False
        session.delete(row)
        session.commit()
        return True


def list_sessions(course_id: Optional[int] = None) -> list[dict[str, Any]]:
    uid = _owner()
    with _session() as session:
        query = (select(ClassSession, Course)
                 .join(Course, Course.id == ClassSession.course_id)
                 .where(ClassSession.user_id == uid, Course.user_id == uid))
        if course_id is not None:
            query = query.where(ClassSession.course_id == course_id)
        rows = session.execute(query).all()
    out = []
    for slot, course in rows:
        out.append({**_row_dict(slot), "course_name": course.name,
                    "color": course.color, "classroom": slot.location or course.classroom})
    return sorted(out, key=lambda item: (item["weekday"], item["start_time"], item["id"]))


# --------------------------------------------------------- conflict check


def _to_minutes(hhmm: str) -> int:
    hours, minutes = hhmm.split(":")
    return int(hours) * 60 + int(minutes)


def _weeks_overlap(left: str, right: str) -> bool:
    """Empty mask means every week; otherwise compare the explicit sets."""
    a = {p.strip() for p in (left or "").split(",") if p.strip()}
    b = {p.strip() for p in (right or "").split(",") if p.strip()}
    if not a or not b:
        return True
    return bool(a & b)


def find_conflicts(*, weekday: int, start_time: str, end_time: str, weeks_mask: str = "",
                   exclude_session_id: Optional[int] = None) -> list[dict[str, Any]]:
    """Slots on the same weekday whose time ranges overlap and whose weeks overlap.

    Returns the clashing rows so the caller can show "与 X 冲突" rather than a
    bare boolean.
    """
    uid = _owner()
    start = _to_minutes(_parse_clock(start_time, "start_time"))
    end = _to_minutes(_parse_clock(end_time, "end_time"))
    if end <= start:
        raise ValueError("下课时间需要晚于上课时间")
    conflicts: list[dict[str, Any]] = []
    with _session() as session:
        rows = session.execute(
            select(ClassSession, Course)
            .join(Course, Course.id == ClassSession.course_id)
            .where(ClassSession.user_id == uid, Course.user_id == uid,
                   ClassSession.weekday == int(weekday), Course.archived == 0)
        ).all()
    for slot, course in rows:
        if exclude_session_id is not None and slot.id == exclude_session_id:
            continue
        other_start = _to_minutes(slot.start_time)
        other_end = _to_minutes(slot.end_time)
        if start < other_end and other_start < end and _weeks_overlap(weeks_mask, slot.weeks_mask):
            conflicts.append({**_row_dict(slot), "course_name": course.name})
    return conflicts


# ------------------------------------------------------------- week view


WEEKDAY_LABELS = ("", "周一", "周二", "周三", "周四", "周五", "周六", "周日")


def week_view(*, week_no: Optional[int] = None) -> dict[str, Any]:
    """Seven buckets of slots for the grid, plus the classes spanning each day.

    `week_no` filters by `weeks_mask`; None shows everything (an overview).
    """
    uid = _owner()
    days: dict[int, list[dict[str, Any]]] = {day: [] for day in range(1, 8)}
    for item in list_sessions():
        if not week_active(item["weeks_mask"], week_no):
            continue
        days[item["weekday"]].append(item)
    for day in days:
        days[day].sort(key=lambda s: (s["start_time"], s["id"]))
    busy = [s for items in days.values() for s in items]
    conflicts: list[tuple[int, int]] = []
    for day, items in days.items():
        for i, left in enumerate(items):
            for right in items[i + 1:]:
                if left["start_time"] < right["end_time"] and right["start_time"] < left["end_time"]:
                    conflicts.append((left["id"], right["id"]))
    return {
        "week_no": week_no,
        "days": [{"weekday": day, "label": WEEKDAY_LABELS[day], "sessions": days[day]}
                 for day in range(1, 8)],
        "total_sessions": len(busy),
        "conflicts": conflicts,
    }


def next_class(*, now: Optional[datetime] = None, tz_offset_minutes: Optional[int] = None,
               week_no: Optional[int] = None) -> Optional[dict[str, Any]]:
    """The soonest upcoming slot within the next 7 days, for the "next class" card."""
    now = now or _now()
    offset = 0 if tz_offset_minutes is None else int(tz_offset_minutes)
    local = now.astimezone(timezone(timedelta(minutes=offset)))
    for delta in range(0, 8):
        day = local + timedelta(days=delta)
        weekday = day.isoweekday()
        current_minutes = day.hour * 60 + day.minute
        for slot in sessions_for_weekday(weekday, week_no=week_no):
            if delta == 0 and _to_minutes(slot["start_time"]) <= current_minutes:
                continue
            return {**slot, "days_ahead": delta, "date": day.date().isoformat()}
    return None


def update_assignment(assignment_id: int, patch: dict[str, Any]) -> dict[str, Any]:
    """Partial update of a student's assignment.

    Only user-editable fields are accepted; unknown keys are ignored so a forged
    payload cannot reach `user_id` or timestamps.
    """
    uid = _owner()
    with _session() as session:
        row = session.scalar(select(Assignment).where(Assignment.id == assignment_id,
                                                     Assignment.user_id == uid))
        if row is None:
            raise NotFound("作业不存在")
        if "title" in patch and patch["title"] is not None:
            title = str(patch["title"]).strip()
            if not title:
                raise ValueError("作业标题不能为空")
            row.title = title
        if "due_at" in patch:
            row.due_at = _parse_dt(patch["due_at"], "due_at")
        if "status" in patch and patch["status"]:
            status = str(patch["status"])
            if status not in VALID_STATUSES:
                raise ValueError("不支持的状态")
            row.status = status
            row.submitted_at = _now() if status == "done" else None
        if "course_id" in patch:
            course_id = patch["course_id"]
            if course_id in (None, "", 0):
                row.course_id = None
            else:
                course = session.scalar(select(Course).where(Course.id == int(course_id),
                                                             Course.user_id == uid))
                if course is None:
                    raise NotFound("课程不存在")
                row.course_id = int(course_id)
        if "description" in patch and patch["description"] is not None:
            row.description = str(patch["description"])
        if "difficulty" in patch and patch["difficulty"] is not None:
            row.difficulty = max(0, min(5, int(patch["difficulty"])))
        session.commit()
        session.refresh(row)
        return _assignment(row)


def get_assignment(assignment_id: int) -> Optional[dict[str, Any]]:
    uid = _owner()
    with _session() as session:
        row = session.scalar(select(Assignment).where(Assignment.id == assignment_id,
                                                     Assignment.user_id == uid))
        return _assignment(row) if row else None


def find_assignment_by_title(title: str) -> list[dict[str, Any]]:
    """Used to catch duplicates before creating: same owner, same normalised title."""
    uid = _owner()
    needle = " ".join((title or "").split()).casefold()
    if not needle:
        return []
    with _session() as session:
        rows = session.scalars(
            select(Assignment).where(Assignment.user_id == uid,
                                     Assignment.status.in_(OPEN_STATUSES))
        ).all()
    return [_assignment(row) for row in rows
            if needle in " ".join(row.title.split()).casefold()
            or " ".join(row.title.split()).casefold() in needle]


def overdue() -> list[dict[str, Any]]:
    """Open items past their deadline, oldest first. Used by the list filter."""
    uid = _owner()
    now = _now()
    with _session() as session:
        rows = session.scalars(
            select(Assignment).where(Assignment.user_id == uid,
                                     Assignment.due_at.is_not(None),
                                     Assignment.due_at < now,
                                     Assignment.status.in_(OPEN_STATUSES))
            .order_by(Assignment.due_at)
        ).all()
        return [_assignment(row) for row in rows]

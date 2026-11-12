"""Competition and research projects: participation, tasks, materials, outcomes.

Honesty rule that shapes the schema: ``deadline`` is nullable and paired with
``deadline_source``. A competition whose registration date the organiser has not
published stores NULL, and the UI says so rather than showing a made-up countdown.
"""
from __future__ import annotations

import json
from datetime import date, datetime, timezone
from typing import Any, Iterable, Optional

from sqlalchemy import Date, DateTime, Integer, String, Text, select
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.data_access import current_user, IdentityRequired, NotFound


def _now():
    return datetime.now(timezone.utc)


def _owner() -> str:
    uid = current_user()
    if uid is None:
        raise IdentityRequired("Contest projects require a user scope")
    return uid


def _session():
    from app.db import SessionLocal
    return SessionLocal()


def _dump(v: Any) -> str:
    return json.dumps(v, ensure_ascii=False, default=str)


def _load(raw: Optional[str], fallback: Any) -> Any:
    if not raw:
        return fallback
    try:
        return json.loads(raw)
    except (TypeError, ValueError):
        return fallback


def _date(raw: Any, field: str = "date") -> Optional[date]:
    if not raw:
        return None
    if isinstance(raw, date):
        return raw
    try:
        return date.fromisoformat(str(raw)[:10])
    except ValueError as exc:
        raise ValueError(f"{field} 格式需要是 YYYY-MM-DD") from exc


class ContestProject(Base):
    """One competition or research project the student has joined."""
    __tablename__ = "contest_projects"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    kind: Mapped[str] = mapped_column(String(16), default="contest")   # contest / research
    contest_code: Mapped[str] = mapped_column(String(64), default="")
    title: Mapped[str] = mapped_column(String(256), nullable=False)
    category: Mapped[str] = mapped_column(String(32), default="")
    role: Mapped[str] = mapped_column(String(64), default="")          # 参赛方式/角色
    level: Mapped[int] = mapped_column(Integer, default=1)             # 0-4 个人基础
    goal: Mapped[str] = mapped_column(String(256), default="")
    deadline: Mapped[Optional[date]] = mapped_column(Date, default=None, index=True)
    deadline_source: Mapped[str] = mapped_column(String(32), default="unknown")
    plan_json: Mapped[str] = mapped_column(Text, default="[]")
    team_json: Mapped[str] = mapped_column(Text, default="[]")
    status: Mapped[str] = mapped_column(String(16), default="active", index=True)
    official_url: Mapped[str] = mapped_column(String(512), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now,
                                                 onupdate=_now)


class ProjectTask(Base):
    __tablename__ = "project_tasks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    project_id: Mapped[int] = mapped_column(Integer, index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(256), nullable=False)
    detail: Mapped[str] = mapped_column(Text, default="")
    due_on: Mapped[Optional[date]] = mapped_column(Date, default=None, index=True)
    owner_name: Mapped[str] = mapped_column(String(64), default="")
    stage: Mapped[str] = mapped_column(String(32), default="")
    done: Mapped[int] = mapped_column(Integer, default=0)
    done_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), default=None)


class ProjectMaterial(Base):
    __tablename__ = "project_materials"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    project_id: Mapped[int] = mapped_column(Integer, index=True, nullable=False)
    kind: Mapped[str] = mapped_column(String(24), default="doc")   # doc/link/paper/note
    title: Mapped[str] = mapped_column(String(256), nullable=False)
    url: Mapped[str] = mapped_column(String(512), default="")
    note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class ProjectOutcome(Base):
    """A finished result; also copied into the honour roll."""
    __tablename__ = "project_outcomes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    project_id: Mapped[Optional[int]] = mapped_column(Integer, index=True, default=None)
    title: Mapped[str] = mapped_column(String(256), nullable=False)
    kind: Mapped[str] = mapped_column(String(24), default="award")  # award/paper/project
    award_level: Mapped[str] = mapped_column(String(32), default="")
    awarded_on: Mapped[Optional[date]] = mapped_column(Date, default=None)
    note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


def _project_dict(row: ContestProject) -> dict[str, Any]:
    return {
        "id": row.id,
        "kind": row.kind,
        "contest_code": row.contest_code,
        "title": row.title,
        "category": row.category,
        "role": row.role,
        "level": row.level,
        "goal": row.goal,
        "deadline": row.deadline.isoformat() if row.deadline else None,
        "deadline_source": row.deadline_source,
        "plan": _load(row.plan_json, []),
        "team": _load(row.team_json, []),
        "status": row.status,
        "official_url": row.official_url,
    }


VALID_STATUS = ("active", "submitted", "archived")
VALID_LEVELS = (0, 1, 2, 3, 4)


def create_project(*, title: str, kind: str = "contest", contest_code: str = "",
                   category: str = "", role: str = "", level: int = 1, goal: str = "",
                   deadline: Any = None, deadline_source: str = "unknown",
                   official_url: str = "") -> dict[str, Any]:
    uid = _owner()
    clean = (title or "").strip()
    if not clean:
        raise ValueError("项目名称不能为空")
    if kind not in ("contest", "research"):
        raise ValueError("项目类型需要是 contest 或 research")
    if int(level) not in VALID_LEVELS:
        raise ValueError("基础水平需要 0-4")
    if deadline_source not in ("confirmed", "convention", "unknown"):
        raise ValueError("不支持的日期来源")
    parsed = _date(deadline, "deadline")
    if parsed and deadline_source == "unknown":
        # A real date without a provenance claim is still fine; label it as
        # self-entered so we never imply official confirmation.
        deadline_source = "convention"

    with _session() as session:
        existing = session.scalar(
            select(ContestProject).where(ContestProject.user_id == uid,
                                         ContestProject.contest_code == contest_code,
                                         ContestProject.contest_code != "",
                                         ContestProject.status == "active"))
        if existing is not None:
            raise ValueError("这个赛事已经在你的进行中项目里了")
        row = ContestProject(user_id=uid, kind=kind, contest_code=(contest_code or "").strip(),
                             title=clean[:256], category=(category or "").strip(),
                             role=(role or "").strip(), level=int(level),
                             goal=(goal or "").strip()[:256], deadline=parsed,
                             deadline_source=deadline_source,
                             official_url=(official_url or "").strip()[:512])
        session.add(row)
        session.commit()
        session.refresh(row)
        return _project_dict(row)


def list_projects(*, status: str = "", kind: str = "", today: Optional[date] = None
                  ) -> list[dict[str, Any]]:
    uid = _owner()
    today = today or _now().date()
    with _session() as session:
        query = select(ContestProject).where(ContestProject.user_id == uid)
        if status:
            query = query.where(ContestProject.status == status)
        if kind:
            query = query.where(ContestProject.kind == kind)
        rows = session.scalars(query.order_by(ContestProject.created_at.desc())).all()
        projects = [_project_dict(r) for r in rows]

    out = []
    for project in projects:
        tasks = list_tasks(project["id"])
        total = len(tasks)
        done = sum(1 for t in tasks if t["done"])
        days_left = None
        if project["deadline"]:
            try:
                days_left = (date.fromisoformat(project["deadline"]) - today).days
            except ValueError:
                days_left = None
        out.append({**project, "task_total": total, "task_done": done,
                    "progress": round(done / total, 3) if total else 0.0,
                    "days_left": days_left,
                    "today_tasks": [t for t in tasks
                                    if t["due_on"] == today.isoformat() and not t["done"]]})
    return out


def get_project(project_id: int) -> Optional[dict[str, Any]]:
    uid = _owner()
    with _session() as session:
        row = session.scalar(select(ContestProject).where(ContestProject.id == project_id,
                                                         ContestProject.user_id == uid))
        return _project_dict(row) if row else None


def update_project(project_id: int, patch: dict[str, Any]) -> dict[str, Any]:
    allowed = {"title", "role", "level", "goal", "deadline", "deadline_source",
               "status", "team", "plan", "category"}
    uid = _owner()
    with _session() as session:
        row = session.scalar(select(ContestProject).where(ContestProject.id == project_id,
                                                         ContestProject.user_id == uid))
        if row is None:
            raise NotFound("项目不存在")
        for key, value in patch.items():
            if key not in allowed or value is None:
                continue
            if key == "deadline":
                row.deadline = _date(value, "deadline")
            elif key == "level":
                level = int(value)
                if level not in VALID_LEVELS:
                    raise ValueError("基础水平需要 0-4")
                row.level = level
            elif key == "status":
                if value not in VALID_STATUS:
                    raise ValueError("不支持的状态")
                row.status = value
            elif key == "team":
                row.team_json = _dump(value)
            elif key == "plan":
                row.plan_json = _dump(value)
            elif key == "title":
                clean = str(value).strip()
                if not clean:
                    raise ValueError("项目名称不能为空")
                row.title = clean[:256]
            else:
                setattr(row, key, str(value).strip())
        session.commit()
        session.refresh(row)
        return _project_dict(row)


def delete_project(project_id: int) -> bool:
    uid = _owner()
    with _session() as session:
        row = session.scalar(select(ContestProject).where(ContestProject.id == project_id,
                                                         ContestProject.user_id == uid))
        if row is None:
            return False
        for model in (ProjectTask, ProjectMaterial):
            for child in session.scalars(select(model).where(model.project_id == project_id,
                                                            model.user_id == uid)).all():
                session.delete(child)
        session.delete(row)
        session.commit()
        return True


# -------------------------------------------------------------------- tasks


def _task_dict(row: ProjectTask) -> dict[str, Any]:
    return {"id": row.id, "project_id": row.project_id, "title": row.title,
            "detail": row.detail, "due_on": row.due_on.isoformat() if row.due_on else None,
            "owner_name": row.owner_name, "stage": row.stage, "done": bool(row.done)}


def list_tasks(project_id: int) -> list[dict[str, Any]]:
    uid = _owner()
    with _session() as session:
        rows = session.scalars(
            select(ProjectTask).where(ProjectTask.user_id == uid,
                                      ProjectTask.project_id == project_id)
            .order_by(ProjectTask.due_on.is_(None), ProjectTask.due_on, ProjectTask.id)).all()
        return [_task_dict(r) for r in rows]


def replace_tasks(project_id: int, tasks: Iterable[dict[str, Any]]) -> int:
    uid = _owner()
    with _session() as session:
        project = session.scalar(select(ContestProject).where(ContestProject.id == project_id,
                                                             ContestProject.user_id == uid))
        if project is None:
            raise NotFound("项目不存在")
        for old in session.scalars(select(ProjectTask).where(
                ProjectTask.project_id == project_id, ProjectTask.user_id == uid)).all():
            session.delete(old)
        count = 0
        for item in tasks:
            title = str(item.get("title") or "").strip()
            if not title:
                continue
            session.add(ProjectTask(
                user_id=uid, project_id=project_id, title=title[:256],
                detail=str(item.get("detail") or "")[:2000],
                due_on=_date(item.get("due_on"), "due_on"),
                owner_name=str(item.get("owner_name") or "")[:64],
                stage=str(item.get("stage") or "")[:32]))
            count += 1
        session.commit()
        return count


def set_task_done(task_id: int, done: bool) -> dict[str, Any]:
    uid = _owner()
    with _session() as session:
        row = session.scalar(select(ProjectTask).where(ProjectTask.id == task_id,
                                                       ProjectTask.user_id == uid))
        if row is None:
            raise NotFound("任务不存在")
        row.done = 1 if done else 0
        row.done_at = _now() if done else None
        session.commit()
        session.refresh(row)
        return _task_dict(row)


def add_task(project_id: int, *, title: str, due_on: Any = None, detail: str = "",
             owner_name: str = "", stage: str = "") -> dict[str, Any]:
    uid = _owner()
    clean = (title or "").strip()
    if not clean:
        raise ValueError("任务标题不能为空")
    with _session() as session:
        if session.scalar(select(ContestProject).where(ContestProject.id == project_id,
                                                       ContestProject.user_id == uid)) is None:
            raise NotFound("项目不存在")
        row = ProjectTask(user_id=uid, project_id=project_id, title=clean[:256],
                          detail=(detail or "")[:2000], due_on=_date(due_on, "due_on"),
                          owner_name=(owner_name or "")[:64], stage=(stage or "")[:32])
        session.add(row)
        session.commit()
        session.refresh(row)
        return _task_dict(row)


def delete_task(task_id: int) -> bool:
    uid = _owner()
    with _session() as session:
        row = session.scalar(select(ProjectTask).where(ProjectTask.id == task_id,
                                                       ProjectTask.user_id == uid))
        if row is None:
            return False
        session.delete(row)
        session.commit()
        return True


# ---------------------------------------------------------------- materials


def _material_dict(row: ProjectMaterial) -> dict[str, Any]:
    return {"id": row.id, "project_id": row.project_id, "kind": row.kind,
            "title": row.title, "url": row.url, "note": row.note,
            "created_at": row.created_at.isoformat() if row.created_at else None}


def add_material(project_id: int, *, title: str, kind: str = "doc", url: str = "",
                 note: str = "") -> dict[str, Any]:
    uid = _owner()
    clean = (title or "").strip()
    if not clean:
        raise ValueError("资料标题不能为空")
    with _session() as session:
        if session.scalar(select(ContestProject).where(ContestProject.id == project_id,
                                                       ContestProject.user_id == uid)) is None:
            raise NotFound("项目不存在")
        row = ProjectMaterial(user_id=uid, project_id=project_id, kind=kind,
                              title=clean[:256], url=(url or "")[:512],
                              note=(note or "")[:2000])
        session.add(row)
        session.commit()
        session.refresh(row)
        return _material_dict(row)


def list_materials(project_id: int) -> list[dict[str, Any]]:
    uid = _owner()
    with _session() as session:
        rows = session.scalars(select(ProjectMaterial)
                               .where(ProjectMaterial.user_id == uid,
                                      ProjectMaterial.project_id == project_id)
                               .order_by(ProjectMaterial.id.desc())).all()
        return [_material_dict(r) for r in rows]


def delete_material(material_id: int) -> bool:
    uid = _owner()
    with _session() as session:
        row = session.scalar(select(ProjectMaterial).where(ProjectMaterial.id == material_id,
                                                           ProjectMaterial.user_id == uid))
        if row is None:
            return False
        session.delete(row)
        session.commit()
        return True


# ----------------------------------------------------------------- outcomes


def _outcome_dict(row: ProjectOutcome) -> dict[str, Any]:
    return {"id": row.id, "project_id": row.project_id, "title": row.title,
            "kind": row.kind, "award_level": row.award_level,
            "awarded_on": row.awarded_on.isoformat() if row.awarded_on else None,
            "note": row.note}


def record_outcome(*, title: str, kind: str = "award", award_level: str = "",
                   awarded_on: Any = None, note: str = "",
                   project_id: Optional[int] = None) -> dict[str, Any]:
    """Save a result and, when tied to a project, mark that project submitted."""
    uid = _owner()
    clean = (title or "").strip()
    if not clean:
        raise ValueError("成果名称不能为空")
    with _session() as session:
        row = ProjectOutcome(user_id=uid, project_id=project_id, title=clean[:256],
                             kind=kind, award_level=(award_level or "")[:32],
                             awarded_on=_date(awarded_on, "awarded_on"),
                             note=(note or "")[:2000])
        session.add(row)
        if project_id is not None:
            project = session.scalar(select(ContestProject)
                                     .where(ContestProject.id == project_id,
                                            ContestProject.user_id == uid))
            if project is not None:
                project.status = "submitted"
        session.commit()
        session.refresh(row)
        return _outcome_dict(row)


def list_outcomes(limit: int = 0) -> list[dict[str, Any]]:
    uid = _owner()
    with _session() as session:
        query = (select(ProjectOutcome).where(ProjectOutcome.user_id == uid)
                 .order_by(ProjectOutcome.awarded_on.is_(None),
                           ProjectOutcome.awarded_on.desc(), ProjectOutcome.id.desc()))
        if limit:
            query = query.limit(int(limit))
        return [_outcome_dict(r) for r in session.scalars(query).all()]


def delete_outcome(outcome_id: int) -> bool:
    uid = _owner()
    with _session() as session:
        row = session.scalar(select(ProjectOutcome).where(ProjectOutcome.id == outcome_id,
                                                          ProjectOutcome.user_id == uid))
        if row is None:
            return False
        session.delete(row)
        session.commit()
        return True


def upcoming_tasks(days: int = 30, today: Optional[date] = None) -> list[dict[str, Any]]:
    """Open tasks across all projects inside the window, soonest first."""
    uid = _owner()
    today = today or _now().date()
    horizon = today.fromordinal(today.toordinal() + max(1, int(days)))
    with _session() as session:
        rows = session.scalars(
            select(ProjectTask).where(ProjectTask.user_id == uid, ProjectTask.done == 0,
                                      ProjectTask.due_on.is_not(None),
                                      ProjectTask.due_on <= horizon)
            .order_by(ProjectTask.due_on)).all()
        tasks = [_task_dict(r) for r in rows]
    projects = {p["id"]: p["title"] for p in list_projects()}
    for task in tasks:
        task["project_title"] = projects.get(task["project_id"], "")
    return tasks

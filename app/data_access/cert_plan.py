"""Certification plans: a target exam, its generated study schedule, and results.

Design notes that matter more than the schema:

* An exam date we do not have is stored as NULL with a ``date_precision`` of
  ``unknown``. We never invent a date to make a countdown look good.
* Study tasks are generated but always editable — a plan the student cannot
  adjust is a plan they stop following.
* Every table is owner-scoped like the rest of ``app.data_access``.
"""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone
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
        raise IdentityRequired("Cert plan requires a user scope")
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


class CertPlan(Base):
    """One target exam the student is preparing for."""
    __tablename__ = "cert_plans"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    cert_code: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    cert_name: Mapped[str] = mapped_column(String(256), nullable=False)
    subject: Mapped[str] = mapped_column(String(128), default="")
    exam_date: Mapped[Optional[date]] = mapped_column(Date, default=None)
    date_precision: Mapped[str] = mapped_column(String(16), default="unknown")
    # 0=零基础 1=了解一点 2=有基础 3=较熟 4=接近通过
    level: Mapped[int] = mapped_column(Integer, default=1)
    daily_minutes: Mapped[int] = mapped_column(Integer, default=60)
    plan_json: Mapped[str] = mapped_column(Text, default="[]")
    status: Mapped[str] = mapped_column(String(16), default="active", index=True)
    official_url: Mapped[str] = mapped_column(String(512), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now,
                                                 onupdate=_now)


class StudyTask(Base):
    """A single day's study item inside a plan."""
    __tablename__ = "cert_study_tasks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    plan_id: Mapped[int] = mapped_column(Integer, index=True, nullable=False)
    task_date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(256), nullable=False)
    detail: Mapped[str] = mapped_column(Text, default="")
    minutes: Mapped[int] = mapped_column(Integer, default=30)
    stage: Mapped[str] = mapped_column(String(32), default="")
    done: Mapped[int] = mapped_column(Integer, default=0)
    done_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), default=None)


class CertResult(Base):
    """Exam outcome; feeds the growth archive."""
    __tablename__ = "cert_results"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    plan_id: Mapped[Optional[int]] = mapped_column(Integer, index=True, default=None)
    cert_code: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    cert_name: Mapped[str] = mapped_column(String(256), nullable=False)
    exam_date: Mapped[Optional[date]] = mapped_column(Date, default=None)
    passed: Mapped[int] = mapped_column(Integer, default=0)
    score: Mapped[str] = mapped_column(String(32), default="")
    note: Mapped[str] = mapped_column(Text, default="")
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


def _plan_dict(row: CertPlan) -> dict[str, Any]:
    return {
        "id": row.id,
        "cert_code": row.cert_code,
        "cert_name": row.cert_name,
        "subject": row.subject,
        "exam_date": row.exam_date.isoformat() if row.exam_date else None,
        "date_precision": row.date_precision,
        "level": row.level,
        "daily_minutes": row.daily_minutes,
        "plan": _load(row.plan_json, []),
        "status": row.status,
        "official_url": row.official_url,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


def _task_dict(row: StudyTask) -> dict[str, Any]:
    return {
        "id": row.id,
        "plan_id": row.plan_id,
        "date": row.task_date.isoformat(),
        "title": row.title,
        "detail": row.detail,
        "minutes": row.minutes,
        "stage": row.stage,
        "done": bool(row.done),
        "done_at": row.done_at.isoformat() if row.done_at else None,
    }


# ------------------------------------------------------------------- plans


VALID_LEVELS = (0, 1, 2, 3, 4)


def create_plan(*, cert_code: str, cert_name: str, subject: str = "",
                exam_date: Any = None, date_precision: str = "unknown",
                level: int = 1, daily_minutes: int = 60,
                official_url: str = "") -> dict[str, Any]:
    uid = _owner()
    code = (cert_code or "").strip()
    name = (cert_name or "").strip()
    if not code or not name:
        raise ValueError("证书信息不完整")
    if date_precision not in ("confirmed", "convention", "unknown"):
        raise ValueError("不支持的日期精度")
    level = int(level)
    if level not in VALID_LEVELS:
        raise ValueError("基础水平需要 0-4")
    minutes = int(daily_minutes or 0)
    if not 15 <= minutes <= 480:
        raise ValueError("每日学习时间需要在 15-480 分钟之间")

    parsed_date: Optional[date] = None
    if exam_date:
        if isinstance(exam_date, date):
            parsed_date = exam_date
        else:
            try:
                parsed_date = date.fromisoformat(str(exam_date)[:10])
            except ValueError as exc:
                raise ValueError("考试日期格式不对") from exc

    with _session() as session:
        existing = session.scalar(
            select(CertPlan).where(CertPlan.user_id == uid,
                                   CertPlan.cert_code == code,
                                   CertPlan.status == "active"))
        if existing is not None:
            raise ValueError("这个证书已经在你的考证目标里了")
        row = CertPlan(user_id=uid, cert_code=code, cert_name=name,
                       subject=(subject or "").strip(), exam_date=parsed_date,
                       date_precision=date_precision, level=level,
                       daily_minutes=minutes, official_url=official_url)
        session.add(row)
        session.commit()
        session.refresh(row)
        return _plan_dict(row)


def list_plans(*, status: str = "", today: Optional[date] = None) -> list[dict[str, Any]]:
    """Plans with derived countdown and progress, ready for the card list."""
    uid = _owner()
    today = today or _now().date()
    with _session() as session:
        query = select(CertPlan).where(CertPlan.user_id == uid)
        if status:
            query = query.where(CertPlan.status == status)
        rows = session.scalars(query.order_by(CertPlan.created_at.desc())).all()
        plans = [_plan_dict(row) for row in rows]

    out = []
    for plan in plans:
        tasks = _tasks_for(uid, plan["id"])
        total = len(tasks)
        done = sum(1 for t in tasks if t["done"])
        today_tasks = [t for t in tasks if t["date"] == today.isoformat()]
        days_left = None
        if plan["exam_date"]:
            try:
                days_left = (date.fromisoformat(plan["exam_date"]) - today).days
            except ValueError:
                days_left = None
        out.append({
            **plan,
            "days_left": days_left,
            "task_total": total,
            "task_done": done,
            "progress": round(done / total, 3) if total else 0.0,
            "today_tasks": today_tasks,
        })
    return out


def get_plan(plan_id: int) -> Optional[dict[str, Any]]:
    uid = _owner()
    with _session() as session:
        row = session.scalar(select(CertPlan).where(CertPlan.id == plan_id,
                                                   CertPlan.user_id == uid))
        return _plan_dict(row) if row else None


def update_plan(plan_id: int, patch: dict[str, Any]) -> dict[str, Any]:
    allowed = {"subject", "exam_date", "date_precision", "level", "daily_minutes", "status"}
    uid = _owner()
    with _session() as session:
        row = session.scalar(select(CertPlan).where(CertPlan.id == plan_id,
                                                    CertPlan.user_id == uid))
        if row is None:
            raise NotFound("考证目标不存在")
        for key, value in patch.items():
            if key not in allowed or value is None:
                continue
            if key == "exam_date":
                row.exam_date = date.fromisoformat(str(value)[:10]) if value else None
            elif key == "level":
                level = int(value)
                if level not in VALID_LEVELS:
                    raise ValueError("基础水平需要 0-4")
                row.level = level
            elif key == "daily_minutes":
                minutes = int(value)
                if not 15 <= minutes <= 480:
                    raise ValueError("每日学习时间需要在 15-480 分钟之间")
                row.daily_minutes = minutes
            elif key == "status":
                if value not in ("active", "done", "dropped"):
                    raise ValueError("不支持的状态")
                row.status = value
            else:
                setattr(row, key, str(value))
        session.commit()
        session.refresh(row)
        return _plan_dict(row)


def delete_plan(plan_id: int) -> bool:
    uid = _owner()
    with _session() as session:
        row = session.scalar(select(CertPlan).where(CertPlan.id == plan_id,
                                                    CertPlan.user_id == uid))
        if row is None:
            return False
        for task in session.scalars(select(StudyTask).where(StudyTask.plan_id == plan_id,
                                                           StudyTask.user_id == uid)).all():
            session.delete(task)
        session.delete(row)
        session.commit()
        return True


# ------------------------------------------------------------------- tasks


def _tasks_for(uid: str, plan_id: int) -> list[dict[str, Any]]:
    with _session() as session:
        rows = session.scalars(
            select(StudyTask).where(StudyTask.user_id == uid, StudyTask.plan_id == plan_id)
            .order_by(StudyTask.task_date, StudyTask.id)
        ).all()
        return [_task_dict(row) for row in rows]


def list_tasks(plan_id: int, *, from_date: Optional[date] = None,
               to_date: Optional[date] = None) -> list[dict[str, Any]]:
    uid = _owner()
    with _session() as session:
        query = select(StudyTask).where(StudyTask.user_id == uid,
                                        StudyTask.plan_id == plan_id)
        if from_date is not None:
            query = query.where(StudyTask.task_date >= from_date)
        if to_date is not None:
            query = query.where(StudyTask.task_date <= to_date)
        rows = session.scalars(query.order_by(StudyTask.task_date, StudyTask.id)).all()
        return [_task_dict(row) for row in rows]


def replace_tasks(plan_id: int, tasks: Iterable[dict[str, Any]]) -> int:
    """Replace the whole schedule. Used when the plan is (re)generated."""
    uid = _owner()
    with _session() as session:
        plan = session.scalar(select(CertPlan).where(CertPlan.id == plan_id,
                                                     CertPlan.user_id == uid))
        if plan is None:
            raise NotFound("考证目标不存在")
        for old in session.scalars(select(StudyTask).where(StudyTask.plan_id == plan_id,
                                                          StudyTask.user_id == uid)).all():
            session.delete(old)
        count = 0
        for item in tasks:
            try:
                day = date.fromisoformat(str(item.get("date"))[:10])
            except (TypeError, ValueError):
                continue
            title = str(item.get("title") or "").strip()
            if not title:
                continue
            session.add(StudyTask(
                user_id=uid, plan_id=plan_id, task_date=day, title=title[:256],
                detail=str(item.get("detail") or "")[:2000],
                minutes=max(5, int(item.get("minutes") or 30)),
                stage=str(item.get("stage") or "")[:32]))
            count += 1
        session.commit()
        return count


def set_task_done(task_id: int, done: bool) -> dict[str, Any]:
    uid = _owner()
    with _session() as session:
        row = session.scalar(select(StudyTask).where(StudyTask.id == task_id,
                                                     StudyTask.user_id == uid))
        if row is None:
            raise NotFound("学习任务不存在")
        row.done = 1 if done else 0
        row.done_at = _now() if done else None
        session.commit()
        session.refresh(row)
        return _task_dict(row)


def plan_progress(plan_id: int) -> dict[str, Any]:
    uid = _owner()
    with _session() as session:
        plan = session.scalar(select(CertPlan).where(CertPlan.id == plan_id,
                                                     CertPlan.user_id == uid))
        if plan is None:
            raise NotFound("考证目标不存在")
        tasks = _tasks_for(uid, plan_id)
    total = len(tasks)
    done = sum(1 for t in tasks if t["done"])
    minutes_done = sum(t["minutes"] for t in tasks if t["done"])
    return {"total": total, "done": done, "minutes_done": minutes_done,
            "progress": round(done / total, 3) if total else 0.0}


# ----------------------------------------------------------------- results


def record_result(*, cert_code: str, cert_name: str, passed: bool,
                  plan_id: Optional[int] = None, exam_date: Any = None,
                  score: str = "", note: str = "") -> dict[str, Any]:
    uid = _owner()
    if not (cert_code or "").strip():
        raise ValueError("证书代码不能为空")
    parsed: Optional[date] = None
    if exam_date:
        try:
            parsed = date.fromisoformat(str(exam_date)[:10])
        except ValueError as exc:
            raise ValueError("考试日期格式不对") from exc
    with _session() as session:
        row = CertResult(user_id=uid, plan_id=plan_id, cert_code=cert_code.strip(),
                         cert_name=(cert_name or cert_code).strip(), exam_date=parsed,
                         passed=1 if passed else 0, score=str(score or ""),
                         note=str(note or ""))
        session.add(row)
        if plan_id is not None:
            plan = session.scalar(select(CertPlan).where(CertPlan.id == plan_id,
                                                        CertPlan.user_id == uid))
            if plan is not None:
                plan.status = "done"
        session.commit()
        session.refresh(row)
        return {"id": row.id, "cert_code": row.cert_code, "cert_name": row.cert_name,
                "passed": bool(row.passed), "score": row.score,
                "exam_date": row.exam_date.isoformat() if row.exam_date else None}


def list_results() -> list[dict[str, Any]]:
    uid = _owner()
    with _session() as session:
        rows = session.scalars(
            select(CertResult).where(CertResult.user_id == uid)
            .order_by(CertResult.recorded_at.desc())
        ).all()
        return [{"id": r.id, "cert_code": r.cert_code, "cert_name": r.cert_name,
                 "passed": bool(r.passed), "score": r.score, "note": r.note,
                 "exam_date": r.exam_date.isoformat() if r.exam_date else None,
                 "recorded_at": r.recorded_at.isoformat() if r.recorded_at else None}
                for r in rows]

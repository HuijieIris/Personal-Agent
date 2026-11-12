"""Growth module: skills, habits, diaries and weekly reviews.

Privacy note that shapes this module: diary entries are private journal content.
They are owner-scoped like everything else, they are never included in prompts
for other modules, and ``delete_diary`` removes the row outright rather than
soft-deleting it.
"""
from __future__ import annotations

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
        raise IdentityRequired("Growth data requires a user scope")
    return uid


def _session():
    from app.db import SessionLocal
    return SessionLocal()


def _date(raw: Any, field: str = "date") -> Optional[date]:
    if not raw:
        return None
    if isinstance(raw, date):
        return raw
    try:
        return date.fromisoformat(str(raw)[:10])
    except ValueError as exc:
        raise ValueError(f"{field} 格式需要是 YYYY-MM-DD") from exc


class SkillLevel(Base):
    """Self-reported skill level, feeds career gap analysis."""
    __tablename__ = "growth_skills"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    level: Mapped[int] = mapped_column(Integer, default=0)      # 0-5
    note: Mapped[str] = mapped_column(Text, default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now,
                                                 onupdate=_now)


class Habit(Base):
    __tablename__ = "growth_habits"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    target_per_week: Mapped[int] = mapped_column(Integer, default=7)
    archived: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class HabitCheck(Base):
    __tablename__ = "growth_habit_checks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    habit_id: Mapped[int] = mapped_column(Integer, index=True, nullable=False)
    check_date: Mapped[date] = mapped_column(Date, index=True, nullable=False)


class Diary(Base):
    """Private journal. Never surfaced outside the growth module."""
    __tablename__ = "growth_diaries"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    entry_date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    mood: Mapped[str] = mapped_column(String(16), default="")     # 开心/一般/低落 等
    learned: Mapped[str] = mapped_column(Text, default="")
    problem: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now,
                                                 onupdate=_now)


class GrowthReview(Base):
    """Cached AI review so the page does not regenerate on every visit."""
    __tablename__ = "growth_reviews"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    period: Mapped[str] = mapped_column(String(16), default="week")   # week / month
    start_on: Mapped[date] = mapped_column(Date, nullable=False)
    end_on: Mapped[date] = mapped_column(Date, nullable=False)
    content_json: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


# ------------------------------------------------------------------- skills


def set_skill(name: str, level: int, note: str = "") -> dict[str, Any]:
    uid = _owner()
    clean = (name or "").strip()
    if not clean:
        raise ValueError("技能名称不能为空")
    lv = int(level)
    if not 0 <= lv <= 5:
        raise ValueError("技能等级需要 0-5")
    with _session() as session:
        row = session.scalar(select(SkillLevel).where(SkillLevel.user_id == uid,
                                                     SkillLevel.name == clean))
        if row is None:
            row = SkillLevel(user_id=uid, name=clean, level=lv, note=note or "")
            session.add(row)
        else:
            row.level = lv
            if note is not None:
                row.note = note
        session.commit()
        session.refresh(row)
        return {"id": row.id, "name": row.name, "level": row.level, "note": row.note}


def list_skills() -> list[dict[str, Any]]:
    uid = _owner()
    with _session() as session:
        rows = session.scalars(select(SkillLevel).where(SkillLevel.user_id == uid)
                               .order_by(SkillLevel.name)).all()
        return [{"id": r.id, "name": r.name, "level": r.level, "note": r.note} for r in rows]


def skill_map() -> dict[str, int]:
    return {s["name"]: s["level"] for s in list_skills()}


def delete_skill(skill_id: int) -> bool:
    uid = _owner()
    with _session() as session:
        row = session.scalar(select(SkillLevel).where(SkillLevel.id == skill_id,
                                                     SkillLevel.user_id == uid))
        if row is None:
            return False
        session.delete(row)
        session.commit()
        return True


# ------------------------------------------------------------------- habits


def create_habit(name: str, target_per_week: int = 7) -> dict[str, Any]:
    uid = _owner()
    clean = (name or "").strip()
    if not clean:
        raise ValueError("习惯名称不能为空")
    target = max(1, min(7, int(target_per_week or 7)))
    with _session() as session:
        row = Habit(user_id=uid, name=clean[:64], target_per_week=target)
        session.add(row)
        session.commit()
        session.refresh(row)
        return {"id": row.id, "name": row.name, "target_per_week": row.target_per_week}


def list_habits(*, today: Optional[date] = None, with_streak: bool = True) -> list[dict[str, Any]]:
    uid = _owner()
    today = today or _now().date()
    with _session() as session:
        rows = session.scalars(select(Habit).where(Habit.user_id == uid, Habit.archived == 0)
                               .order_by(Habit.id)).all()
        habits = [{"id": r.id, "name": r.name, "target_per_week": r.target_per_week} for r in rows]
    if not with_streak:
        return habits

    with _session() as session:
        checks = session.scalars(select(HabitCheck).where(HabitCheck.user_id == uid)).all()
    by_habit: dict[int, set[date]] = {}
    for c in checks:
        by_habit.setdefault(c.habit_id, set()).add(c.check_date)

    for habit in habits:
        days = by_habit.get(habit["id"], set())
        habit["checked_today"] = today in days
        habit["week_count"] = sum(1 for d in days if (today - d).days < 7 and d <= today)
        # 连续天数：从今天（或昨天，允许今天还没打卡）往回数
        streak = 0
        cursor = today if today in days else today - timedelta(days=1)
        while cursor in days:
            streak += 1
            cursor -= timedelta(days=1)
        habit["streak"] = streak
    return habits


def check_habit(habit_id: int, day: Any = None, done: bool = True) -> dict[str, Any]:
    uid = _owner()
    target = _date(day) or _now().date()
    with _session() as session:
        habit = session.scalar(select(Habit).where(Habit.id == habit_id, Habit.user_id == uid))
        if habit is None:
            raise NotFound("习惯不存在")
        existing = session.scalar(select(HabitCheck).where(HabitCheck.user_id == uid,
                                                           HabitCheck.habit_id == habit_id,
                                                           HabitCheck.check_date == target))
        if done and existing is None:
            session.add(HabitCheck(user_id=uid, habit_id=habit_id, check_date=target))
        elif not done and existing is not None:
            session.delete(existing)
        session.commit()
    return {"habit_id": habit_id, "date": target.isoformat(), "done": bool(done)}


def delete_habit(habit_id: int) -> bool:
    uid = _owner()
    with _session() as session:
        habit = session.scalar(select(Habit).where(Habit.id == habit_id, Habit.user_id == uid))
        if habit is None:
            return False
        for c in session.scalars(select(HabitCheck).where(HabitCheck.habit_id == habit_id,
                                                          HabitCheck.user_id == uid)).all():
            session.delete(c)
        session.delete(habit)
        session.commit()
        return True


# ------------------------------------------------------------------ diaries


def _diary_dict(row: Diary) -> dict[str, Any]:
    return {"id": row.id, "date": row.entry_date.isoformat(), "mood": row.mood,
            "learned": row.learned, "problem": row.problem}


def add_diary(*, learned: str = "", problem: str = "", mood: str = "",
              entry_date: Any = None) -> dict[str, Any]:
    uid = _owner()
    if not any([(learned or "").strip(), (problem or "").strip()]):
        raise ValueError("至少写一点今天的内容")
    day = _date(entry_date) or _now().date()
    with _session() as session:
        row = Diary(user_id=uid, entry_date=day, mood=(mood or "")[:16],
                    learned=(learned or "")[:4000], problem=(problem or "")[:4000])
        session.add(row)
        session.commit()
        session.refresh(row)
        return _diary_dict(row)


def list_diaries(limit: int = 20) -> list[dict[str, Any]]:
    """Owner-only. Callers must not pass these rows to other modules' prompts."""
    uid = _owner()
    with _session() as session:
        query = (select(Diary).where(Diary.user_id == uid)
                 .order_by(Diary.entry_date.desc(), Diary.id.desc()))
        if limit:
            query = query.limit(int(limit))
        return [_diary_dict(r) for r in session.scalars(query).all()]


def update_diary(diary_id: int, patch: dict[str, Any]) -> dict[str, Any]:
    uid = _owner()
    with _session() as session:
        row = session.scalar(select(Diary).where(Diary.id == diary_id, Diary.user_id == uid))
        if row is None:
            raise NotFound("日记不存在")
        for key, value in patch.items():
            if key == "learned" and value is not None:
                row.learned = str(value)[:4000]
            elif key == "problem" and value is not None:
                row.problem = str(value)[:4000]
            elif key == "mood" and value is not None:
                row.mood = str(value)[:16]
            elif key == "entry_date" and value:
                row.entry_date = _date(value)
        session.commit()
        session.refresh(row)
        return _diary_dict(row)


def delete_diary(diary_id: int) -> bool:
    """Hard delete — a journal entry the user removed must really be gone."""
    uid = _owner()
    with _session() as session:
        row = session.scalar(select(Diary).where(Diary.id == diary_id, Diary.user_id == uid))
        if row is None:
            return False
        session.delete(row)
        session.commit()
        return True


def delete_all_diaries() -> int:
    uid = _owner()
    with _session() as session:
        rows = session.scalars(select(Diary).where(Diary.user_id == uid)).all()
        count = len(rows)
        for row in rows:
            session.delete(row)
        session.commit()
        return count


# ------------------------------------------------------------------ reviews


def _review_dict(row: GrowthReview) -> dict[str, Any]:
    import json
    return {"id": row.id, "period": row.period,
            "start": row.start_on.isoformat(), "end": row.end_on.isoformat(),
            "content": json.loads(row.content_json or "{}"),
            "created_at": row.created_at.isoformat() if row.created_at else None}


def save_review(*, period: str, start_on: Any, end_on: Any, content: dict) -> dict[str, Any]:
    import json
    uid = _owner()
    start = _date(start_on, "start")
    end = _date(end_on, "end")
    if start is None or end is None:
        raise ValueError("复盘时间段不能为空")
    with _session() as session:
        row = GrowthReview(user_id=uid, period=period, start_on=start, end_on=end,
                           content_json=json.dumps(content, ensure_ascii=False))
        session.add(row)
        session.commit()
        session.refresh(row)
        return _review_dict(row)


def latest_review(period: str = "week") -> Optional[dict[str, Any]]:
    uid = _owner()
    with _session() as session:
        row = session.scalar(select(GrowthReview)
                             .where(GrowthReview.user_id == uid, GrowthReview.period == period)
                             .order_by(GrowthReview.created_at.desc()))
        return _review_dict(row) if row else None

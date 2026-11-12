"""Recommendation feedback: the only signal that makes ranking improve.

Lives in ``app.data_access`` because it opens sessions; tool modules must not.
Scope rule matches every other store here: callers run inside ``user_scope``.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Iterable

from sqlalchemy import DateTime, Integer, String, select
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.data_access import current_user, IdentityRequired


def _now():
    return datetime.now(timezone.utc)


class RecFeedback(Base):
    __tablename__ = "rec_feedback"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)     # cert / contest
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    action: Mapped[str] = mapped_column(String(16), nullable=False)   # joined / dismissed
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


VALID_KINDS = ("cert", "contest")
VALID_ACTIONS = ("joined", "dismissed")


def _owner() -> str:
    uid = current_user()
    if uid is None:
        raise IdentityRequired("Recommendation feedback requires a user scope")
    return uid


def _session():
    from app.db import SessionLocal
    return SessionLocal()


def actioned(uid: str, kind: str, action: str) -> list[str]:
    """Codes the user already joined or dismissed. Empty when never recorded."""
    if kind not in VALID_KINDS or action not in VALID_ACTIONS:
        raise ValueError("不支持的反馈类型")
    with _session() as session:
        rows = session.scalars(
            select(RecFeedback.code).where(RecFeedback.user_id == uid,
                                           RecFeedback.kind == kind,
                                           RecFeedback.action == action)
        ).all()
        return list(rows)


def record(uid: str, kind: str, code: str, action: str) -> None:
    """Upsert one (user, kind, code) row; a later decision replaces the earlier."""
    if kind not in VALID_KINDS or action not in VALID_ACTIONS:
        raise ValueError("不支持的反馈类型")
    if not (code or "").strip():
        raise ValueError("推荐项代码不能为空")
    with _session() as session:
        existing = session.scalar(
            select(RecFeedback).where(RecFeedback.user_id == uid,
                                      RecFeedback.kind == kind, RecFeedback.code == code)
        )
        if existing is None:
            session.add(RecFeedback(user_id=uid, kind=kind, code=code, action=action))
        else:
            existing.action = action
        session.commit()


def record_current(kind: str, code: str, action: str) -> None:
    """Scoped convenience wrapper used by tools."""
    record(_owner(), kind, code, action)


def actioned_current(kind: str, action: str) -> list[str]:
    return actioned(_owner(), kind, action)

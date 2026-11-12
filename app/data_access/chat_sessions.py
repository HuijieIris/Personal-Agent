"""Chat session index: one row per conversation the student can return to.

Message bodies stay in LangGraph checkpoints; this table only holds the metadata
the sidebar needs (title, pin state, activity time). Splitting it this way means
the sidebar can list and sort sessions without loading any transcript.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from sqlalchemy import Boolean, DateTime, Integer, String, Text, select
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.data_access import current_user, IdentityRequired, NotFound


def _now():
    return datetime.now(timezone.utc)


def _owner() -> str:
    uid = current_user()
    if uid is None:
        raise IdentityRequired("Chat sessions require a user scope")
    return uid


def _session():
    from app.db import SessionLocal
    return SessionLocal()


class ChatSession(Base):
    __tablename__ = "chat_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    thread_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(128), default="")
    # True once the model (or the fallback) produced a title; avoids re-asking.
    title_generated: Mapped[bool] = mapped_column(Boolean, default=False)
    pinned: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    message_count: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now,
                                                 onupdate=_now, index=True)


def _row_dict(row: ChatSession, *, now: Optional[datetime] = None) -> dict[str, Any]:
    now = now or _now()
    updated = row.updated_at or row.created_at or now
    if updated.tzinfo is None:
        updated = updated.replace(tzinfo=timezone.utc)
    delta = now - updated
    return {
        "id": row.id,
        "thread_id": row.thread_id,
        "title": row.title or "新对话",
        "title_generated": bool(row.title_generated),
        "pinned": bool(row.pinned),
        "message_count": row.message_count,
        "created_at": updated.isoformat(),
        "group": group_for(delta),
        "preview": (row.title or "")[:60],
    }


def group_for(delta: timedelta) -> str:
    """Bucket a session for the sidebar: today / yesterday / week / earlier."""
    if delta < timedelta(days=1):
        return "today"
    if delta < timedelta(days=2):
        return "yesterday"
    if delta < timedelta(days=7):
        return "week"
    return "earlier"


GROUP_LABELS = {"pinned": "置顶", "today": "今天", "yesterday": "昨天",
                "week": "过去 7 天", "earlier": "更早"}


def ensure_session(thread_id: str, *, title: str = "") -> dict[str, Any]:
    """Create the index row for a thread if it does not exist yet."""
    uid = _owner()
    tid = (thread_id or "").strip()
    if not tid:
        raise ValueError("thread_id 不能为空")
    with _session() as session:
        row = session.scalar(select(ChatSession).where(ChatSession.user_id == uid,
                                                       ChatSession.thread_id == tid))
        if row is None:
            row = ChatSession(user_id=uid, thread_id=tid, title=title[:128])
            session.add(row)
            session.commit()
            session.refresh(row)
        return _row_dict(row)


def touch(thread_id: str, *, increment: bool = True) -> Optional[dict[str, Any]]:
    """Bump activity time (and optionally the message count) for a thread."""
    uid = _owner()
    with _session() as session:
        row = session.scalar(select(ChatSession).where(ChatSession.user_id == uid,
                                                       ChatSession.thread_id == thread_id))
        if row is None:
            return None
        row.updated_at = _now()
        if increment:
            row.message_count = int(row.message_count or 0) + 1
        session.commit()
        session.refresh(row)
        return _row_dict(row)


def list_sessions(*, query: str = "", limit: int = 100) -> dict[str, Any]:
    """Grouped list for the sidebar. Pinned sessions float to their own bucket."""
    uid = _owner()
    now = _now()
    with _session() as session:
        stmt = select(ChatSession).where(ChatSession.user_id == uid)
        text = (query or "").strip()
        if text:
            stmt = stmt.where(ChatSession.title.like(f"%{text}%"))
        rows = session.scalars(
            stmt.order_by(ChatSession.pinned.desc(), ChatSession.updated_at.desc())
            .limit(max(1, int(limit)))).all()
        items = [_row_dict(row, now=now) for row in rows]

    groups: dict[str, list[dict[str, Any]]] = {"pinned": [], "today": [],
                                               "yesterday": [], "week": [], "earlier": []}
    for item in items:
        groups["pinned" if item["pinned"] else item["group"]].append(item)
    return {"groups": [{"key": key, "label": GROUP_LABELS[key], "sessions": val}
                       for key, val in groups.items() if val],
            "total": len(items)}


def rename(session_id: int, title: str) -> dict[str, Any]:
    uid = _owner()
    clean = " ".join((title or "").split())
    if not clean:
        raise ValueError("标题不能为空")
    with _session() as session:
        row = session.scalar(select(ChatSession).where(ChatSession.id == session_id,
                                                       ChatSession.user_id == uid))
        if row is None:
            raise NotFound("会话不存在")
        row.title = clean[:128]
        row.title_generated = True      # 手动改过就不再自动覆盖
        session.commit()
        session.refresh(row)
        return _row_dict(row)


def rename_by_thread(thread_id: str, title: str) -> Optional[dict[str, Any]]:
    uid = _owner()
    clean = " ".join((title or "").split())
    if not clean:
        return None
    with _session() as session:
        row = session.scalar(select(ChatSession).where(ChatSession.user_id == uid,
                                                       ChatSession.thread_id == thread_id))
        if row is None:
            return None
        row.title = clean[:128]
        row.title_generated = True
        session.commit()
        session.refresh(row)
        return _row_dict(row)


def set_pinned(session_id: int, pinned: bool) -> dict[str, Any]:
    uid = _owner()
    with _session() as session:
        row = session.scalar(select(ChatSession).where(ChatSession.id == session_id,
                                                       ChatSession.user_id == uid))
        if row is None:
            raise NotFound("会话不存在")
        row.pinned = bool(pinned)
        session.commit()
        session.refresh(row)
        return _row_dict(row)


def delete(session_id: int) -> bool:
    """Remove the index row. The checkpoint is left alone: deleting history must
    not silently drop memory or pending confirmations."""
    uid = _owner()
    with _session() as session:
        row = session.scalar(select(ChatSession).where(ChatSession.id == session_id,
                                                       ChatSession.user_id == uid))
        if row is None:
            return False
        session.delete(row)
        session.commit()
        return True


def get(session_id: int) -> Optional[dict[str, Any]]:
    uid = _owner()
    with _session() as session:
        row = session.scalar(select(ChatSession).where(ChatSession.id == session_id,
                                                       ChatSession.user_id == uid))
        return _row_dict(row) if row else None


def needs_title(thread_id: str) -> bool:
    uid = _owner()
    with _session() as session:
        row = session.scalar(select(ChatSession).where(ChatSession.user_id == uid,
                                                       ChatSession.thread_id == thread_id))
        return row is None or not row.title_generated


# --------------------------------------------------------------- 消息持久化

class ChatMessage(Base):
    """Service-side message log, independent of LangGraph checkpoints.

    Checkpoints hold graph state and can be pruned or reshaped by the agent; a
    student's chat history must survive that, so messages get their own table.
    """
    __tablename__ = "chat_messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    thread_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    role: Mapped[str] = mapped_column(String(16), nullable=False)   # user / assistant
    content: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now,
                                                 index=True)


MAX_MESSAGE_CHARS = 8000


def append_message(thread_id: str, role: str, content: str) -> Optional[dict[str, Any]]:
    """Persist one turn. Returns the row, or None when the thread is unknown."""
    uid = _owner()
    tid = (thread_id or "").strip()
    text = (content or "").strip()
    if not tid or not text:
        return None
    if role not in ("user", "assistant"):
        raise ValueError("role 只能是 user 或 assistant")
    with _session() as session:
        owner = session.scalar(select(ChatSession).where(ChatSession.user_id == uid,
                                                         ChatSession.thread_id == tid))
        if owner is None:
            return None
        row = ChatMessage(user_id=uid, thread_id=tid, role=role,
                          content=text[:MAX_MESSAGE_CHARS])
        session.add(row)
        owner.updated_at = _now()
        session.commit()
        session.refresh(row)
        return {"id": row.id, "thread_id": row.thread_id, "role": row.role,
                "content": row.content,
                "created_at": row.created_at.isoformat() if row.created_at else None}


def list_messages(thread_id: str, limit: int = 200) -> list[dict[str, Any]]:
    uid = _owner()
    with _session() as session:
        rows = session.scalars(
            select(ChatMessage)
            .where(ChatMessage.user_id == uid, ChatMessage.thread_id == thread_id)
            .order_by(ChatMessage.id)
            .limit(max(1, int(limit)))).all()
        return [{"id": r.id, "role": r.role, "content": r.content,
                 "created_at": r.created_at.isoformat() if r.created_at else None}
                for r in rows]


def save_turn(thread_id: str, user_text: str, assistant_text: str) -> int:
    """Save both sides of one turn. Returns how many rows were written."""
    written = 0
    if append_message(thread_id, "user", user_text):
        written += 1
    if append_message(thread_id, "assistant", assistant_text):
        written += 1
    return written

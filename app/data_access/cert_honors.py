"""Certificates the student has already earned — the honour roll.

Two rules drive this module:

* An earned cert is user-reported. We never present it as officially verified,
  so ``verified`` stays 0 unless a school or exam body confirms it out of band.
* Earned certs feed the recommender's exclusion list, otherwise we keep telling
  a student to take something they already passed.
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any, Optional

from sqlalchemy import Date, DateTime, Integer, String, Text, select
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.data_access import current_user, IdentityRequired, NotFound


def _now():
    return datetime.now(timezone.utc)


def _owner() -> str:
    uid = current_user()
    if uid is None:
        raise IdentityRequired("Cert honours require a user scope")
    return uid


def _session():
    from app.db import SessionLocal
    return SessionLocal()


class CertHonor(Base):
    __tablename__ = "cert_honors"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    cert_code: Mapped[str] = mapped_column(String(64), index=True, default="")
    name: Mapped[str] = mapped_column(String(256), nullable=False)
    issuer: Mapped[str] = mapped_column(String(128), default="")
    earned_on: Mapped[Optional[date]] = mapped_column(Date, default=None, index=True)
    score: Mapped[str] = mapped_column(String(32), default="")
    image_path: Mapped[str] = mapped_column(String(512), default="")
    note: Mapped[str] = mapped_column(Text, default="")
    # 0 = 用户自填，未经官方核验。永远不要把它说成"官方认证"。
    verified: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


def _row_dict(row: CertHonor) -> dict[str, Any]:
    return {
        "id": row.id,
        "cert_code": row.cert_code,
        "name": row.name,
        "issuer": row.issuer,
        "earned_on": row.earned_on.isoformat() if row.earned_on else None,
        "score": row.score,
        "image_path": row.image_path,
        "note": row.note,
        "verified": bool(row.verified),
    }


def _parse_date(raw: Any) -> Optional[date]:
    if not raw:
        return None
    if isinstance(raw, date):
        return raw
    try:
        return date.fromisoformat(str(raw)[:10])
    except ValueError as exc:
        raise ValueError("日期格式需要是 YYYY-MM-DD") from exc


def add(*, name: str, cert_code: str = "", issuer: str = "", earned_on: Any = None,
        score: str = "", image_path: str = "", note: str = "") -> dict[str, Any]:
    uid = _owner()
    clean = (name or "").strip()
    if not clean:
        raise ValueError("证书名称不能为空")
    with _session() as session:
        row = CertHonor(user_id=uid, cert_code=(cert_code or "").strip(),
                        name=clean[:256], issuer=(issuer or "").strip()[:128],
                        earned_on=_parse_date(earned_on), score=(score or "").strip()[:32],
                        image_path=(image_path or "").strip()[:512],
                        note=(note or "").strip()[:2000])
        session.add(row)
        session.commit()
        session.refresh(row)
        return _row_dict(row)


def list_all(*, limit: int = 0) -> list[dict[str, Any]]:
    """Newest first; ``limit`` 0 means everything."""
    uid = _owner()
    with _session() as session:
        query = (select(CertHonor).where(CertHonor.user_id == uid)
                 .order_by(CertHonor.earned_on.is_(None), CertHonor.earned_on.desc(),
                           CertHonor.id.desc()))
        if limit:
            query = query.limit(int(limit))
        return [_row_dict(row) for row in session.scalars(query).all()]


def update(honor_id: int, patch: dict[str, Any]) -> dict[str, Any]:
    allowed = {"name", "issuer", "earned_on", "score", "image_path", "note", "cert_code"}
    uid = _owner()
    with _session() as session:
        row = session.scalar(select(CertHonor).where(CertHonor.id == honor_id,
                                                     CertHonor.user_id == uid))
        if row is None:
            raise NotFound("证书记录不存在")
        for key, value in patch.items():
            if key not in allowed or value is None:
                continue
            if key == "earned_on":
                row.earned_on = _parse_date(value)
            elif key == "name":
                clean = str(value).strip()
                if not clean:
                    raise ValueError("证书名称不能为空")
                row.name = clean[:256]
            else:
                setattr(row, key, str(value).strip())
        session.commit()
        session.refresh(row)
        return _row_dict(row)


def delete(honor_id: int) -> bool:
    uid = _owner()
    with _session() as session:
        row = session.scalar(select(CertHonor).where(CertHonor.id == honor_id,
                                                     CertHonor.user_id == uid))
        if row is None:
            return False
        session.delete(row)
        session.commit()
        return True


def earned_codes() -> list[str]:
    """Catalog codes already earned — the recommender's exclusion list.

    Students type a name, not an internal code, so we match by name too:
    "计算机二级" and "全国计算机等级考试二级" both resolve to ``ncre2``.
    """
    from app.data_access import catalog

    uid = _owner()
    with _session() as session:
        rows = session.execute(
            select(CertHonor.cert_code, CertHonor.name)
            .where(CertHonor.user_id == uid)).all()
    codes: set[str] = set()
    for code, name in rows:
        if code:
            codes.add(code)
            continue
        resolved = _match_catalog_code(name)
        if resolved:
            codes.add(resolved)
    return sorted(codes)


def _match_catalog_code(name: str) -> str:
    """Best-effort name → catalog code. Empty when nothing matches confidently."""
    from app.data_access import catalog

    text = " ".join((name or "").split()).casefold()
    if not text:
        return ""
    # Exact name first, then containment either way.
    for item in catalog.CERTS:
        if text == item.name.casefold():
            return item.code
    # Common short forms students actually type.
    aliases = {
        "计算机二级": "ncre2", "计算机等级考试二级": "ncre2",
        "四级": "cet4", "英语四级": "cet4", "cet4": "cet4",
        "六级": "cet6", "英语六级": "cet6", "cet6": "cet6",
        "普通话": "putonghua",
        "教资": "ntce", "教师资格证": "ntce",
        "初级会计": "kuaiji_初级", "初级会计师": "kuaiji_初级",
        "审计师": "shenji_初级", "初级审计师": "shenji_初级",
        "经济师": "jingji_初级", "初级经济师": "jingji_初级",
        "税法": "shuiwu", "注会": "cpa", "cpa": "cpa",
        "软考": "ruankao", "法考": "fakao", "银行从业": "yinhang",
    }
    for alias, code in aliases.items():
        if alias in text:
            return code

    best, best_len = "", 0
    for item in catalog.CERTS:
        lowered = item.name.casefold()
        # Strip the bracketed suffix for a looser but still safe match.
        base = lowered.split("（")[0].split("(")[0].strip()
        for token in (lowered, base):
            if token and (token in text or text in token) and len(token) > best_len:
                best, best_len = item.code, len(token)
    return best

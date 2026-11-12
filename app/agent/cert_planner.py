"""Build a study schedule for a certification goal.

Split of responsibility, deliberately:

* The **model** proposes stage names and study items — that is judgement work.
* The **code** owns dates, counts and budgets — those must be arithmetic, not
  vibes. A model that returns 200 days of tasks for a 30-day plan gets clamped.

When no exam date is known we cannot build a countdown, so we produce a 4-week
rolling plan and say so, rather than inventing a deadline.
"""
from __future__ import annotations

import json
import logging
from datetime import date, timedelta
from typing import Any, Optional

logger = logging.getLogger(__name__)

# Stage templates by how much runway is left. Keys are (min_days, max_days).
_STAGES_COMPRESSED = (("冲刺", 1.0),)
_STAGES_SHORT = (("基础", 0.5), ("冲刺", 0.5))
_STAGES_NORMAL = (("基础", 0.4), ("强化", 0.35), ("冲刺", 0.25))
_STAGES_LONG = (("基础", 0.35), ("强化", 0.3), ("刷题", 0.2), ("冲刺", 0.15))

LEVEL_LABEL = {0: "零基础", 1: "了解一点", 2: "有基础", 3: "比较熟悉", 4: "接近通过"}

_ROLLING_WEEKS = 4


def _stages_for(days: int, level: int) -> tuple[tuple[str, float], ...]:
    if days <= 7:
        return _STAGES_COMPRESSED
    if days <= 21:
        return _STAGES_SHORT
    if days <= 60:
        # A stronger starting point compresses the basics.
        return _STAGES_SHORT if level >= 3 else _STAGES_NORMAL
    return _STAGES_LONG


def _stage_windows(start: date, end: date, stages: tuple[tuple[str, float], ...]
                   ) -> list[tuple[str, date, date]]:
    total = (end - start).days + 1
    if total <= 0:
        return []
    windows: list[tuple[str, date, date]] = []
    cursor = start
    for index, (name, weight) in enumerate(stages):
        if index == len(stages) - 1:
            stop = end
        else:
            span = max(1, int(round(total * weight)))
            stop = min(end, cursor + timedelta(days=span - 1))
        windows.append((name, cursor, stop))
        cursor = stop + timedelta(days=1)
        if cursor > end:
            break
    return windows


def _study_days(start: date, end: date) -> list[date]:
    """Every day in range; the plan says so and the student can skip days."""
    day = start
    out: list[date] = []
    while day <= end:
        out.append(day)
        day += timedelta(days=1)
    return out


def _fallback_items(cert_name: str, stage: str) -> list[str]:
    """Deterministic study items when the model is unavailable."""
    base = {
        "基础": [f"{cert_name} 知识点通读", "整理错题本", "记忆核心概念"],
        "强化": [f"{cert_name} 章节练习", "错题重做", "归纳解题套路"],
        "刷题": ["专项刷题", "限时套卷", "复盘失分点"],
        "冲刺": ["模拟考试", "翻看错题", "背重点"],
    }
    return base.get(stage, ["复习"])


def _model_items(cert_name: str, subject: str, stage: str, level: int,
                 days_in_stage: int) -> Optional[list[str]]:
    """Ask the model for concrete study items for one stage."""
    from app.gateway import llm_gateway

    system = (
        "Propose concrete study items for one stage of exam preparation. "
        "Return JSON: {\"items\": [\"...\", ...]} with 4-8 short items in the user's "
        "language (Chinese unless the input is English). Each item must be something a "
        "student can do in 20-120 minutes. Do not include dates, counts or promises. "
        "Do not invent exam dates or pass rates."
    )
    payload = {"cert": cert_name, "subject": subject, "stage": stage,
               "level": LEVEL_LABEL.get(level, "了解一点"), "days": days_in_stage}
    try:
        raw = llm_gateway.chat_json(system, json.dumps(payload, ensure_ascii=False),
                                    task="tool_selection", fallback={},
                                    timeout=15, max_tokens=400)
    except Exception:
        logger.warning("cert_planner_model_failed")
        return None
    if not isinstance(raw, dict) or raw.get("_parse"):
        return None
    items = raw.get("items")
    if not isinstance(items, list):
        return None
    cleaned = [str(x).strip()[:120] for x in items if str(x).strip()]
    return cleaned[:8] or None


def build_plan(*, cert_name: str, subject: str = "", level: int = 1,
               daily_minutes: int = 60, exam_date: Optional[date] = None,
               start: Optional[date] = None) -> dict[str, Any]:
    """Return ``{"stages": [...], "tasks": [...]}``.

    ``date_precision`` in the result tells the caller whether a real deadline
    drove the schedule or we fell back to a rolling window.
    """
    start = start or date.today()
    minutes = max(15, min(480, int(daily_minutes or 60)))
    level = max(0, min(4, int(level or 0)))

    if exam_date is None:
        end = start + timedelta(days=_ROLLING_WEEKS * 7 - 1)
        precision = "unknown"
        stages = _STAGES_SHORT
    else:
        if exam_date < start:
            raise ValueError("考试日期已经过去了")
        end = exam_date
        precision = "known"
        stages = _stages_for((end - start).days + 1, level)

    windows = _stage_windows(start, end, stages)
    days = _study_days(start, end)

    tasks: list[dict[str, Any]] = []
    stage_summary: list[dict[str, Any]] = []
    for stage_name, stage_start, stage_stop in windows:
        stage_days = (stage_stop - stage_start).days + 1
        items = (_model_items(cert_name, subject, stage_name, level, stage_days)
                 or _fallback_items(cert_name, stage_name))
        stage_summary.append({
            "name": stage_name,
            "start": stage_start.isoformat(),
            "end": stage_stop.isoformat(),
            "days": stage_days,
            "items": items,
        })
        in_window = [d for d in days if stage_start <= d <= stage_stop]
        for index, day in enumerate(in_window):
            # Rotate through the stage's items so a week is not ten identical rows.
            title = items[index % len(items)]
            tasks.append({
                "date": day.isoformat(),
                "title": title,
                "detail": f"{stage_name}阶段 · {cert_name}",
                "minutes": minutes,
                "stage": stage_name,
            })

    return {"stages": stage_summary, "tasks": tasks, "date_precision": precision,
            "exam_date": exam_date.isoformat() if exam_date else None,
            "total_days": len(days), "daily_minutes": minutes}

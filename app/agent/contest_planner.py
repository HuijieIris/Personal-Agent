"""Build a preparation plan for a competition or research project.

Same split as the cert planner: the model proposes task wording, the code owns
dates and counts. When the organiser has not published a deadline we plan a
fixed 3-week runway and label it as a default rather than inventing a date.
"""
from __future__ import annotations

import json
import logging
from datetime import date, timedelta
from typing import Any, Optional

logger = logging.getLogger(__name__)

DEFAULT_RUNWAY_DAYS = 21

# 备赛阶段模板（比例之和为 1）。
_STAGES = (("选题与调研", 0.2), ("方案与分工", 0.2), ("制作与迭代", 0.4), ("打磨与提交", 0.2))
_STAGES_SHORT = (("快速选题", 0.3), ("产出与提交", 0.7))

LEVEL_LABEL = {0: "零基础", 1: "了解一点", 2: "有基础", 3: "比较熟悉", 4: "有经验"}

_FALLBACK = {
    "选题与调研": ["确定选题方向", "查往届获奖作品", "梳理评分标准"],
    "方案与分工": ["写方案初稿", "确定团队分工", "列出里程碑"],
    "制作与迭代": ["完成核心功能/主体内容", "找同学试用并收集反馈", "按反馈迭代"],
    "打磨与提交": ["补全材料", "模拟答辩/试讲", "提交并留档"],
    "快速选题": ["确定选题", "分工到人"],
    "产出与提交": ["完成主体产出", "整理提交材料"],
}


def _windows(start: date, end: date, stages) -> list[tuple[str, date, date]]:
    total = (end - start).days + 1
    if total <= 0:
        return []
    out, cursor = [], start
    for i, (name, weight) in enumerate(stages):
        stop = end if i == len(stages) - 1 else min(end, cursor + timedelta(days=max(1, int(round(total * weight))) - 1))
        out.append((name, cursor, stop))
        cursor = stop + timedelta(days=1)
        if cursor > end:
            break
    return out


def _model_items(title: str, stage: str, level: int, days: int,
                 kind: str) -> Optional[list[str]]:
    from app.gateway import llm_gateway

    system = (
        "Propose concrete preparation tasks for one stage of a student "
        f"{'research project' if kind == 'research' else 'competition entry'}. "
        "Return JSON {\"items\": [...]} with 3-6 short actionable items in Chinese. "
        "Each item should be doable in 1-3 hours. Do not include dates, scores, "
        "registration rules, or claims about the organisers."
    )
    payload = {"title": title, "stage": stage, "days": days,
               "level": LEVEL_LABEL.get(level, "了解一点")}
    try:
        raw = llm_gateway.chat_json(system, json.dumps(payload, ensure_ascii=False),
                                    task="tool_selection", fallback={},
                                    timeout=15, max_tokens=350)
    except Exception:
        logger.warning("contest_planner_model_failed")
        return None
    if not isinstance(raw, dict) or raw.get("_parse"):
        return None
    items = raw.get("items")
    if not isinstance(items, list):
        return None
    cleaned = [str(x).strip()[:100] for x in items if str(x).strip()]
    return cleaned[:6] or None


def build_plan(*, title: str, deadline: Optional[date] = None, level: int = 1,
               role: str = "", kind: str = "contest", start: Optional[date] = None
               ) -> dict[str, Any]:
    """Return ``{"stages", "tasks", "deadline_known"}``.

    ``deadline_known`` False means the runway is our default, and the UI must not
    present it as the organiser's date.
    """
    start = start or date.today()
    level = max(0, min(4, int(level or 0)))
    known = deadline is not None
    if deadline is None:
        end = start + timedelta(days=DEFAULT_RUNWAY_DAYS - 1)
    else:
        if deadline < start:
            raise ValueError("截止日期已经过去了")
        end = deadline

    stages = _STAGES_SHORT if (end - start).days + 1 <= 10 else _STAGES
    windows = _windows(start, end, stages)
    tasks: list[dict[str, Any]] = []
    summary: list[dict[str, Any]] = []

    for name, s_start, s_stop in windows:
        days = (s_stop - s_start).days + 1
        items = _model_items(title, name, level, days, kind) or _FALLBACK.get(name, ["推进任务"])
        summary.append({"name": name, "start": s_start.isoformat(),
                        "end": s_stop.isoformat(), "days": days, "items": items})
        span = [s_start + timedelta(days=i) for i in range(days)]
        # 每个阶段拆成 2-3 个检查点，而不是每天一条，竞赛任务没有那么大密度。
        checkpoints = 2 if days <= 7 else 3
        step = max(1, len(span) // checkpoints)
        for idx, day in enumerate(span[::step][:checkpoints]):
            tasks.append({
                "title": items[idx % len(items)],
                "detail": f"{name}阶段 · {title}",
                "due_on": day.isoformat(),
                "stage": name,
                "owner_name": role or "",
            })

    return {"stages": summary, "tasks": tasks, "deadline_known": known,
            "deadline": deadline.isoformat() if deadline else None,
            "start": start.isoformat(), "end": end.isoformat()}

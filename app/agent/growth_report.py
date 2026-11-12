"""Aggregate real cross-module data into a growth dashboard and AI review.

Every number here comes from an existing table. Nothing is estimated: if a
module has no rows, the metric is absent rather than filled with a plausible
figure.
"""
from __future__ import annotations

import json
import logging
from datetime import date, timedelta
from typing import Any, Optional

logger = logging.getLogger(__name__)


def _count_week(items: list[dict], field: str, start: date, end: date) -> int:
    n = 0
    for item in items:
        raw = item.get(field)
        if not raw:
            continue
        try:
            day = date.fromisoformat(str(raw)[:10])
        except ValueError:
            continue
        if start <= day <= end:
            n += 1
    return n


def dashboard(*, today: Optional[date] = None) -> dict[str, Any]:
    """Real metrics for the growth board. Owner scope must already be active."""
    from app.data_access import (academic, cert_honors, cert_plan, contest_project,
                                 growth)

    today = today or date.today()
    week_start = today - timedelta(days=today.weekday())

    goals = academic.goal_progress()
    cert_plans = cert_plan.list_plans()
    projects = contest_project.list_projects()
    habits = growth.list_habits(today=today)
    outcomes = contest_project.list_outcomes(limit=10)
    honors = cert_honors.list_all(limit=10)
    diaries = growth.list_diaries(limit=60)

    # 学习时长：来自已完成的学习任务（考证 + 竞赛），只算本周
    cert_tasks = []
    for plan in cert_plans:
        cert_tasks.extend(cert_plan.list_tasks(plan["id"]))
    study_minutes = sum(t["minutes"] for t in cert_tasks
                        if t["done"] and _count_week([{"d": t.get("done_at")}], "d",
                                                     week_start, today))
    # 打卡驱动的习惯完成数
    habit_done_week = sum(h["week_count"] for h in habits)
    habit_total_week = sum(h["target_per_week"] for h in habits)

    done_goals = sum(1 for g in goals if g.get("ratio", 0) >= 1)
    active_projects = [p for p in projects if p["status"] == "active"]
    upcoming = contest_project.upcoming_tasks(days=14, today=today)

    return {
        "today": today.isoformat(),
        "week_start": week_start.isoformat(),
        "goals": {"total": len(goals), "done": done_goals,
                  "avg_ratio": round(sum(g.get("ratio", 0) for g in goals) / len(goals), 3)
                  if goals else 0.0},
        "study_minutes_week": study_minutes,
        "habits": {"total": len(habits),
                   "checked_week": habit_done_week,
                   "target_week": habit_total_week,
                   "best_streak": max([h["streak"] for h in habits], default=0),
                   "items": habits},
        "cert": {"plans": len(cert_plans),
                 "tasks_done": sum(p["task_done"] for p in cert_plans),
                 "tasks_total": sum(p["task_total"] for p in cert_plans)},
        "contest": {"projects": len(projects), "active": len(active_projects),
                    "outcomes": len(outcomes)},
        "diaries_week": _count_week(diaries, "date", week_start, today),
        "upcoming_tasks": upcoming[:5],
        "recent": _recent_entries(honors, outcomes, projects),
    }


def _recent_entries(honors, outcomes, projects) -> list[dict[str, Any]]:
    """Merged timeline of confirmed records, newest first."""
    items: list[dict[str, Any]] = []
    for h in honors:
        items.append({"kind": "证书", "title": h["name"],
                      "on": h.get("earned_on"), "detail": h.get("score") or ""})
    for o in outcomes:
        items.append({"kind": "成果", "title": o["title"],
                      "on": o.get("awarded_on"), "detail": o.get("award_level") or ""})
    for p in projects:
        if p["status"] == "submitted":
            items.append({"kind": "项目", "title": p["title"],
                          "on": p.get("deadline"), "detail": "已提交"})
    items = [i for i in items if i["on"]]
    items.sort(key=lambda x: x["on"], reverse=True)
    return items[:10]


_FIELD_WORDS = ("目标总数为", "学习时长为", "认证计划为", "竞赛项目为", "habit_checked",
                "goals", "study_minutes", "tasks_done")


def _mentions_field_names(text: str) -> bool:
    return any(word in (text or "") for word in _FIELD_WORDS)


def _prose_summary(metrics: dict[str, Any]) -> str:
    """Deterministic prose that reads like feedback rather than a data dump."""
    goals = metrics.get("goals") or {}
    habits = metrics.get("habits") or {}
    minutes = metrics.get("study_minutes_week") or 0
    parts = []
    if minutes:
        parts.append(f"这周你累计学了 {minutes} 分钟")
    else:
        parts.append("这周还没有记录到学习时长")
    if goals.get("total"):
        parts.append(f"目标完成度大概 {int((goals.get('avg_ratio') or 0) * 100)}%")
    if habits.get("total"):
        parts.append(f"习惯打了 {habits.get('checked_week', 0)} 次卡")
        if habits.get("best_streak", 0) >= 3:
            parts.append(f"最长连续坚持了 {habits['best_streak']} 天，保持得不错")
    if metrics.get("diaries_week"):
        parts.append(f"写了 {metrics['diaries_week']} 篇日记")
    return "，".join(parts) + "。"


def _stringify(items: Any) -> list[str]:
    """Models sometimes return objects where we asked for strings; flatten them."""
    out: list[str] = []
    for item in (items or [])[:3]:
        if isinstance(item, dict):
            parts = [str(v) for k, v in item.items() if v]
            out.append("（".join(parts[:1]) + (f"（{parts[1]}）" if len(parts) > 1 else ""))
        elif item is not None:
            text = str(item).strip()
            if text:
                out.append(text[:200])
    return out


def build_review(metrics: dict[str, Any], *, period: str = "week") -> dict[str, Any]:
    """Ask the model for a short review grounded in the metrics.

    Returns a deterministic fallback when the model is unavailable, so the page
    always has something honest to show.
    """
    from app.gateway import llm_gateway

    system = (
        "You write a short, concrete progress review for a university student. "
        "Return JSON with keys: summary (2-3 sentences of flowing prose), wins "
        "(array of at most 3 strings), issues (array of at most 3 strings), "
        "next_steps (array of exactly 3 strings; each a single sentence that "
        "includes a time estimate in parentheses). Only use the numbers provided; never invent achievements, "
        "scores or dates. If a metric is zero, say it is zero rather than praising "
        "effort. Write in Chinese."
    )
    payload = {k: v for k, v in metrics.items()
               if k not in ("habits", "upcoming_tasks", "recent")}
    payload["habit_checked"] = metrics["habits"]["checked_week"]
    payload["habit_target"] = metrics["habits"]["target_week"]
    payload["best_streak"] = metrics["habits"]["best_streak"]
    try:
        raw = llm_gateway.chat_json(system, json.dumps(payload, ensure_ascii=False),
                                    task="tool_selection", fallback={},
                                    timeout=25, max_tokens=700)
        if isinstance(raw, dict) and not raw.get("_parse") and raw.get("summary"):
            summary = str(raw.get("summary"))
            # 模型偶尔直接念字段名；那读起来像日志，不像给学生的反馈。
            if _mentions_field_names(summary):
                summary = _prose_summary(metrics)
            return {
                "period": period,
                "summary": summary[:1000],
                "wins": _stringify(raw.get("wins")),
                "issues": _stringify(raw.get("issues")),
                "next_steps": _stringify(raw.get("next_steps")),
                "generated_by": "model",
            }
    except Exception:
        logger.warning("growth_review_model_failed")

    return _fallback_review(metrics, period)


def _fallback_review(metrics: dict[str, Any], period: str) -> dict[str, Any]:
    """Deterministic review so the feature never claims a model ran."""
    habits = metrics["habits"]
    issues, wins, steps = [], [], []
    if metrics["goals"]["total"] and metrics["goals"]["avg_ratio"] > 0:
        wins.append(f"目标平均完成度 {int(metrics['goals']['avg_ratio'] * 100)}%")
    if habits["best_streak"] >= 3:
        wins.append(f"最长连续打卡 {habits['best_streak']} 天")
    if metrics["study_minutes_week"] == 0:
        issues.append("本周还没有记录到学习时长")
    if habits["total"] and habits["checked_week"] < habits["target_week"]:
        issues.append(f"习惯打卡 {habits['checked_week']}/{habits['target_week']} 次，还差一些")
    if metrics["cert"]["plans"] and metrics["cert"]["tasks_done"] == 0:
        issues.append("考证计划还没有完成任何任务")
    if metrics["upcoming_tasks"]:
        steps.append(f"先完成最近一项：{metrics['upcoming_tasks'][0]['title']}（约 1 小时）")
    steps.append("把今天的学习写进成长日记，方便下周对比")
    if habits["total"]:
        steps.append("睡前补一次习惯打卡")
    return {"period": period,
            "summary": "本次复盘按当前真实数据生成，未使用模型。",
            "wins": wins[:3], "issues": issues[:3], "next_steps": steps[:3],
            "generated_by": "fallback"}

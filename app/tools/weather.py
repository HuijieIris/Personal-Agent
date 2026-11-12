"""Weather tool: city-level forecast for the student's school.

The tool returns raw numbers plus a coarse clothing hint. The model turns that
into a sentence — it must not invent temperatures, and must state the city so the
user knows the precision is municipal, not campus-level.
"""
from __future__ import annotations

from functools import wraps

from app.agent.tool_registry import ToolError, tool
from app.data_access import schools, weather


def _guard(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except ValueError as exc:
            raise ToolError("weather_validation", str(exc)) from exc
    return wrapped


def _profile_location(user_id: str) -> tuple[str, str]:
    from app.agent.memory import profile as profile_api

    try:
        snapshot = profile_api.snapshot(user_id)
    except Exception:
        return "", ""
    return str(snapshot.get("school") or ""), str(snapshot.get("city") or "")


@tool("weather.today", risk_level="read",
      description="查询本人学校所在城市的实时天气与穿衣建议。 Get current weather and clothing advice for the city of the owner's school.",
      when_to_use="用户问今天天气、要不要带伞、该穿什么时使用。 Use when the user asks about today's weather, umbrellas or what to wear.",
      when_not_to_use="只到城市级别，不是校园级；无法预测一周以后。 City-level only, never campus-level, and no forecast beyond a few days.")
@_guard
def weather_today(user_id: str, school: str = "", city: str = "") -> dict:
    profile_school, profile_city = _profile_location(user_id)
    resolved_school = (school or profile_school).strip()
    resolved_city = (city or profile_city or schools.school_city(resolved_school)).strip()
    result = weather.current_for(resolved_school, resolved_city)
    if not result.get("ok"):
        # A refusal is a normal answer here, not an error: the user can fix it
        # by naming a city.
        return {"ok": False, "reason": result.get("reason"),
                "message": result.get("message"),
                "school_used": resolved_school, "city_used": resolved_city}
    result["school_used"] = resolved_school
    result["city_used"] = result.get("city")
    return result


@tool("school.list", risk_level="read",
      description="列出内置的学校与城市对照，供填写档案时选择。 List built-in schools and cities for profile entry.",
      when_to_use="用户填写或纠正学校信息、需要确认学校所在城市时使用。 Use when the user fills in or corrects their school.",
      when_not_to_use="不要用它代替天气查询或推荐院校。 Do not use it as a weather lookup or college recommendation.")
@_guard
def school_list(user_id: str, query: str = "", limit: int = 20) -> dict:
    names = schools.school_names()
    text = (query or "").strip()
    if text:
        names = [n for n in names if text in n]
    trimmed = names[:max(1, int(limit))]
    return {"schools": [{"name": n, "city": schools.resolve(n).city if schools.resolve(n) else ""}
                        for n in trimmed],
            "total": len(names)}

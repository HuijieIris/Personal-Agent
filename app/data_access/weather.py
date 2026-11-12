"""Weather for the student's school city, via Open-Meteo.

Two honesty constraints shape this module:

* **City resolution is explicit.** A school is mapped to its city through
  ``app.data_access.schools``; if neither the school nor a user-supplied city
  resolves, we say so instead of guessing a location. Open-Meteo's geocoder does
  not handle Chinese university names.
* **Precision is stated as city-level.** The reply says "杭州的天气", never
  "你学校的天气", because we only know the municipality.

Data source: Open-Meteo (https://open-meteo.com), free and keyless. No API key is
sent anywhere, and nothing about the user leaves the request except lat/lon.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional

import httpx

from app.data_access import schools

GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
TIMEOUT = 12.0

# WMO weather interpretation codes → short Chinese labels.
WMO: dict[int, str] = {
    0: "晴", 1: "大致晴朗", 2: "局部多云", 3: "阴",
    45: "有雾", 48: "雾凇",
    51: "小毛毛雨", 53: "毛毛雨", 55: "大毛毛雨",
    56: "冻毛毛雨", 57: "强冻毛毛雨",
    61: "小雨", 63: "中雨", 65: "大雨",
    66: "冻雨", 67: "强冻雨",
    71: "小雪", 73: "中雪", 75: "大雪", 77: "米雪",
    80: "阵雨", 81: "强阵雨", 82: "暴雨",
    85: "阵雪", 86: "强阵雪",
    95: "雷阵雨", 96: "雷阵雨伴冰雹", 99: "强雷暴伴冰雹",
}


def weather_label(code: Any) -> str:
    try:
        return WMO.get(int(code), "未知")
    except (TypeError, ValueError):
        return "未知"


def _geocode(city: str) -> Optional[tuple[float, float, str]]:
    """Fallback for a city that is not in our static table."""
    try:
        resp = httpx.get(GEOCODE_URL,
                         params={"name": city, "count": 1, "language": "zh"},
                         timeout=TIMEOUT)
        resp.raise_for_status()
        results = (resp.json() or {}).get("results") or []
    except Exception:
        return None
    if not results:
        return None
    first = results[0]
    try:
        return float(first["latitude"]), float(first["longitude"]), first.get("admin1") or city
    except (KeyError, TypeError, ValueError):
        return None


def locate(school: str = "", city: str = "") -> Optional[dict[str, Any]]:
    """Resolve a school or city to coordinates. None when neither is known."""
    resolved_city = schools.school_city(school, city)
    if not resolved_city:
        return None
    coords = schools.city_coords(resolved_city)
    if coords:
        return {"city": resolved_city, "latitude": coords[0], "longitude": coords[1],
                "source": "school" if schools.resolve(school) else "city"}
    geocoded = _geocode(resolved_city)
    if not geocoded:
        return None
    return {"city": resolved_city, "latitude": geocoded[0], "longitude": geocoded[1],
            "source": "geocode"}


def fetch(latitude: float, longitude: float) -> Optional[dict[str, Any]]:
    try:
        resp = httpx.get(FORECAST_URL, params={
            "latitude": latitude, "longitude": longitude,
            "current": "temperature_2m,apparent_temperature,relative_humidity_2m,"
                       "precipitation,weather_code,wind_speed_10m",
            "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max,"
                     "weather_code",
            "timezone": "Asia/Shanghai", "forecast_days": 2,
        }, timeout=TIMEOUT)
        resp.raise_for_status()
        return resp.json()
    except Exception:
        return None


def _round(value: Any) -> Optional[float]:
    try:
        return round(float(value), 1)
    except (TypeError, ValueError):
        return None


def _clothing_hint(temp_c: Optional[float], rain_prob: Optional[float],
                   code: int, wind: Optional[float]) -> str:
    """A starting point for the model, not a rulebook.

    Deliberately coarse: a hard mapping from temperature to clothing would read
    as authoritative when it is only a suggestion.
    """
    if temp_c is None:
        return "温度数据缺失，建议看当地实时预报"
    parts: list[str] = []
    if temp_c >= 30:
        parts.append("短袖短裤、注意防晒补水")
    elif temp_c >= 24:
        parts.append("短袖或薄长袖")
    elif temp_c >= 18:
        parts.append("长袖衬衫或薄外套")
    elif temp_c >= 12:
        parts.append("外套加长袖，早晚可能偏凉")
    elif temp_c >= 5:
        parts.append("厚外套或夹克，注意保暖")
    else:
        parts.append("羽绒服或厚棉衣，做好防寒")
    if rain_prob is not None and rain_prob >= 50:
        parts.append("带伞")
    elif code in (61, 63, 65, 80, 81, 82, 95, 96, 99):
        parts.append("可能下雨，建议带伞")
    if wind is not None and wind >= 30:
        parts.append("风较大，注意防风")
    return "，".join(parts)


def summarize(payload: dict[str, Any], location: dict[str, Any]) -> dict[str, Any]:
    current = payload.get("current") or {}
    daily = payload.get("daily") or {}
    code = current.get("weather_code")
    highs = daily.get("temperature_2m_max") or []
    lows = daily.get("temperature_2m_min") or []
    rains = daily.get("precipitation_probability_max") or []
    temp = _round(current.get("temperature_2m"))
    rain = _round(rains[0]) if rains else None
    wind = _round(current.get("wind_speed_10m"))
    return {
        "city": location["city"],
        "precision": "city",
        "observed_at": current.get("time"),
        "condition": weather_label(code),
        "weather_code": code,
        "temperature_c": temp,
        "apparent_c": _round(current.get("apparent_temperature")),
        "humidity": _round(current.get("relative_humidity_2m")),
        "wind_speed_kmh": wind,
        "precipitation_mm": _round(current.get("precipitation")),
        "today_high_c": _round(highs[0]) if highs else None,
        "today_low_c": _round(lows[0]) if lows else None,
        "rain_probability": rain,
        "tomorrow_high_c": _round(highs[1]) if len(highs) > 1 else None,
        "tomorrow_low_c": _round(lows[1]) if len(lows) > 1 else None,
        "tomorrow_condition": weather_label(daily.get("weather_code", [None, None])[1])
        if len(daily.get("weather_code") or []) > 1 else "",
        "clothing_hint": _clothing_hint(temp, rain, int(code or 0) if code is not None else -1, wind),
        "source": "open-meteo",
        "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }


def current_for(school: str = "", city: str = "") -> dict[str, Any]:
    """Full pipeline. Returns ``{"ok": False, "reason": ...}`` when unresolvable."""
    location = locate(school, city)
    if not location:
        return {"ok": False, "reason": "no_location",
                "message": "还不知道你在哪个城市。可以在档案里填学校，或者直接告诉我城市名。"}
    payload = fetch(location["latitude"], location["longitude"])
    if not payload:
        return {"ok": False, "reason": "upstream_unavailable",
                "message": f"没能取到{location['city']}的天气数据，稍后再试试。"}
    return {"ok": True, **summarize(payload, location)}

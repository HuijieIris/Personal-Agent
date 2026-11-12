"""School→city resolution and the weather tool's honesty guarantees.

No network: the HTTP layer is stubbed. What we assert here is our own logic —
location resolution, label mapping, and the refusal when we cannot locate a user.
"""
import pytest

from app.agent.tool_registry import ensure_defaults, invoke_tool
from app.data_access import schools, weather


@pytest.fixture(autouse=True)
def _ready(uid):
    ensure_defaults()
    yield


# ----------------------------------------------------------- school mapping


@pytest.mark.parametrize("name,city", [
    ("清华大学", "北京"),
    ("浙江大学", "杭州"),
    ("华中科技大学", "武汉"),
    ("哈尔滨工业大学", "哈尔滨"),
    ("中国石油大学（华东）", "青岛"),
])
def test_school_maps_to_city(name, city):
    assert schools.school_city(name) == city


@pytest.mark.parametrize("alias,canonical", [
    ("清华", "清华大学"),
    ("北大", "北京大学"),
    ("华科", "华中科技大学"),
    ("浙大", "浙江大学"),
])
def test_alias_resolves(alias, canonical):
    match = schools.resolve(alias)
    assert match is not None and match.name == canonical


def test_campus_suffix_is_tolerated():
    assert schools.resolve("清华大学（本部）").name == "清华大学"


def test_unknown_school_returns_none():
    # A wrong city is worse than asking, so there is no fuzzy fallback.
    assert schools.resolve("霍格沃茨大学") is None


def test_explicit_city_wins_when_school_unknown():
    assert schools.school_city("霍格沃茨大学", "成都") == "成都"


def test_every_school_city_has_coordinates():
    missing = {s.city for s in schools.SCHOOLS if s.city not in schools.CITIES}
    assert not missing, f"schools reference unknown cities: {missing}"


# ------------------------------------------------------------------ weather


@pytest.mark.parametrize("code,label", [
    (0, "晴"), (3, "阴"), (61, "小雨"), (71, "小雪"), (95, "雷阵雨"),
])
def test_wmo_labels(code, label):
    assert weather.weather_label(code) == label


def test_unknown_code_is_not_guessed():
    assert weather.weather_label(9999) == "未知"
    assert weather.weather_label(None) == "未知"


@pytest.mark.parametrize("temp,expect", [
    (32, "短袖"), (25, "短袖"), (20, "长袖"), (14, "外套"), (8, "厚外套"), (0, "羽绒服"),
])
def test_clothing_hint_scales_with_temperature(temp, expect):
    assert expect in weather._clothing_hint(temp, 0, 0, 0)


def test_rain_triggers_umbrella_hint():
    assert "伞" in weather._clothing_hint(20, 70, 61, 5)


def test_summarize_marks_city_precision():
    payload = {
        "current": {"time": "2026-11-09T08:00", "temperature_2m": 14.6,
                    "apparent_temperature": 12.5, "relative_humidity_2m": 85,
                    "precipitation": 0.0, "weather_code": 3, "wind_speed_10m": 19.1},
        "daily": {"temperature_2m_max": [15.0, 14.4], "temperature_2m_min": [6.8, 4.5],
                  "precipitation_probability_max": [15, 10], "weather_code": [3, 2]},
    }
    out = weather.summarize(payload, {"city": "杭州", "latitude": 30.29, "longitude": 120.16})
    assert out["city"] == "杭州"
    assert out["precision"] == "city"     # never claims campus-level
    assert out["condition"] == "阴"
    assert out["temperature_c"] == 14.6
    assert out["today_low_c"] == 6.8 and out["today_high_c"] == 15.0


def test_missing_location_is_a_refusal_not_a_guess(monkeypatch):
    monkeypatch.setattr(weather, "locate", lambda *a, **k: None)
    result = weather.current_for("", "")
    assert result["ok"] is False and result["reason"] == "no_location"
    assert "城市" in result["message"]


def test_tool_uses_profile_school(uid, monkeypatch):
    from app.agent.memory import profile as profile_api

    profile_api.save(uid, {"school": "浙江大学", "city": "杭州"})
    seen = {}

    def fake_fetch(lat, lon):
        seen["coords"] = (lat, lon)
        return {
            "current": {"time": "2026-11-09T08:00", "temperature_2m": 14.6, "weather_code": 3,
                        "apparent_temperature": 12.5, "relative_humidity_2m": 85,
                        "precipitation": 0.0, "wind_speed_10m": 10.0},
            "daily": {"temperature_2m_max": [15.0, 14.4], "temperature_2m_min": [6.8, 4.5],
                      "precipitation_probability_max": [15, 10], "weather_code": [3, 2]},
        }

    monkeypatch.setattr(weather, "fetch", fake_fetch)
    from app.data_access import user_scope

    with user_scope(uid):
        result = invoke_tool("weather.today", {})
    assert result["ok"] is True
    assert result["city"] == "杭州"
    assert seen["coords"] == schools.city_coords("杭州")


def test_tool_refuses_without_location(uid, monkeypatch):
    from app.agent.memory import profile as profile_api
    from app.data_access import user_scope

    profile_api.save(uid, {"school": "霍格沃茨大学"})
    with user_scope(uid):
        result = invoke_tool("weather.today", {})
    assert result["ok"] is False
    assert result["reason"] == "no_location"

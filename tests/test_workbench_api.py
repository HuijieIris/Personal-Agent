"""Workbench HTTP surface: read-only, session-scoped, no cross-user leakage."""
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.data_access import academic, user_scope

UTC = timezone.utc


def _new_client():
    """Raw client: this suite must see the real unauthenticated behaviour.

    The harness `client` fixture signs a session for any claimed user_id, which
    would hide a missing-cookie bug. `RawTestClient` sends exactly what we set.
    """
    from tests.conftest import RawTestClient
    from app.main import app

    return RawTestClient(app)


def _session(client):
    resp = client.post("/api/session")
    assert resp.status_code == 200
    return resp.json()["data"]["user_id"]


def _tag(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:6]}"


def test_workbench_requires_a_session():
    with _new_client() as client:
        for path in ("/api/workbench/today", "/api/workbench/courses",
                     "/api/workbench/assignments", "/api/workbench/goals"):
            assert client.get(path).status_code == 401


def test_workbench_reads_own_rows_only():
    course_name = _tag("线性代数")
    assignment = _tag("矩阵作业")
    goal_name = _tag("读完一本教材")

    with _new_client() as first:
        uid = _session(first)
        # The board resolves the weekday in the caller's offset (UTC+8 here), so
        # the fixture must add the slot for that same local weekday.
        local_weekday = (datetime.now(UTC).astimezone(timezone(timedelta(hours=8)))).isoweekday()
        with user_scope(uid):
            course = academic.create_course(name=course_name, classroom="B102")
            academic.add_class_session(course["id"], weekday=local_weekday,
                                       start_time="08:00", end_time="09:40")
            academic.add_assignment(title=assignment,
                                    due_at=datetime.now(UTC) + timedelta(hours=3))
            academic.create_goal(title=goal_name, target_value=10, current_value=4)

        today = first.get("/api/workbench/today", params={"tz_offset_minutes": 480}).json()
        assert [s["course_name"] for s in today["classes"]["sessions"]] == [course_name]
        assert [a["title"] for a in today["due_soon"]] == [assignment]
        assert today["goals"][0]["ratio"] == 0.4

    # A fresh cookie jar is a different user and must see none of it.
    with _new_client() as second:
        _session(second)
        blank = second.get("/api/workbench/today").json()
        assert blank["classes"]["sessions"] == []
        assert blank["due_soon"] == []
        assert blank["goals"] == []


def test_workbench_page_is_served():
    with _new_client() as client:
        resp = client.get("/workbench")
        assert resp.status_code == 200
        assert "工作台导航" in resp.text
        assert 'class="wb-nav"' in resp.text


def test_workbench_assignments_reflects_status():
    title = _tag("实验报告")
    with _new_client() as client:
        uid = _session(client)
        with user_scope(uid):
            item = academic.add_assignment(title=title)
        listed = client.get("/api/workbench/assignments").json()["assignments"]
        assert [a["id"] for a in listed] == [item["id"]]

        with user_scope(uid):
            academic.set_assignment_status(item["id"], "done")
        done = client.get("/api/workbench/assignments", params={"status": "done"}).json()["assignments"]
        assert [a["id"] for a in done] == [item["id"]]


# ------------------------------------------------- recommendations endpoints


def test_recommendations_require_a_session():
    with _new_client() as client:
        assert client.get("/api/workbench/recommendations?kind=cert").status_code == 401


def test_recommendations_reject_bad_kind():
    with _new_client() as client:
        _session(client)
        assert client.get("/api/workbench/recommendations?kind=wrong").status_code == 400


def test_recommendations_follow_profile_major():
    from app.agent.memory import profile as profile_api

    with _new_client() as client:
        uid = _session(client)
        with user_scope(uid):
            profile_api.save(uid, {"major": "会计学", "grade": "大二"})
        data = client.get("/api/workbench/recommendations?kind=cert").json()
    assert data["major"] == "会计学"
    # Leading item must be an on-major cert (audit or accounting).
    assert data["now"][0]["code"] in ("shenji_初级", "kuaiji_初级")
    assert all(item["official_url"] for item in data["now"])


def test_recommendations_without_major_stay_generic():
    with _new_client() as client:
        _session(client)
        data = client.get("/api/workbench/recommendations?kind=cert").json()
    # No major: only general-purpose items, never niche ones like BIM.
    codes = {item["code"] for item in data["now"]}
    assert codes <= {"cet4", "cet6", "ielts", "toefl", "ncre2", "putonghua", "yingyu_jingsai"}
    assert "bim" not in codes


def test_feedback_hides_dismissed_item():
    from app.agent.memory import profile as profile_api

    with _new_client() as client:
        uid = _session(client)
        with user_scope(uid):
            profile_api.save(uid, {"major": "软件工程", "grade": "大二"})
        first = client.get("/api/workbench/recommendations?kind=cert").json()
        target = first["now"][0]["code"]
        resp = client.post("/api/workbench/feedback",
                           json={"kind": "cert", "code": target, "action": "dismissed"})
        assert resp.status_code == 200 and resp.json()["ok"] is True
        second = client.get("/api/workbench/recommendations?kind=cert").json()
    assert target not in {item["code"] for item in second["now"]}


def test_feedback_rejects_malformed_body():
    with _new_client() as client:
        _session(client)
        resp = client.post("/api/workbench/feedback", json={"kind": "cert", "code": "", "action": "x"})
        assert resp.status_code == 400


def test_workbench_page_has_five_centers():
    with _new_client() as client:
        html = client.get("/workbench").text
    for label in ("课程学习", "考证规划", "竞赛科研", "职业发展", "个人成长"):
        assert label in html
    # The old six-item nav must be gone.
    assert 'data-view="today"' not in html
    assert 'data-view="assignments"' not in html


# ------------------------------------------------------------ IA / routing


def test_home_is_the_chat_page():
    with _new_client() as client:
        html = client.get("/").text
    # Chat is the landing page: it ships the composer, and it is not the
    # workbench (the workbench nav and back-home button only exist there).
    assert 'id="composerInput"' in html
    assert 'id="wbNav"' not in html
    assert 'id="wbBackHome"' not in html


def test_workbench_links_back_home():
    with _new_client() as client:
        html = client.get("/workbench").text
    assert 'id="wbBackHome"' in html
    assert 'href="/"' in html
    # The panel experiment is gone: chat is a full page, not an embed.
    assert "wbChatPanel" not in html
    assert "wbScrim" not in html


def test_workbench_page_lives_at_workbench():
    with _new_client() as client:
        assert client.get("/workbench").status_code == 200
        assert client.get("/chat").status_code == 200


def test_workbench_page_mints_its_own_session():
    """The workbench is a separate document from chat; it must call /api/session.

    Without this the first read 401s and the page shows an empty board with a
    "session expired" banner — the exact bug this guards against.
    """
    from pathlib import Path

    src = (Path(__file__).resolve().parents[1] / "static" / "js" / "workbench.js").read_text()
    assert '"/api/session"' in src or "'/api/session'" in src
    assert "ensureSession" in src
    # A 401 must retry once with a fresh cookie before surfacing an error.
    assert "retry" in src


def test_workbench_subtitle_is_not_hardcoded():
    from pathlib import Path

    html = (Path(__file__).resolve().parents[1] / "static" / "workbench.html").read_text()
    assert "2026 年 11 月 8 日" not in html


def test_chat_header_links_to_the_workbench():
    """The 工作台 button must actually navigate there.

    A bulk edit once rewrote this href to "/", which silently turned the button
    into a same-page reload.
    """
    with _new_client() as client:
        html = client.get("/").text
    assert 'href="/workbench"' in html
    assert "打开成长工作台" in html


def test_workbench_back_button_links_home():
    with _new_client() as client:
        html = client.get("/workbench").text
    assert 'id="wbBackHome"' in html
    # Its href must be "/" — the chat page — not /workbench.
    start = html.index('id="wbBackHome"')
    anchor_start = html.rindex("<a", 0, start)
    anchor = html[anchor_start:start]
    assert 'href="/"' in anchor


# ------------------------------------------------- assignment page + overview


def test_assignments_page_route():
    with _new_client() as client:
        resp = client.get("/workbench/assignments")
        assert resp.status_code == 200
        html = resp.text
        assert 'id="wbAssignmentsPage"' in html
        assert 'id="assignmentList"' in html


def test_course_page_has_assignment_overview_not_full_list():
    with _new_client() as client:
        html = client.get("/workbench").text
    # The overview card lives on the course page...
    assert 'id="asgOverview"' in html
    assert "/workbench/assignments" in html
    # ...and the full list belongs to the subpage only.
    overview_index = html.index('id="asgOverview"')
    list_index = html.index('id="assignmentList"')
    assert overview_index < list_index


def test_assignment_detail_drawer_exists():
    with _new_client() as client:
        html = client.get("/workbench/assignments").text
    for marker in ('id="asgDrawer"', 'id="asgScrim"', 'id="asgDrawerBody"'):
        assert marker in html


def test_overview_shows_at_most_three():
    from pathlib import Path

    src = (Path(__file__).resolve().parents[1] / "static" / "js" / "workbench.js").read_text()
    assert "open.slice(0, 3)" in src


def test_assignment_list_sorts_by_due_date():
    from pathlib import Path

    src = (Path(__file__).resolve().parents[1] / "static" / "js" / "workbench.js").read_text()
    # Both overview and full list go through the same due-date sorter.
    assert "function sortByDue" in src
    assert "new Date(a.due_at).getTime()" in src
    assert src.count("sortByDue(") >= 3

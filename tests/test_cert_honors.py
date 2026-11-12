"""Honour roll: user-reported certs, name→code matching, recommendation exclusion."""
import pytest
from sqlalchemy import delete

from app.data_access import catalog, cert_honors, user_scope


@pytest.fixture(autouse=True)
def _ready(uid):
    yield
    from app.db import SessionLocal
    with SessionLocal() as session, session.begin():
        session.execute(delete(cert_honors.CertHonor).where(cert_honors.CertHonor.user_id == uid))


def test_add_and_list_newest_first(uid):
    with user_scope(uid):
        cert_honors.add(name="四级", earned_on="2026-06-15")
        cert_honors.add(name="六级", earned_on="2026-12-20")
        items = cert_honors.list_all()
        assert [h["name"] for h in items] == ["六级", "四级"]


def test_undeclared_verification_is_false(uid):
    with user_scope(uid):
        honor = cert_honors.add(name="计算机二级")
        # Never claim official verification for a self-reported cert.
        assert honor["verified"] is False


def test_blank_name_is_refused(uid):
    with user_scope(uid):
        with pytest.raises(ValueError):
            cert_honors.add(name="   ")


def test_update_and_delete(uid):
    with user_scope(uid):
        honor = cert_honors.add(name="四级")
        updated = cert_honors.update(honor["id"], {"score": "512"})
        assert updated["score"] == "512"
        assert cert_honors.delete(honor["id"]) is True
        assert cert_honors.list_all() == []


def test_is_owner_scoped(uid):
    other = "u-other-honor"
    with user_scope(uid):
        honor = cert_honors.add(name="四级")
    with user_scope(other):
        assert cert_honors.list_all() == []
        assert cert_honors.delete(honor["id"]) is False


@pytest.mark.parametrize("name,code", [
    ("大学英语四级", "cet4"),
    ("四级", "cet4"),
    ("计算机二级", "ncre2"),
    ("普通话水平测试", "putonghua"),
    ("初级审计师", "shenji_初级"),
    ("教资", "ntce"),
    ("初级会计", "kuaiji_初级"),
])
def test_name_resolves_to_catalog_code(uid, name, code):
    with user_scope(uid):
        cert_honors.add(name=name)
        assert cert_honors.earned_codes() == [code]


def test_explicit_code_wins(uid):
    with user_scope(uid):
        cert_honors.add(name="随便写的名字", cert_code="cet6")
        assert "cet6" in cert_honors.earned_codes()


def test_unmatched_name_yields_no_code(uid):
    with user_scope(uid):
        cert_honors.add(name="火星驾照")
        assert cert_honors.earned_codes() == []


# ------------------------------------------------- four-bucket recommendation


def test_four_buckets_always_present():
    result = catalog.recommend_grouped("审计学", 2)
    assert set(result["buckets"]) == {"direct", "related", "universal", "career"}
    assert result["labels"]["direct"] == "专业对口"
    assert result["labels"]["career"] == "职业拓展"


def test_auditing_buckets_are_sensible():
    result = catalog.recommend_grouped("审计学", 2)
    direct = {i["name"] for i in result["buckets"]["direct"]}
    assert any("审计" in n for n in direct)
    assert any("会计" in n for n in direct)
    assert any("税务" in n for n in direct)


def test_earned_certs_are_excluded():
    result = catalog.recommend_grouped("审计学", 2, earned=["cet4", "ncre2"])
    codes = {i["code"] for bucket in result["buckets"].values() for i in bucket}
    assert "cet4" not in codes
    assert "ncre2" not in codes


def test_no_major_name_appears_as_a_cert():
    """专业名称绝不能被当成证书推荐。"""
    for major in ("软件工程", "土木工程", "审计学", "会计学"):
        result = catalog.recommend_grouped(major, 2)
        for bucket in result["buckets"].values():
            for item in bucket:
                assert item["name"] != major
                assert major not in item["name"]


def test_career_bucket_holds_teacher_and_banking():
    result = catalog.recommend_grouped("审计学", 2)
    career = {i["code"] for i in result["buckets"]["career"]}
    assert "ntce" in career
    assert "yinhang" in career


def test_search_returns_real_certs_only():
    hits = catalog.search_certs("税务")
    assert hits and all(h["official_url"].startswith("http") for h in hits)
    assert "税务师职业资格" in {h["name"] for h in hits}


def test_search_empty_query_returns_nothing():
    assert catalog.search_certs("") == []


# ------------------------------------------------------- bucket collapsing


def test_bucket_page_shows_two_per_category():
    """前端每个分类只渲染前 2 张，其余进折叠区。"""
    from pathlib import Path

    src = (Path(__file__).resolve().parents[1] / "static" / "js" / "workbench.js").read_text()
    assert "BUCKET_VISIBLE = 2" in src
    assert "items.slice(0, BUCKET_VISIBLE)" in src
    assert "items.slice(BUCKET_VISIBLE)" in src


def test_bucket_toggle_renders_remaining_count():
    from pathlib import Path

    src = (Path(__file__).resolve().parents[1] / "static" / "js" / "workbench.js").read_text()
    assert "查看更多（" in src
    assert "'收起'" in src


def test_bucket_expansion_is_remembered():
    from pathlib import Path

    src = (Path(__file__).resolve().parents[1] / "static" / "js" / "workbench.js").read_text()
    assert "bucketExpanded" in src


def test_backend_still_sorts_by_relevance():
    """折叠只影响展示数量，排序仍由后端按专业/年级/目标决定。"""
    result = catalog.recommend_grouped("审计学", 2)
    direct = result["buckets"]["direct"]
    assert direct[0]["reason_kind"] in ("goal", "direct")
    # 最相关的排最前，折叠后前两张就是优先级最高的两张
    assert all(i["reason_kind"] == "direct" for i in direct[:2])


def test_earned_cert_does_not_reappear_when_expanded():
    """展开后也不能出现已获得的证书。"""
    result = catalog.recommend_grouped("审计学", 2, earned=["cet4", "ncre2"])
    for bucket in result["buckets"].values():
        for item in bucket:
            assert item["code"] not in ("cet4", "ncre2")

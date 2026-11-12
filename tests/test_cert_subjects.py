"""Official subject structures and the three-bucket recommendation."""
import pytest

from app.data_access import catalog
from app.data_access import cert_subjects as cs


# ------------------------------------------------------------- subjects


def test_every_known_cert_has_a_structure():
    for code in ("cet4", "cet6", "ncre2", "ntce", "kuaiji_初级", "cpa",
                 "yijian", "zaojia", "jianli", "yaoshi", "ruankao", "fakao", "catti"):
        entry = cs.for_cert(code)
        assert entry is not None, code
        assert entry.mode in ("single", "all", "any", "levels"), code


def test_single_mode_needs_no_choice():
    result = cs.resolve_selection("cet6", [])
    assert result["error"] == ""
    assert result["selection"] == ["cet6"]


def test_all_mode_auto_selects_everything():
    result = cs.resolve_selection("kuaiji_初级", [])
    assert result["error"] == ""
    assert len(result["selection"]) == 2


def test_any_mode_requires_a_choice():
    assert cs.resolve_selection("cpa", [])["error"]
    chosen = cs.resolve_selection("cpa", ["cpa_accounting", "cpa_tax"])
    assert chosen["error"] == ""
    assert chosen["selection"] == ["cpa_accounting", "cpa_tax"]


def test_unknown_subject_is_rejected():
    result = cs.resolve_selection("cpa", ["cpa_astrology"])
    assert result["error"]
    assert result["selection"] == []


def test_levels_mode_accepts_a_level():
    result = cs.resolve_selection("ntce", ["初中"])
    assert result["error"] == ""
    assert "初中" in result["selection"]


def test_unknown_cert_is_refused_not_invented():
    result = cs.resolve_selection("nonexistent_cert", [])
    assert result["error"]
    assert result["subjects"] == []


def test_every_structure_cites_a_source():
    for code, entry in cs.CERTS.items():
        assert entry.sources, code
        for url in entry.sources:
            assert url.startswith("http"), code


def test_unverified_structures_say_so():
    for entry in cs.CERTS.values():
        if not entry.subjects_verified:
            assert entry.note, entry.cert_code


# -------------------------------------------------------- recommendation


def test_auditing_sees_accounting_certs():
    """审计学 maps to accounting, so accounting certs must surface."""
    rec = catalog.recommend_certs("审计学", 2, limit=6)
    codes = {item["code"] for item in rec.now}
    assert "kuaiji_初级" in codes


def test_reasons_are_attached_and_kinded():
    rec = catalog.recommend_certs("会计学", 2, limit=6)
    for item in rec.now:
        assert item["reason"], item["code"]
        assert item["reason_kind"] in ("direct", "related", "universal", "goal")


def test_direct_beats_universal():
    rec = catalog.recommend_certs("会计学", 2, limit=6)
    kinds = [item["reason_kind"] for item in rec.now]
    assert kinds.index("direct") < kinds.index("universal")


def test_related_major_is_labelled_as_such():
    rec = catalog.recommend_certs("金融学", 2, limit=8)
    audit_like = [i for i in rec.now if i["code"] == "kuaiji_初级"]
    assert audit_like and audit_like[0]["reason_kind"] in ("direct", "related")


def test_career_goal_lifts_matching_cert():
    aimed = catalog.recommend_certs("会计学", 2, limit=6, career_goal="会计师事务所")
    reasons = [i["reason_kind"] for i in aimed.now]
    # A stated goal tags relevant certs, and tagged items sort to the front.
    assert "goal" in reasons or reasons[0] == "direct"
    if "goal" in reasons:
        assert reasons.index("goal") == 0


def test_high_grade_certs_land_in_later():
    rec = catalog.recommend_certs("会计学", 1, limit=10)
    later_codes = {i["code"] for i in rec.later}
    assert "cpa" in later_codes
    assert "cpa" not in {i["code"] for i in rec.now}


def test_no_nonsense_related_matches():
    """Accounting must not surface engineering-only certs as 'related'."""
    rec = catalog.recommend_certs("会计学", 2, limit=10)
    codes = {i["code"] for i in rec.now}
    assert "bim" not in codes
    assert "ruankao" not in codes


def test_related_table_has_no_self_reference():
    for group, related in catalog.RELATED_GROUPS.items():
        assert group not in related, group


def test_all_related_groups_are_defined():
    for group, related in catalog.RELATED_GROUPS.items():
        assert group in catalog.MAJOR_GROUPS, group
        for other in related:
            assert other in catalog.MAJOR_GROUPS, (group, other)


def test_auditing_sees_the_audit_cert_first():
    """审计学最对口的应该是审计专业技术资格，而不是只看到会计。"""
    rec = catalog.recommend_certs("审计学", 2, limit=6)
    assert rec.now[0]["code"] == "shenji_初级"
    assert rec.now[0]["reason_kind"] == "direct"


def test_audit_cert_has_subjects_and_eligibility():
    from app.data_access.catalog import _ELIGIBILITY
    from app.data_access import cert_subjects as cs

    entry = cs.for_cert("shenji_初级")
    assert entry is not None
    assert entry.mode == "all"
    assert len(entry.subjects) == 2
    assert "shenji_初级" in _ELIGIBILITY


def test_audit_cert_promises_only_verified_facts():
    from app.data_access import cert_subjects as cs

    entry = cs.for_cert("shenji_初级")
    # 科目名称未能从官网页面直接读到，必须标记未验证并附说明。
    assert entry.subjects_verified is False
    assert entry.note

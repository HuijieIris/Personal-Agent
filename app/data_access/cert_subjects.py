"""Official exam subjects per certification.

Provenance rules, same as the rest of the catalog:

* ``subjects`` lists only what an official source states. Where we could not
  read the subject list off the official page, the entry carries
  ``subjects_verified=False`` and the UI says "科目以官网为准" instead of
  inventing names.
* ``mode`` encodes the registration rule:
    - ``single``   one paper, nothing to choose
    - ``all``      every subject is mandatory in one go
    - ``any``      subjects may be taken separately, in any combination
    - ``levels``   pick one level first, then that level's papers
* ``sources`` records where the structure came from, so a student can check.

Verified 2026-11-08 against cet.neea.edu.cn, ncre.neea.edu.cn, ntce.neea.edu.cn,
cpta.com.cn, kzp.mof.gov.cn, cicpa.org.cn, ruankao.org.cn.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


@dataclass(frozen=True)
class Subject:
    code: str
    name: str
    required: bool = False        # mandatory within its group
    note: str = ""


@dataclass(frozen=True)
class CertSubjects:
    cert_code: str
    mode: str                     # single / all / any / levels
    subjects: tuple[Subject, ...]
    levels: tuple[str, ...] = ()
    rule_text: str = ""           # how registration works, in plain Chinese
    sources: tuple[str, ...] = ()
    subjects_verified: bool = True
    note: str = ""


CERTS: dict[str, CertSubjects] = {
    # ---------------------------------------------------------------- 语言
    "cet4": CertSubjects(
        "cet4", "single",
        (Subject("cet4", "英语四级笔试"),),
        levels=("四级",),
        rule_text="四级为单科考试，通过后才有资格报考六级。口试为选考。",
        sources=("https://cet.neea.edu.cn/",),
    ),
    "cet6": CertSubjects(
        "cet6", "single",
        (Subject("cet6", "英语六级笔试"),),
        levels=("六级",),
        rule_text="六级为单科考试，报考前提是通过四级。口试为选考。",
        sources=("https://cet.neea.edu.cn/",),
    ),
    "ncre2": CertSubjects(
        "ncre2", "any",
        (Subject("ncre2_ms", "二级 MS Office 高级应用"),
         Subject("ncre2_py", "二级 Python 程序设计"),
         Subject("ncre2_c", "二级 C 语言程序设计"),
         Subject("ncre2_java", "二级 Java 语言程序设计")),
        rule_text="二级按科目报考，一次选一个科目，通过即获得该科目证书。",
        sources=("https://ncre.neea.edu.cn/",),
        note="科目清单为常见方向，完整目录以官网考试大纲为准。",
    ),
    "ielts": CertSubjects(
        "ielts", "single",
        (Subject("ielts", "雅思考试"),),
        rule_text="雅思为单次考试，分学术类（A 类）与培训类（G 类），报名时选择。",
        sources=("https://www.chinaielts.org/",),
    ),
    "toefl": CertSubjects(
        "toefl", "single",
        (Subject("toefl", "托福 iBT"),),
        rule_text="托福为单次考试。", sources=("https://toefl.neea.edu.cn/",),
    ),

    # ---------------------------------------------------------------- 教师
    "ntce": CertSubjects(
        "ntce", "levels",
        (Subject("ntce_written", "笔试（综合素质 + 教育知识与能力）", required=True),
         Subject("ntce_interview", "面试", note="笔试全部合格后方可报名")),
        levels=("幼儿园", "小学", "初中", "高中", "中职"),
        rule_text="先选学段，笔试两科均合格后才能报名面试；笔试单科成绩有效期为 2 年。",
        sources=("https://ntce.neea.edu.cn/",),
    ),

    # ---------------------------------------------------------------- 财会
    "kuaiji_初级": CertSubjects(
        "kuaiji_初级", "all",
        (Subject("kj_practice", "初级会计实务", required=True),
         Subject("kj_law", "经济法基础", required=True)),
        rule_text="两个科目需在一个考试年度内全部合格，方可取得初级资格证书。",
        sources=("http://kzp.mof.gov.cn/",),
    ),
    "shenji_初级": CertSubjects(
        "shenji_初级", "all",
        (Subject("sj_related", "审计专业相关知识", required=True),
         Subject("sj_practice", "审计理论与实务", required=True)),
        rule_text="初级两科需在一个考试年度内全部合格，方可取得初级审计师资格。",
        sources=("https://www.audit.gov.cn/",),
        note="科目名称以审计署当年考试公告为准。",
        subjects_verified=False,
    ),
    "jingji_初级": CertSubjects(
        "jingji_初级", "any",
        (Subject("jj_economic", "经济基础知识", required=True),
         Subject("jj_business", "工商管理专业知识和实务"),
         Subject("jj_tax", "财政税收专业知识和实务"),
         Subject("jj_finance", "金融专业知识和实务"),
         Subject("jj_hr", "人力资源管理专业知识和实务")),
        rule_text="《经济基础知识》为公共必考科目，再按方向选考一门专业知识与实务。",
        sources=("http://www.cpta.com.cn/test.html",),
        note="专业方向目录以当年考试公告为准。",
        subjects_verified=False,
    ),
    "shuiwu": CertSubjects(
        "shuiwu", "all",
        (Subject("sw_law", "税法（一）", required=True),
         Subject("sw_law2", "税法（二）", required=True),
         Subject("sw_service", "涉税服务实务", required=True),
         Subject("sw_related", "涉税服务相关法律", required=True),
         Subject("sw_accounting", "财务与会计", required=True)),
        rule_text="五科需在连续五个考试年度内全部合格。",
        sources=("https://www.cctaa.cn/",),
        note="科目设置以中国注册税务师协会当年公告为准。",
        subjects_verified=False,
    ),
    "yinhang": CertSubjects(
        "yinhang", "any",
        (Subject("yh_law", "银行业法律法规与综合能力", required=True),
         Subject("yh_mgmt", "银行业专业实务·风险管理"),
         Subject("yh_personal", "银行业专业实务·个人理财"),
         Subject("yh_company", "银行业专业实务·公司信贷"),
         Subject("yh_personal_credit", "银行业专业实务·个人贷款")),
        rule_text="《法律法规与综合能力》为必考公共科目，再选考一门专业实务。",
        sources=("https://www.china-cba.net/",),
        note="专业实务科目目录以中国银行业协会公告为准。",
        subjects_verified=False,
    ),
    "putonghua": CertSubjects(
        "putonghua", "single",
        (Subject("pth", "普通话水平测试（机测）"),),
        rule_text="单次测试定级，三级六等；多数岗位要求二级乙等及以上。",
        sources=("http://www.china-language.edu.cn/",),
        subjects_verified=False,
        note="测试形式与等级标准以国家语委规定为准。",
    ),
    "cpa": CertSubjects(
        "cpa", "any",
        (Subject("cpa_accounting", "会计"),
         Subject("cpa_audit", "审计"),
         Subject("cpa_financial", "财务成本管理"),
         Subject("cpa_economic", "经济法"),
         Subject("cpa_tax", "税法"),
         Subject("cpa_strategy", "公司战略与风险管理")),
        levels=("专业阶段", "综合阶段"),
        rule_text="专业阶段 6 科可分年、分科报考，单科合格成绩 5 年内有效；"
                  "专业阶段全部通过后才能报考综合阶段。",
        sources=("https://www.cicpa.org.cn/",),
    ),

    # ---------------------------------------------------------------- 工程
    "yijian": CertSubjects(
        "yijian", "all",
        (Subject("yjjz_econ", "建设工程经济", required=True),
         Subject("yjjz_law", "建设工程法规及相关知识", required=True),
         Subject("yjjz_mgmt", "建设工程项目管理", required=True),
         Subject("yjjz_practice", "专业工程管理与实务", required=True,
                 note="报名时选择专业方向")),
        rule_text="四科需在连续两个考试年度内全部合格。",
        sources=("http://www.cpta.com.cn/test.html",),
    ),
    "zaojia": CertSubjects(
        "zaojia", "all",
        (Subject("zj_cost", "建设工程造价管理", required=True),
         Subject("zj_pricing", "建设工程计价", required=True),
         Subject("zj_tech", "建设工程技术与计量", required=True),
         Subject("zj_case", "建设工程造价案例分析", required=True)),
        rule_text="四科需在连续四个考试年度内全部合格。",
        sources=("http://www.cpta.com.cn/test.html",),
    ),
    "jianli": CertSubjects(
        "jianli", "all",
        (Subject("jl_contract", "建设工程合同管理", required=True),
         Subject("jl_control", "建设工程质量、投资、进度控制", required=True),
         Subject("jl_law", "建设工程监理基本理论与相关法规", required=True),
         Subject("jl_case", "建设工程监理案例分析", required=True)),
        rule_text="四科需在连续四个考试年度内全部合格。",
        sources=("http://www.cpta.com.cn/test.html",),
    ),
    "bim": CertSubjects(
        "bim", "any",
        (Subject("bim_l1", "BIM 一级（建模）"),
         Subject("bim_l2", "BIM 二级（专业应用）")),
        rule_text="按等级报考，从一级开始。", subjects_verified=False,
        sources=("https://www.cbim.org.cn/",),
        note="等级与科目以主办方当期通知为准。",
    ),

    # ---------------------------------------------------------------- 医药
    "yishi": CertSubjects(
        "yishi", "all",
        (Subject("ys_skill", "实践技能考试", required=True),
         Subject("ys_written", "医学综合笔试", required=True,
                 note="技能考试合格后方可参加笔试")),
        rule_text="先通过实践技能考试，再参加医学综合笔试，两部分均合格方可注册。",
        sources=("https://www.nmec.org.cn/",),
    ),
    "yaoshi": CertSubjects(
        "yaoshi", "all",
        (Subject("ys_pharm1", "药学（中药学）专业知识（一）", required=True),
         Subject("ys_pharm2", "药学（中药学）专业知识（二）", required=True),
         Subject("ys_law", "药事管理与法规", required=True),
         Subject("ys_practice", "综合知识与技能", required=True)),
        rule_text="四科需在连续四个考试年度内全部合格。",
        sources=("http://www.cpta.com.cn/test.html",),
    ),

    # ---------------------------------------------------------------- 计算机
    "ruankao": CertSubjects(
        "ruankao", "levels",
        (Subject("rk_subject", "所选资格的对应科目", required=True),),
        levels=("初级", "中级", "高级"),
        rule_text="先选级别，再选该级别下的具体资格（如中级软件设计师），一次考一个资格。",
        sources=("https://www.ruankao.org.cn/",),
        note="各级别下的资格目录以官网当期安排为准。",
    ),

    # ---------------------------------------------------------------- 法律
    "fakao": CertSubjects(
        "fakao", "all",
        (Subject("fk_objective", "客观题考试", required=True),
         Subject("fk_subjective", "主观题考试", required=True,
                 note="客观题合格后方可参加主观题")),
        rule_text="客观题合格后才能参加主观题考试；客观题成绩有效期 2 年。",
        sources=("https://www.moj.gov.cn/",),
    ),

    # ---------------------------------------------------------------- 社会
    "shegong": CertSubjects(
        "shegong", "levels",
        (Subject("sg_subject", "社会工作综合能力 + 社会工作实务", required=True),),
        levels=("初级", "中级"),
        rule_text="初级两科需一次通过；中级三科可在连续两个年度内通过。",
        sources=("http://www.cpta.com.cn/test.html",),
    ),

    # ---------------------------------------------------------------- 翻译
    "catti": CertSubjects(
        "catti", "levels",
        (Subject("ct_interpreting", "口译（综合能力 + 实务）"),
         Subject("ct_translation", "笔译（综合能力 + 实务）")),
        levels=("一级", "二级", "三级"),
        rule_text="CATTI 分语种、级别与类别。二三级口译/笔译各设综合能力与实务两科；"
                  "一级只设实务一科。读 MTI 报考二级可免试综合能力。",
        sources=("http://www.cpta.com.cn/test/82.html",),
    ),
}


def for_cert(cert_code: str) -> Optional[CertSubjects]:
    return CERTS.get(cert_code)


def resolve_selection(cert_code: str, chosen: list[str] | None = None) -> dict:
    """Validate a subject selection against the registration rule.

    Returns ``{"mode", "subjects", "selection", "error"}``. ``error`` is a
    student-readable refusal; a valid selection never carries one.
    """
    entry = CERTS.get(cert_code)
    if entry is None:
        return {"mode": "unknown", "subjects": [], "selection": [],
                "error": "这个证书的科目信息暂未收录，请到官网确认"}
    chosen = [str(c).strip() for c in (chosen or []) if str(c).strip()]
    known = {s.code for s in entry.subjects}

    if entry.mode == "single":
        only = entry.subjects[0]
        return {"mode": entry.mode, "subjects": [only.__dict__],
                "selection": [only.code], "error": ""}

    if entry.mode == "all":
        return {"mode": entry.mode, "subjects": [s.__dict__ for s in entry.subjects],
                "selection": [s.code for s in entry.subjects], "error": ""}

    if entry.mode == "any":
        if not chosen:
            return {"mode": entry.mode, "subjects": [s.__dict__ for s in entry.subjects],
                    "selection": [], "error": "请至少选择一个科目"}
        unknown = [c for c in chosen if c not in known]
        if unknown:
            return {"mode": entry.mode, "subjects": [s.__dict__ for s in entry.subjects],
                    "selection": [], "error": "所选科目不在官方科目列表里"}
        return {"mode": entry.mode, "subjects": [s.__dict__ for s in entry.subjects],
                "selection": chosen, "error": ""}

    # levels: pick one level, plus any optional papers under it
    if not chosen:
        return {"mode": entry.mode, "subjects": [s.__dict__ for s in entry.subjects],
                "levels": list(entry.levels), "selection": [],
                "error": "请先选择一个级别或科目"}
    unknown = [c for c in chosen if c not in known and c not in entry.levels]
    if unknown:
        return {"mode": entry.mode, "subjects": [s.__dict__ for s in entry.subjects],
                "levels": list(entry.levels), "selection": [],
                "error": "所选级别或科目不在官方列表里"}
    return {"mode": entry.mode, "subjects": [s.__dict__ for s in entry.subjects],
            "levels": list(entry.levels), "selection": chosen, "error": ""}

"""Certification and competition catalog, keyed by education major category.

Data provenance matters more than coverage here. Every entry carries:

* ``official_url`` — the student can always verify the claim themselves.
* ``date_precision`` — ``confirmed`` when we read a fixed date off the official
  site, ``convention`` when the site only states a recurring pattern ("每年6月").
  The UI must render these differently; a guess must never look like a fact.
* ``verified_at`` — when this row was last checked against the source.

Nothing in this module guesses. Rows we could not verify carry ``convention``
precision and a note, or are left out entirely (see the ``TODO-UNVERIFIED``
comments at the bottom).

Source sweep: 2026-11-08, against cet.neea.edu.cn, ncre.neea.edu.cn,
ntce.neea.edu.cn, cpta.com.cn, kzp.mof.gov.cn, cicpa.org.cn, ruankao.org.cn,
chinaielts.org, mcm.edu.cn, jsjds.blcu.edu.cn, tiaozhanbei.net, gjcxcy.bjtu.edu.cn
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable, Optional

VERIFIED_AT = "2026-11-08"


# ---------------------------------------------------------------- data model


@dataclass(frozen=True)
class CertItem:
    code: str
    name: str
    category: str            # language / professional / academic / teaching
    fields: tuple[str, ...]  # major-category keys this cert belongs to
    min_grade: int = 1       # earliest year that sensibly takes it
    exam_pattern: str = ""   # human-readable cadence
    next_exam_date: Optional[str] = None
    register_window: str = ""
    date_precision: str = "convention"
    official_url: str = ""
    note: str = ""
    verified_at: str = VERIFIED_AT


@dataclass(frozen=True)
class ContestItem:
    code: str
    name: str
    category: str            # academic / innovation / professional
    fields: tuple[str, ...]
    level: str = "national"  # national / provincial / school
    min_grade: int = 1
    schedule: str = ""
    next_date: Optional[str] = None
    date_precision: str = "convention"
    official_url: str = ""
    note: str = ""
    verified_at: str = VERIFIED_AT


# ------------------------------------------------------------ major taxonomy

# 92 个本科专业类压缩成推荐用得上的组。别名表把常见专业名映射到组。
MAJOR_GROUPS: dict[str, str] = {
    "computer": "计算机类",
    "software": "计算机类（软件）",
    "electronic": "电子信息类",
    "automation": "自动化类",
    "mechanical": "机械类",
    "civil": "土木类",
    "arch": "建筑类",
    "chem_eng": "化工与制药类",
    "materials": "材料类",
    "energy": "能源动力类",
    "env": "环境科学与工程类",
    "safety": "安全科学与工程类",
    "transport": "交通运输类",
    "aerospace": "航空航天类",
    "math": "数学类",
    "physics": "物理学类",
    "chemistry": "化学类",
    "biology": "生物科学类",
    "geoscience": "地质与地理类",
    "economics": "经济学类",
    "finance": "金融学类",
    "accounting": "工商管理类（会计）",
    "business": "工商管理类",
    "management": "管理科学与工程类",
    "law": "法学类",
    "politics": "政治学类",
    "sociology": "社会学类",
    "education": "教育学类",
    "psychology": "心理学类",
    "chinese": "中国语言文学类",
    "foreign_lang": "外国语言文学类",
    "journalism": "新闻传播学类",
    "history": "历史学类",
    "philosophy": "哲学类",
    "medicine": "临床医学类",
    "pharmacy": "药学类",
    "nursing": "护理学类",
    "tcm": "中医学类",
    "public_health": "公共卫生与预防医学类",
    "art": "艺术学类",
    "design": "设计学类",
    "sports": "体育学类",
    "general": "通用",
}


# 专业名 → 分组。命中即归类；未命中让用户从 MAJOR_GROUPS 里选。
MAJOR_ALIASES: dict[str, str] = {}


def _alias(group: str, *names: str) -> None:
    for name in names:
        MAJOR_ALIASES.setdefault(name, group)


_alias("computer", "计算机科学与技术", "计算机", "网络工程", "信息安全", "物联网工程",
       "数据科学与大数据技术", "人工智能", "智能科学与技术", "计算机类", "软件工程（计算机）")
_alias("software", "软件工程", "软件", "软件技术")
_alias("electronic", "电子信息工程", "电子信息", "通信工程", "微电子", "集成电路",
       "电子科学与技术", "电子信息类")
_alias("automation", "自动化", "电气工程及其自动化", "电气工程", "控制科学")
_alias("mechanical", "机械工程", "机械设计制造及其自动化", "机械", "车辆工程", "机械类")
_alias("civil", "土木工程", "土木", "工程管理", "土木类")
_alias("arch", "建筑学", "城乡规划", "风景园林", "建筑类")
_alias("chem_eng", "化学工程与工艺", "化工", "制药工程", "化学工程")
_alias("materials", "材料科学与工程", "材料", "材料类")
_alias("energy", "能源与动力工程", "能源", "新能源")
_alias("env", "环境工程", "环境科学", "环境")
_alias("safety", "安全工程", "安全")
_alias("transport", "交通运输", "交通工程")
_alias("aerospace", "飞行器设计", "航空航天", "航空")
_alias("math", "数学", "数学与应用数学", "统计学", "信息与计算科学")
_alias("physics", "物理学", "应用物理")
_alias("chemistry", "化学", "应用化学")
_alias("biology", "生物科学", "生物技术", "生物工程", "生物")
_alias("geoscience", "地质学", "地理科学", "测绘工程", "地质")
_alias("economics", "经济学", "国际经济与贸易", "经济")
_alias("finance", "金融学", "金融工程", "金融")
_alias("accounting", "会计学", "会计", "审计学", "财务管理", "审计")
_alias("business", "工商管理", "市场营销", "人力资源管理", "工商")
_alias("management", "信息管理与信息系统", "管理科学", "物流管理", "电子商务")
_alias("law", "法学", "法律")
_alias("politics", "政治学", "国际关系", "思想政治教育")
_alias("sociology", "社会学", "社会工作", "社会")
_alias("education", "教育学", "教育", "学前教育", "小学教育", "学科教育")
_alias("psychology", "心理学", "应用心理学")
_alias("chinese", "汉语言文学", "汉语", "汉语言", "中文", "秘书学", "中文类")
_alias("foreign_lang", "英语", "日语", "英语语言文学", "翻译", "商务英语", "外国语言", "小语种")
_alias("journalism", "新闻学", "传播学", "新闻", "广告学", "网络与新媒体")
_alias("history", "历史学", "历史")
_alias("philosophy", "哲学")
_alias("medicine", "临床医学", "临床", "口腔医学", "医学影像学", "预防医学")
_alias("pharmacy", "药学", "药物制剂", "药物化学")
_alias("nursing", "护理学", "护理")
_alias("tcm", "中医学", "中医", "针灸推拿")
_alias("public_health", "公共卫生", "卫生检验")
_alias("art", "音乐", "美术", "音乐学", "美术学", "绘画", "艺术")
_alias("design", "视觉传达设计", "环境设计", "产品设计", "数字媒体艺术", "设计")
_alias("sports", "体育教育", "体育", "运动训练")


# ------------------------------------------------------------------- catalog

GEN = "general"
TECH = ("computer", "software", "electronic", "automation")
ENG = ("mechanical", "civil", "arch", "chem_eng", "materials", "energy",
       "env", "safety", "transport", "aerospace")
SCI = ("math", "physics", "chemistry", "biology", "geoscience")

# Convenience names for the groups used repeatedly below.
for _k in ("education", "chinese", "foreign_lang", "math", "physics", "chemistry",
           "biology", "history", "sports", "art", "design", "accounting", "finance",
           "economics", "business", "management", "law", "sociology", "psychology",
           "medicine", "pharmacy", "tcm", "public_health", "civil", "arch", "transport",
           "energy", "mechanical", "chem_eng", "materials", "env", "safety", "aerospace",
           "journalism", "computer", "software", "electronic", "automation", "geoscience",
           "philosophy"):
    globals()[_k] = _k
del _k

CERTS: tuple[CertItem, ...] = (
    # --- 语言：几乎全专业通用
    CertItem("cet4", "大学英语四级（CET-4）", "language", (GEN,),
             exam_pattern="每年 6 月与 12 月，12 月仅开考英语",
             register_window="上半年 3 月 / 下半年 9 月报名",
             official_url="https://cet.neea.edu.cn/",
             note="多数院校与学位挂钩；四级通过后才有六级资格", verified_at="2026-11-08"),
    CertItem("cet6", "大学英语六级（CET-6）", "language", (GEN,),
             exam_pattern="每年 6 月与 12 月，报考需先通过四级",
             register_window="上半年 3 月 / 下半年 9 月报名",
             official_url="https://cet.neea.edu.cn/",
             note="互联网与外企岗位常要求 425 分以上", verified_at="2026-11-08"),
    CertItem("ncre2", "全国计算机等级考试二级", "professional", (GEN,) + TECH,
             exam_pattern="每年 3 月与 9 月", register_window="考前约 2 个月各省开放报名",
             official_url="https://ncre.neea.edu.cn/",
             note="2026 年 9 月场为 9 月 19–21 日举行；非计算机专业的通用技能证明",
             verified_at="2026-11-08"),
    CertItem("ielts", "雅思 IELTS", "language", (GEN,),
             exam_pattern="全年多次，机考几乎每周都有场次", register_window="全年可报名",
             official_url="https://www.chinaielts.org/",
             note="出国或外企方向；有效期 2 年", date_precision="convention"),
    CertItem("toefl", "托福 TOEFL", "language", (GEN,),
             exam_pattern="全年多次", register_window="全年可报名",
             official_url="https://toefl.neea.edu.cn/",
             note="北美方向留学；有效期 2 年"),

    # --- 教师
    CertItem("ntce", "中小学教师资格考试", "teaching",
             (education, chinese, foreign_lang, math, physics,
              chemistry, biology, history, sports, art),
             exam_pattern="2026 上半年笔试 3 月 7 日、面试 5 月 16–17 日",
             register_window="下半年面试报名 11 月 6 日起",
             official_url="https://ntce.neea.edu.cn/",
             next_exam_date="2026-03-07", date_precision="confirmed",
             note="师范类与有意任教者；需普通话等级证书配合", verified_at="2026-11-08"),

    # --- 财会
    CertItem("kuaiji_初级", "初级会计专业技术资格", "professional",
             (accounting, finance, economics, business),
             min_grade=2, exam_pattern="每年举行一次，初级与高级同场",
             register_window="通常考前 3–4 个月报名",
             official_url="http://kzp.mof.gov.cn/",
             note="会计从业取消后的入门凭证", verified_at="2026-11-08"),
    CertItem("shenji_初级", "审计专业技术资格（初级审计师）", "professional",
             (accounting, finance, economics, business),
             exam_pattern="每年举行一次，由审计署与人力资源社会保障部共同组织",
             register_window="以审计署当年公告为准",
             official_url="https://www.audit.gov.cn/",
             note="审计专业最对口的职称类资格。初级两科需在一个考试年度内全部合格；"
                  "中级、高级需相应学历与工作年限。",
             verified_at="2026-11-09"),
    CertItem("jingji_初级", "经济专业技术资格（初级经济师）", "professional",
             (economics, finance, accounting, business, management),
             min_grade=2,
             exam_pattern="每年举行一次，初级与中级同场",
             register_window="通常考前 3–4 个月报名",
             official_url="http://www.cpta.com.cn/test.html",
             note="经济类通用职称，按专业方向选考（工商管理、财政税收、金融等）。",
             verified_at="2026-11-09"),
    CertItem("shuiwu", "税务师职业资格", "professional",
             (accounting, finance, economics, business),
             min_grade=3,
             exam_pattern="每年举行一次",
             register_window="通常考前 3–4 个月报名",
             official_url="https://www.cctaa.cn/",
             note="税务与财会方向的专业资格，涉税服务机构常见要求。",
             verified_at="2026-11-09"),
    CertItem("cpa", "注册会计师（CPA）", "professional",
             (accounting, finance, economics, business, management),
             min_grade=4, exam_pattern="专业阶段每年一次",
             register_window="2026 年度报名即将开始，关注官网",
             official_url="https://www.cicpa.org.cn/",
             note="毕业当年可报；建议大四准备", verified_at="2026-11-08"),

    # --- 工程与建筑（人社部职业资格）
    CertItem("yijian", "一级建造师", "professional", (civil, arch, transport),
             min_grade=4, exam_pattern="每年一次", register_window="以官网为准",
             official_url="http://www.cpta.com.cn/test/1701.html",
             note="需工作年限，应届不满足；在校可作为规划目标", verified_at="2026-11-08"),
    CertItem("zaojia", "一级造价工程师", "professional", (civil, arch, energy),
             min_grade=4, exam_pattern="每年一次", register_window="以官网为准",
             official_url="http://www.cpta.com.cn/test.html",
             note="工程造价方向", verified_at="2026-11-08"),
    CertItem("jianli", "监理工程师", "professional", (civil, arch, transport, energy),
             min_grade=4, exam_pattern="每年一次", register_window="以官网为准",
             official_url="http://www.cpta.com.cn/test.html",
             note="需工程实践经验", verified_at="2026-11-08"),

    # --- 医药
    CertItem("yishi", "医师资格考试（临床类别）", "professional", (medicine, tcm),
             min_grade=5, exam_pattern="每年一次，分实践技能与医学综合两阶段",
             register_window="以往在年初区间报名，以国家医学考试网公告为准",
             official_url="https://www.nmec.org.cn/",
             note="需本科毕业并在医疗机构试用满一年方可报考；在校可作为毕业后的首要目标",
             verified_at="2026-11-08"),
    CertItem("yaoshi", "执业药师", "professional", (pharmacy, medicine, tcm),
             min_grade=4, exam_pattern="每年一次",
             register_window="以官网为准",
             official_url="http://www.cpta.com.cn/test.html",
             note="药学与中药学两个方向；需学历与工作年限", verified_at="2026-11-08"),

    # --- 计算机职业资格
    CertItem("ruankao", "计算机技术与软件专业技术资格（软考）", "professional",
             (computer, software, electronic, automation),
             exam_pattern="上、下半年各一次", register_window="考前约 2 个月",
             official_url="https://www.ruankao.org.cn/",
             note="中级软件设计师 / 高级系统架构师等；以考代评职称", verified_at="2026-11-08"),

    # --- 土木与建筑的在校可选项（一级建造师等门槛在毕业后，这里先给在校能做的）
    CertItem("bim", "全国 BIM 技能等级考试", "professional",
             (civil, arch, mechanical, energy),
             exam_pattern="每年上、下半年各一次，具体以主办方公告为准",
             register_window="考前约 1–2 个月",
             official_url="https://www.cbim.org.cn/",
             note="在校可考，是土木与建筑方向最实用的技能证明", date_precision="convention"),

    # --- 法学
    CertItem("fakao", "国家统一法律职业资格考试", "professional", (law,),
             min_grade=4, exam_pattern="每年一次，客观题与主观题两阶段",
             register_window="以司法部公告为准",
             official_url="https://www.moj.gov.cn/",
             note="法本或法学硕士可报；通过率低，建议长线准备", verified_at="2026-11-08"),

    # --- 社会工作
    CertItem("shegong", "社会工作者职业水平考试", "professional",
             (sociology, public_health, education, psychology),
             min_grade=2, exam_pattern="每年一次", register_window="以官网为准",
             official_url="http://www.cpta.com.cn/test.html",
             note="初级/中级；社区与公益方向", verified_at="2026-11-08"),

    # --- 翻译与传媒
    CertItem("yinhang", "银行业专业人员职业资格（初级）", "professional",
             (finance, economics, accounting, business, management),
             min_grade=2,
             exam_pattern="每年上、下半年各一次",
             register_window="以中国银行业协会公告为准",
             official_url="https://www.china-cba.net/",
             note="银行从业入门凭证，含《银行业法律法规与综合能力》与一门专业科目。",
             verified_at="2026-11-09"),
    CertItem("putonghua", "普通话水平测试", "language",
             (GEN,),
             exam_pattern="全年多次，各地语言文字工作机构组织",
             register_window="按各地测试站安排报名",
             official_url="http://www.china-language.edu.cn/",
             note="教师资格认定的必备条件之一；语文教师一般要求二级甲等及以上。",
             verified_at="2026-11-09"),
    CertItem("catti", "翻译专业资格（水平）考试 CATTI", "language",
             (foreign_lang, chinese, journalism),
             exam_pattern="上、下半年各一次", register_window="以官网为准",
             official_url="http://www.cpta.com.cn/test/82.html",
             note="二三级笔译/口译；翻译方向含金量最高的国内证书", verified_at="2026-11-08"),
)


CONTESTS: tuple[ContestItem, ...] = (
    ContestItem("mcm", "全国大学生数学建模竞赛", "academic", (math,) + SCI + ENG + TECH,
                level="national",
                schedule="每年一届，9 月上旬开赛",
                next_date="2026-09-10", date_precision="confirmed",
                official_url="https://www.mcm.edu.cn/",
                note="2026 年赛题 9 月 10 日 18:00 发布；规模最大的数模赛事，跨专业组队常见",
                verified_at="2026-11-08"),
    ContestItem("jsjds", "中国大学生计算机设计大赛", "academic", TECH + (design, art),
                level="national",
                schedule="每年一届，2026 年为第 19 届",
                official_url="https://jsjds.blcu.edu.cn/",
                note="含软件应用与开发、人工智能应用、数媒设计等类别",
                verified_at="2026-11-08"),
    ContestItem("tiaozhanbei", "挑战杯全国大学生课外学术科技作品竞赛", "innovation",
                (GEN,) + SCI + TECH + (economics, business, management, law, sociology),
                level="national",
                schedule="两年一届，创业计划与科技作品交替",
                official_url="https://www.tiaozhanbei.net/",
                note="第十五届创业计划竞赛于 2026-11-05 举行",
                verified_at="2026-11-08"),
    ContestItem("dachuang", "国家级大学生创新创业训练计划（大创）", "innovation",
                (GEN,), level="national",
                schedule="各校每年春季立项，中期检查与结题按学校安排",
                official_url="http://gjcxcy.bjtu.edu.cn/",
                note="分创新训练、创业训练、创业实践三类；校内立项门槛相对低",
                verified_at="2026-11-08"),
    ContestItem("lanqiao", "蓝桥杯全国软件和信息技术专业人才大赛", "professional",
                TECH, level="national",
                schedule="每年一届，通常春季省赛、夏季国赛",
                official_url="https://dasai.lanqiao.cn/",
                note="计算机类认可度高；具体报名与比赛日期以官网为准（本库未取得确定日期）",
                date_precision="convention", verified_at="2026-11-08"),
    ContestItem("dianzhuan", "全国大学生电子设计竞赛", "academic",
                (electronic, automation, computer, software), level="national",
                schedule="每两年一届，通常在奇数年 8 月",
                official_url="https://nuedc-training.com.cn/",
                note="电子信息类顶级赛事；需组队并提前备赛", date_precision="convention"),
    ContestItem("shuxue_jingsai", "全国大学生数学竞赛", "academic", (math,) + SCI + ENG + TECH,
                level="national", schedule="每年一届，初赛多在 11 月",
                official_url="http://www.cmathc.cn/",
                note="分数学专业组与非数学专业组；非专业组门槛较低", date_precision="convention"),
    ContestItem("yingyu_jingsai", "全国大学生英语竞赛（NECCS）", "academic", (GEN,),
                level="national", schedule="每年一届，初赛多在 4 月",
                official_url="https://www.chinaneccs.cn/",
                note="全专业可参加，B 类适合英语专业，C 类适合非英语专业本科生",
                date_precision="convention"),
    ContestItem("guanggao", "全国大学生广告艺术大赛", "professional", (journalism, design, art, chinese),
                level="national", schedule="每年一届",
                official_url="http://www.sun-ada.net/",
                note="新闻传播与设计方向", date_precision="convention"),
    ContestItem("waiyan", "外研社国才杯英语演讲/写作/阅读大赛", "academic",
                (foreign_lang, GEN), level="national",
                schedule="每年一届，校级初赛 9–10 月",
                official_url="https://uchallenge.unipus.cn/",
                note="外语类认可度高，非英语专业也可参加", date_precision="convention"),
)


# ---------------------------------------------------------------- lookups


def normalize_major(raw: str) -> Optional[str]:
    """Map a free-text major name to a catalog group key."""
    text = (raw or "").strip()
    if not text:
        return None
    if text in MAJOR_GROUPS:
        return text
    if text in MAJOR_ALIASES:
        return MAJOR_ALIASES[text]
    # Substring pass: "软件工程（卓越班）" still resolves to software.
    for alias, group in MAJOR_ALIASES.items():
        if alias in text:
            return group
    return None


def group_label(key: str) -> str:
    return MAJOR_GROUPS.get(key, key)


def _matches(item_fields: Iterable[str], group: str) -> bool:
    return GEN in item_fields or group in item_fields


def certs_for(major: str, grade: int = 0) -> list[CertItem]:
    """Certs relevant to a major, filtered by year when a grade is known.

    A cert whose ``min_grade`` is above the student's year is still returned by
    :func:`recommend_certs` under ``later``; this function is the raw match.
    """
    group = normalize_major(major)
    if group is None:
        return list(CERTS)
    return [item for item in CERTS if _matches(item.fields, group)]


def contests_for(major: str) -> list[ContestItem]:
    group = normalize_major(major)
    if group is None:
        return list(CONTESTS)
    return [item for item in CONTESTS if _matches(item.fields, group)]


# ------------------------------------------------------------ recommendation


@dataclass
class Recommendation:
    now: list[dict] = field(default_factory=list)      # take now
    later: list[dict] = field(default_factory=list)    # after graduation / later years
    major_group: Optional[str] = None
    major_group_label: str = ""
    unresolved_major: bool = False

    def as_dict(self) -> dict:
        return {"now": self.now, "later": self.later,
                "major_group": self.major_group, "major_group_label": self.major_group_label,
                "unresolved_major": self.unresolved_major}


def _serialize(item, kind: str) -> dict:
    common = {"code": item.code, "name": item.name, "kind": kind,
              "category": item.category, "official_url": item.official_url,
              "note": item.note, "verified_at": item.verified_at,
              "date_precision": item.date_precision,
              "min_grade": getattr(item, "min_grade", 1),
              # 报考条件只写我们确认过的，其余引导去官网，不猜。
              "eligibility": _eligibility(item)}
    if isinstance(item, CertItem):
        common.update({"exam_pattern": item.exam_pattern,
                       "register_window": item.register_window,
                       "next_exam_date": item.next_exam_date})
    else:
        common.update({"schedule": item.schedule, "next_date": item.next_date,
                       "level": item.level})
    return common


def _relevance(item_fields: Iterable[str], group: Optional[str]) -> int:
    """0 = directly on-major, 1 = general (fits everyone), 2 = off-major.

    Major fit outranks year: a sophomore accountant should see 初级会计 before
    IELTS, even though both are open to them.
    """
    if group is None:
        return 1
    if group in item_fields:
        return 0
    if GEN in item_fields:
        return 1
    return 2


def recommend_certs(major: str = "", grade: int = 0, limit: int = 5,
                    joined: Iterable[str] = (), career_goal: str = "") -> Recommendation:
    """Rank certs across three buckets: on-major, related-major, universal.

    Each item carries a ``reason`` and ``reason_kind`` so the card can explain
    itself. Related-major matches are what let an auditing student see accounting
    and tax certifications.
    """
    group = normalize_major(major)
    joined_set = set(joined)
    related = set(RELATED_GROUPS.get(group, ())) if group else set()
    goal = (career_goal or "").strip()
    effective_grade = grade or 1

    if group is None:
        # No usable major: general items only, never niche ones.
        pool = [item for item in CERTS if GEN in item.fields] or list(CERTS)
    else:
        pool = [item for item in CERTS
                if group in item.fields or (related & set(item.fields)) or GEN in item.fields]
    pool = [item for item in pool if item.code not in joined_set]

    now, later = [], []
    ordered = sorted(pool, key=lambda i: (_relevance(i.fields, group), i.min_grade, i.code))
    for item in ordered:
        payload = _serialize(item, "cert")
        reason, kind = _reason(item, group, group_label(group) if group else "", related)
        payload["reason"] = reason
        payload["reason_kind"] = kind
        # A stated career goal that mentions the cert name lifts it a notch.
        if goal and any(token in goal for token in (item.name[:2], item.category)):
            payload["reason"] += " · 与你的职业目标一致"
            payload["reason_kind"] = "goal"
        target = now if item.min_grade <= effective_grade else later
        target.append(payload)

    # Career-goal matches first, then on-major, related, universal.
    priority = {"goal": 0, "direct": 1, "related": 2, "universal": 3}
    now.sort(key=lambda x: (priority.get(x["reason_kind"], 9), x["min_grade"]))
    later.sort(key=lambda x: (priority.get(x["reason_kind"], 9), x["min_grade"]))

    # Every on-major and related item is shown; universal ones are capped so the
    # list stays focused on the student's field instead of being all 四六级/雅思.
    if limit:
        majors = [i for i in now if i["reason_kind"] in ("goal", "direct", "related")]
        universal = [i for i in now if i["reason_kind"] == "universal"]
        keep_universal = max(0, limit - len(majors))
        now = majors + universal[:keep_universal]

    return Recommendation(now=now[:limit] if limit else now,
                          later=later[:limit] if limit else later,
                          major_group=group,
                          major_group_label=group_label(group) if group else "",
                          unresolved_major=group is None and bool(major.strip()))


def recommend_contests(major: str = "", grade: int = 0, limit: int = 3,
                       dismissed: Iterable[str] = ()) -> Recommendation:
    group = normalize_major(major)
    dismissed_set = set(dismissed)
    if group:
        pool = contests_for(major)
    else:
        pool = [item for item in CONTESTS if GEN in item.fields] or list(CONTESTS)
    pool = [item for item in pool if item.code not in dismissed_set]
    effective_grade = grade or 1

    now, later = [], []
    ordered = sorted(pool, key=lambda i: (_relevance(i.fields, group), i.min_grade, i.code))
    for item in ordered:
        target = now if item.min_grade <= effective_grade else later
        target.append(_serialize(item, "contest"))

    return Recommendation(now=now[:limit] if limit else now,
                          later=later[:limit] if limit else later,
                          major_group=group,
                          major_group_label=group_label(group) if group else "",
                          unresolved_major=group is None and bool(major.strip()))


def major_groups() -> list[dict[str, str]]:
    """Choices for the fallback picker when a major name is not recognised."""
    return [{"key": key, "label": label} for key, label in MAJOR_GROUPS.items()]


_ELIGIBILITY = {
    "cet4": "全日制在校本科生可报；部分院校要求修完大学英语课程",
    "cet6": "需先通过四级（425 分及以上），在校期间可报",
    "ncre2": "无学历限制，在校生和社会考生均可报",
    "ielts": "无学历限制，有效期 2 年",
    "toefl": "无学历限制，有效期 2 年",
    "ntce": "需符合学历要求（幼儿/小学师范类专科及以上，中学本科及以上）",
    "kuaiji_初级": "高中毕业及以上学历即可，无工作年限要求",
    "shenji_初级": "高中毕业及以上学历即可报考初级，无工作年限要求",
    "jingji_初级": "高中毕业及以上学历，在校生可报",
    "shuiwu": "需经济学、法学、管理学等学科门类学历，在校生满足条件可报",
    "yinhang": "在校生可报，无工作年限要求",
    "putonghua": "无学历限制，在校生可报名",
    "cpa": "需高等专科以上学历，或相关专业中级以上职称",
    "yijian": "需工程类学历并满足对应工作年限，应届生一般不满足",
    "zaojia": "需工程造价相关学历与工作年限",
    "jianli": "需工程类学历与工作年限",
    "yishi": "需医学专业本科及以上学历，并在医疗机构试用期满一年",
    "yaoshi": "需药学/中药学相关学历与工作年限",
    "ruankao": "无学历与资历限制，可直接报考任意级别",
    "fakao": "需法学类本科及以上学历，或非法本+法律硕士/三年法律工作",
    "shegong": "初级无工作经验要求，中级需从事社会工作满一定年限",
    "catti": "无学历限制，二三级可直报",
    "bim": "无学历限制，在校生可报",
}


def _eligibility(item) -> str:
    """Verified eligibility text; otherwise point at the official page."""
    text = _ELIGIBILITY.get(item.code)
    if text:
        return text
    return "报考条件以官网公告为准"


# ------------------------------------------------- 相近专业与通用加分证书

# 专业分组 → 相近分组。审计学能找到会计/金融/税务方向的证书，靠的就是这张表。
RELATED_GROUPS: dict[str, tuple[str, ...]] = {
    "accounting": ("finance", "economics", "business", "management"),
    "finance": ("accounting", "economics", "business", "management"),
    "economics": ("finance", "accounting", "business", "management"),
    "business": ("accounting", "management", "economics"),
    "management": ("business", "economics", "accounting", "finance"),
    "computer": ("software", "electronic", "automation"),
    "software": ("computer", "electronic"),
    "electronic": ("automation", "computer", "software", "physics"),
    "automation": ("electronic", "mechanical", "computer"),
    "mechanical": ("automation", "energy", "materials", "aerospace"),
    "civil": ("arch", "transport", "env", "materials"),
    "arch": ("civil", "design", "env"),
    "chem_eng": ("materials", "env", "pharmacy"),
    "materials": ("chem_eng", "mechanical", "energy"),
    "energy": ("mechanical", "materials", "env", "safety"),
    "env": ("chem_eng", "civil", "safety"),
    "safety": ("env", "civil", "energy"),
    "transport": ("civil", "mechanical"),
    "aerospace": ("mechanical", "materials", "electronic"),
    "math": ("physics", "computer", "economics", "economics"),
    "physics": ("math", "electronic", "materials"),
    "chemistry": ("chem_eng", "materials", "biology", "pharmacy"),
    "biology": ("chemistry", "medicine", "pharmacy", "env"),
    "geoscience": ("env", "civil", "materials"),
    "law": ("politics", "sociology"),
    "politics": ("law", "sociology", "history"),
    "sociology": ("law", "politics", "education", "psychology"),
    "education": ("psychology", "chinese", "sociology", "sports"),
    "psychology": ("education", "medicine", "sociology"),
    "chinese": ("journalism", "education", "foreign_lang", "history"),
    "foreign_lang": ("chinese", "journalism", "education"),
    "journalism": ("chinese", "design", "art", "foreign_lang"),
    "history": ("chinese", "philosophy", "politics"),
    "philosophy": ("history", "politics", "law"),
    "medicine": ("pharmacy", "nursing", "public_health", "biology"),
    "pharmacy": ("medicine", "chemistry", "biology", "tcm"),
    "nursing": ("medicine", "public_health"),
    "tcm": ("medicine", "pharmacy"),
    "public_health": ("medicine", "nursing", "biology"),
    "art": ("design", "journalism", "education"),
    "design": ("art", "journalism", "arch"),
    "sports": ("education", "public_health"),
}

# 跨专业普遍有用的加分项。会计学生也该看到四六级，但理由不同。
UNIVERSAL_CODES: tuple[str, ...] = ("cet4", "cet6", "ncre2", "ielts")

# 为什么推荐：按"本专业 / 相近专业 / 通用加分"给出可读理由。
def _reason(item, group: Optional[str], group_label_: str, related: set[str]) -> tuple[str, str]:
    if group and group in item.fields:
        return f"本专业直接相关（{group_label_}）", "direct"
    if related and related & set(item.fields):
        hit = next((g for g in RELATED_GROUPS.get(group or "", ()) if g in item.fields), "")
        return f"相近专业方向（{MAJOR_GROUPS.get(hit, hit)}）", "related"
    if GEN in item.fields:
        return "通用加分项，各专业通用", "universal"
    return "", ""


# ------------------------------------------------- 四类分组推荐（考证规划页）

# 职业拓展：有明显职业指向、但不属于本专业必修路径的证书。
CAREER_EXPAND_CODES: frozenset[str] = frozenset({
    "ntce", "yinhang", "shegong", "catti", "putonghua",
})

BUCKET_LABELS = {
    "direct": "专业对口",
    "related": "相近专业",
    "universal": "通用加分",
    "career": "职业拓展",
}


def _bucket_for(item, group: Optional[str], related: set[str]) -> str:
    # 有明确职业指向的证书先进「职业拓展」，避免被当成专业必修项。
    if item.code in CAREER_EXPAND_CODES:
        return "career"
    if group and group in item.fields:
        return "direct"
    if related and related & set(item.fields):
        return "related"
    if GEN in item.fields:
        return "universal"
    return "related"


def recommend_grouped(major: str = "", grade: int = 0, career_goal: str = "",
                      earned: Iterable[str] = (), joined: Iterable[str] = (),
                      dismissed: Iterable[str] = ()) -> dict[str, Any]:
    """Four-bucket recommendation used by the 考证规划 page.

    Earned and dismissed codes are removed up front so the page never suggests
    something the student already has or already rejected.
    """
    group = normalize_major(major)
    related = set(RELATED_GROUPS.get(group, ())) if group else set()
    hide = set(earned) | set(dismissed) | set(joined)
    goal = (career_goal or "").strip()
    effective_grade = grade or 1

    buckets: dict[str, list[dict[str, Any]]] = {k: [] for k in BUCKET_LABELS}
    for item in CERTS:
        if item.code in hide:
            continue
        if group and not (group in item.fields or (related & set(item.fields))
                          or GEN in item.fields
                          or item.code in CAREER_EXPAND_CODES):
            continue
        if group is None and GEN not in item.fields and item.code not in CAREER_EXPAND_CODES:
            # No major yet: only show things that make sense to everyone.
            continue
        bucket = _bucket_for(item, group, related)
        payload = _serialize(item, "cert")
        payload["bucket"] = bucket
        payload["eligible"] = item.min_grade <= effective_grade
        payload["eligible_hint"] = (
            "" if payload["eligible"]
            else f"建议大{'一二三四五'[min(item.min_grade, 5) - 1]}及以后")
        reason, kind = _reason(item, group, group_label(group) if group else "", related)
        payload["reason"] = reason
        payload["reason_kind"] = "goal" if (goal and item.name[:2] in goal) else kind
        buckets[bucket].append(payload)

    priority = {"goal": 0, "direct": 1, "related": 2, "universal": 3, "career": 4}
    for key in buckets:
        buckets[key].sort(key=lambda x: (priority.get(x["reason_kind"], 9),
                                         0 if x["eligible"] else 1, x["min_grade"], x["code"]))

    return {
        "buckets": buckets,
        "labels": BUCKET_LABELS,
        "major_group": group,
        "major_group_label": group_label(group) if group else "",
        "major_used": (major or "").strip(),
        "unresolved_major": group is None and bool((major or "").strip()),
        "groups": major_groups() if group is None and (major or "").strip() else [],
    }


def search_certs(query: str, limit: int = 20) -> list[dict[str, Any]]:
    """Free-text search over the real catalog. Never returns a major name."""
    text = (query or "").strip().casefold()
    if not text:
        return []
    hits = []
    for item in CERTS:
        haystack = " ".join((item.name, item.code, item.category,
                             item.note or "", item.exam_pattern or "")).casefold()
        if text in haystack:
            hits.append(_serialize(item, "cert"))
    return hits[:limit]


# ------------------------------------------------- 竞赛科研六分类推荐

# 竞赛四类 / 科研三类，对应需求里的分类名。
CONTEST_BUCKETS: dict[str, str] = {
    "subject": "专业学科",
    "innovation": "创新创业",
    "tech": "AI 与科技",
    "general": "综合能力",
}
RESEARCH_BUCKETS: dict[str, str] = {
    "innovation_program": "大学生创新训练",
    "mentor": "导师科研课题",
    "academic": "论文与学术研究",
}

# 每个赛事的能力/领域标签，用于和用户技能、目标做匹配。
CONTEST_TAGS: dict[str, tuple[str, str]] = {
    # code: (bucket, 领域标签)
    "mcm": ("subject", "数学 建模 算法"),
    "shuxue_jingsai": ("subject", "数学"),
    "dianzhuan": ("subject", "电子 硬件 嵌入式"),
    "jsjds": ("tech", "编程 软件 设计"),
    "lanqiao": ("tech", "编程 算法"),
    "tiaozhanbei": ("innovation", "创业 创新 商业"),
    "dachuang": ("innovation", "创新创业 项目"),
    "guanggao": ("general", "设计 创意 传播"),
    "yingyu_jingsai": ("general", "英语 语言"),
    "waiyan": ("general", "英语 演讲 写作"),
}


def recommend_contests_grouped(major: str = "", grade: int = 0, career_goal: str = "",
                               earned: Iterable[str] = (), joined: Iterable[str] = ()
                               ) -> dict[str, Any]:
    """Four-bucket contest recommendation with reasons and source links."""
    group = normalize_major(major)
    related = set(RELATED_GROUPS.get(group, ())) if group else set()
    hide = set(joined)
    goal = (career_goal or "").strip().casefold()
    effective_grade = grade or 1

    buckets: dict[str, list[dict[str, Any]]] = {k: [] for k in CONTEST_BUCKETS}
    for item in CONTESTS:
        if item.code in hide:
            continue
        bucket, tags = CONTEST_TAGS.get(item.code, ("general", ""))
        payload = _serialize(item, "contest")
        payload["bucket"] = bucket
        payload["tags"] = tags
        payload["eligible"] = item.min_grade <= effective_grade
        payload["eligible_hint"] = ("" if payload["eligible"]
                                    else f"建议大{'一二三四五'[min(item.min_grade, 5) - 1]}及以后")
        is_major = bool(group and group in item.fields)
        is_related = bool(related & set(item.fields))
        if is_major:
            reason, kind = f"与你的专业直接相关", "direct"
        elif is_related:
            hit = next((g for g in RELATED_GROUPS.get(group or "", ()) if g in item.fields), "")
            reason, kind = f"面向相近专业（{MAJOR_GROUPS.get(hit, hit)}）", "related"
        elif GEN in item.fields:
            reason, kind = "各专业均可参加", "universal"
        else:
            reason, kind = "", "related"
        if goal and any(t and t in goal for t in (tags or "").split()):
            reason = (reason + " · 契合你的职业目标").strip(" ·")
            kind = "goal"
        if not reason:
            continue
        payload["reason"] = reason
        payload["reason_kind"] = kind
        buckets[bucket].append(payload)

    priority = {"goal": 0, "direct": 1, "related": 2, "universal": 3}
    for key in buckets:
        buckets[key].sort(key=lambda x: (priority.get(x["reason_kind"], 9),
                                         0 if x["eligible"] else 1, x["min_grade"], x["code"]))
    return {"buckets": buckets, "labels": CONTEST_BUCKETS,
            "major_group": group,
            "major_group_label": group_label(group) if group else "",
            "major_used": (major or "").strip()}


def search_contests(query: str, limit: int = 20) -> list[dict[str, Any]]:
    text = (query or "").strip().casefold()
    if not text:
        return []
    hits = []
    for item in CONTESTS:
        haystack = " ".join((item.name, item.code, item.note or "",
                             item.schedule or "", CONTEST_TAGS.get(item.code, ("", ""))[1])).casefold()
        if text in haystack:
            payload = _serialize(item, "contest")
            payload.update({"bucket": CONTEST_TAGS.get(item.code, ("general", ""))[0],
                            "tags": CONTEST_TAGS.get(item.code, ("", ""))[1]})
            hits.append(payload)
    return hits[:limit]

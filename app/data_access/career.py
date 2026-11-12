"""Career directions and role requirements, mapped from major groups.

Provenance rules, same as everywhere else in this codebase:

* ``requirements`` lists skills we are willing to state. They come from widely
  published role descriptions, not from a single scraped JD, so they are marked
  ``convention`` rather than pretending to be one company's wording.
* ``job_boards`` points at real, public campus-recruiting entrances. We do NOT
  store live postings: a scraped listing is out of date within days and we have
  no licence to redistribute it. Students click through and apply themselves.
* Nothing here names a specific opening, salary or deadline.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Optional


@dataclass(frozen=True)
class Role:
    code: str
    title: str
    family: str                  # 职业族
    fields: tuple[str, ...]      # 对口专业分组
    summary: str
    skills: tuple[tuple[str, int], ...]   # (技能, 目标等级 0-5)
    keywords: tuple[str, ...] = ()
    verified_at: str = "2026-11-10"


ROLES: tuple[Role, ...] = (
    # ---------------------------------------------------------------- 技术
    Role("backend", "后端开发工程师", "技术研发",
         ("computer", "software", "electronic", "automation", "math"),
         "负责服务端逻辑、接口与数据存储，是互联网产品的地基。",
         (("编程语言", 4), ("数据结构与算法", 4), ("数据库", 4),
          ("系统设计", 3), ("工程实践", 3))),
    Role("frontend", "前端开发工程师", "技术研发",
         ("computer", "software", "design", "electronic"),
         "负责网页与客户端界面实现，兼顾交互体验与性能。",
         (("HTML/CSS/JS", 4), ("框架使用", 4), ("工程化", 3),
          ("交互与视觉", 3), ("性能优化", 2))),
    Role("algorithm", "算法工程师", "技术研发",
         ("computer", "software", "math", "automation", "electronic"),
         "用机器学习/优化方法解决业务问题，对数学与工程能力要求都高。",
         (("数学基础", 5), ("编程语言", 4), ("机器学习", 4),
          ("数据处理", 4), ("论文阅读", 3))),
    Role("data_analyst", "数据分析师", "数据与产品",
         ("math", "economics", "accounting", "finance", "business",
          "computer", "management", "sociology"),
         "从业务数据中提炼结论，支撑决策。",
         (("SQL", 4), ("统计分析", 4), ("可视化", 3),
          ("业务理解", 4), ("表达沟通", 3))),
    Role("test_engineer", "测试开发工程师", "技术研发",
         ("computer", "software", "electronic"),
         "保障产品质量，编写自动化测试并定位缺陷。",
         (("编程语言", 3), ("测试理论", 4), ("自动化框架", 3),
          ("问题定位", 4), ("细致耐心", 3))),
    # ---------------------------------------------------------------- 产品/运营
    Role("product_manager", "产品经理", "产品与运营",
         ("computer", "software", "business", "management", "design",
          "psychology", "journalism", "economics"),
         "定义产品做什么、为谁做，串联设计、研发与运营。",
         (("需求分析", 4), ("原型设计", 3), ("数据分析", 3),
          ("沟通协调", 4), ("行业理解", 3))),
    Role("operations", "运营专员", "产品与运营",
         ("journalism", "business", "management", "chinese",
          "foreign_lang", "design", "economics"),
         "通过内容、活动与用户运营推动产品增长。",
         (("内容策划", 4), ("数据分析", 3), ("用户洞察", 3),
          ("文案表达", 4), ("执行力", 4))),
    # ---------------------------------------------------------------- 财会/金融
    Role("auditor", "审计助理", "财会金融",
         ("accounting", "finance", "economics", "business"),
         "在会计师事务所或内审部门执行审计程序、编制工作底稿。",
         (("会计准则", 4), ("审计方法", 4), ("Excel 与数据处理", 4),
          ("沟通与文档", 3), ("职业怀疑", 3))),
    Role("accountant", "财务会计", "财会金融",
         ("accounting", "finance", "business", "economics"),
         "负责账务处理、报表编制与税务申报。",
         (("会计准则", 4), ("财务软件", 3), ("税法", 3),
          ("细致严谨", 4), ("Excel", 4))),
    Role("financial_analyst", "金融分析师", "财会金融",
         ("finance", "economics", "accounting", "math", "business"),
         "做行业与公司研究，输出投资判断。",
         (("财务分析", 4), ("估值建模", 4), ("行业研究", 3),
          ("数据处理", 3), ("报告写作", 3))),
    Role("tax_consultant", "税务顾问", "财会金融",
         ("accounting", "finance", "economics", "business"),
         "为企业提供税务合规与筹划建议。",
         (("税法", 5), ("会计准则", 3), ("沟通表达", 3),
          ("政策跟踪", 3), ("文档能力", 3))),
    Role("banker", "银行客户经理", "财会金融",
         ("finance", "economics", "accounting", "business", "management"),
         "维护客户关系、推广金融产品并管理信贷风险。",
         (("金融产品知识", 4), ("沟通销售", 4), ("风险识别", 3),
          ("客户维护", 3), ("合规意识", 3))),
    # ---------------------------------------------------------------- 工程
    Role("civil_engineer", "土建工程师", "工程技术",
         ("civil", "arch", "transport", "materials"),
         "负责施工现场技术管理与质量安全。",
         (("施工技术", 4), ("图纸识读", 4), ("规范标准", 3),
          ("现场协调", 3), ("安全知识", 3))),
    Role("mechanical_engineer", "机械设计工程师", "工程技术",
         ("mechanical", "automation", "materials", "energy", "aerospace"),
         "负责机械结构设计、选型与验证。",
         (("CAD 建模", 4), ("机械原理", 4), ("材料与工艺", 3),
          ("公差配合", 3), ("问题分析", 3))),
    Role("electronics_engineer", "硬件工程师", "工程技术",
         ("electronic", "automation", "computer", "physics"),
         "负责电路设计、调试与硬件验证。",
         (("电路基础", 4), ("PCB 设计", 4), ("嵌入式", 3),
          ("调试测量", 4), ("问题定位", 3))),
    # ---------------------------------------------------------------- 教育/公职
    Role("teacher", "中学教师", "教育与公职",
         ("education", "chinese", "foreign_lang", "math", "physics",
          "chemistry", "biology", "history", "sports", "art"),
         "承担学科教学、班主任工作与教研任务。",
         (("学科知识", 5), ("教学法", 4), ("表达能力", 4),
          ("班级管理", 3), ("教育学心理学", 3))),
    Role("civil_servant", "公务员", "教育与公职",
         ("law", "politics", "sociology", "management", "economics",
          "chinese", "history", "education"),
         "在党政机关从事行政、政策与公共服务工作。",
         (("行政职业能力", 4), ("申论写作", 4), ("政策理解", 3),
          ("沟通协调", 3), ("抗压能力", 3))),
    Role("researcher", "科研人员", "教育与公职",
         ("math", "physics", "chemistry", "biology", "geoscience",
          "materials", "medicine", "pharmacy"),
         "在高校或研究院所从事科学研究。",
         (("领域基础", 5), ("实验/建模能力", 4), ("论文阅读", 5),
          ("学术写作", 4), ("英文能力", 4))),
    # ---------------------------------------------------------------- 设计/传媒
    Role("designer", "UI/UX 设计师", "设计传媒",
         ("design", "art", "computer", "journalism", "psychology", "arch"),
         "负责产品界面与体验设计。",
         (("视觉设计", 4), ("交互设计", 4), ("设计工具", 4),
          ("用户研究", 3), ("表达能力", 3))),
    Role("editor_media", "内容编辑/记者", "设计传媒",
         ("journalism", "chinese", "history", "foreign_lang", "philosophy"),
         "负责选题、采写与内容产出。",
         (("写作能力", 5), ("采访沟通", 4), ("选题判断", 3),
          ("事实核查", 4), ("新媒体工具", 3))),
    Role("translator", "翻译/本地化", "设计传媒",
         ("foreign_lang", "chinese", "journalism"),
         "负责笔译、口译或产品本地化。",
         (("外语水平", 5), ("中文表达", 4), ("领域知识", 3),
          ("术语管理", 3), ("CAT 工具", 3))),
    # ---------------------------------------------------------------- 医药
    Role("clinician", "临床医生", "医疗卫生",
         ("medicine", "tcm", "public_health"),
         "在医疗机构从事临床诊疗。",
         (("临床医学知识", 5), ("执业资格", 5), ("沟通共情", 4),
          ("临床思维", 4), ("抗压能力", 4))),
    Role("nurse", "护理岗", "医疗卫生",
         ("nursing", "public_health", "medicine"),
         "负责临床护理与患者照护。",
         (("护理操作", 5), ("病情观察", 4), ("沟通共情", 4),
          ("应急处理", 4), ("体力耐受", 3))),
)


@dataclass(frozen=True)
class JobBoard:
    """A real, public campus-recruiting entrance. Not a live listing."""
    name: str
    url: str
    covers: str
    note: str = ""


JOB_BOARDS: tuple[JobBoard, ...] = (
    JobBoard("国家大学生就业服务平台", "https://www.ncss.cn/",
             "全国高校校招、实习与就业政策", "教育部主办，官方渠道"),
    JobBoard("实习僧", "https://www.shixiseng.com/", "实习岗位", "面向在校生"),
    JobBoard("BOSS 直聘", "https://www.zhipin.com/", "社招与校招", "需注册登录"),
    JobBoard("牛客网校招", "https://www.nowcoder.com/", "互联网校招与笔试",
             "技术岗真题与内推信息较多"),
)


def resolve_role(code: str) -> Optional[Role]:
    return next((r for r in ROLES if r.code == code), None)


def roles_for_group(group: Optional[str], limit: int = 0) -> list[Role]:
    if group is None:
        return list(ROLES)[:limit] if limit else list(ROLES)
    hits = [r for r in ROLES if group in r.fields]
    return hits[:limit] if limit else hits


def recommend_roles(*, major_group: Optional[str], skills: Optional[dict] = None,
                    career_goal: str = "", interests: Iterable[str] = (),
                    limit: int = 2) -> dict:
    """Score roles for a student, returning two visible plus a folded rest.

    Score components: major fit, goal keyword hit, interest keyword hit, and how
    much of the role's skill list the student already meets.
    """
    skills = {k: int(v) for k, v in (skills or {}).items() if v is not None}
    goal = (career_goal or "").strip()
    interest_text = " ".join(str(i) for i in interests if i)
    scored = []
    for role in ROLES:
        score = 0
        reasons = []
        if major_group and major_group in role.fields:
            score += 50
            reasons.append("与你所学专业对口")
        if goal and (role.title in goal or any(k in goal for k in role.keywords or ())):
            score += 40
            reasons.append("符合你的职业目标")
        if interest_text and any(k in interest_text for k in role.keywords or ()):
            score += 15
            reasons.append("和你的兴趣相关")
        if skills:
            total = len(role.skills) or 1
            met = sum(1 for name, need in role.skills if skills.get(name, 0) >= need)
            score += int(30 * met / total)
            if met:
                reasons.append(f"已具备 {met}/{total} 项核心能力")
        if not reasons:
            continue
        scored.append({
            "code": role.code, "title": role.title, "family": role.family,
            "summary": role.summary, "score": score,
            "reason": "，".join(reasons),
            "skills": [{"name": n, "target": t} for n, t in role.skills],
            "verified_at": role.verified_at,
        })
    scored.sort(key=lambda x: (-x["score"], x["code"]))
    return {"now": scored[:limit], "rest": scored[limit:]}


def skill_gap(role_code: str, skills: Optional[dict] = None) -> dict:
    """Compare a role's target levels with what the student reports."""
    role = resolve_role(role_code)
    if role is None:
        raise ValueError("没有这个职业方向")
    skills = {k: int(v) for k, v in (skills or {}).items() if v is not None}
    rows = []
    for name, target in role.skills:
        current = skills.get(name, 0)
        gap = max(0, target - current)
        rows.append({"name": name, "current": current, "target": target,
                     "gap": gap,
                     "level": "已达标" if gap == 0 else ("差距较小" if gap <= 1 else "重点补齐")})
    rows.sort(key=lambda r: (-r["gap"], r["name"]))
    total_gap = sum(r["gap"] for r in rows)
    return {"role": {"code": role.code, "title": role.title, "family": role.family},
            "rows": rows, "total_gap": total_gap,
            "focus": [r["name"] for r in rows if r["gap"] > 0][:3]}


def boards_for(role_code: str = "") -> list[dict]:
    """Public entrances a student can apply through themselves."""
    return [{"name": b.name, "url": b.url, "covers": b.covers, "note": b.note,
             "verified_at": "2026-11-10"} for b in JOB_BOARDS]

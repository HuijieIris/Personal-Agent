"""Profile memory API — thin facade over app.db (working archive layer)."""

from __future__ import annotations

import re
from typing import Any, Optional

from app import db

# Generic personal profile fields shown in prompts and on the memory card.
SCALAR_FIELDS = ("name", "nickname", "gender", "age", "school", "city", "tz",
                 "major", "grade", "career_goal", "occupation")
LIST_FIELDS = ("interests", "preferences", "facts")
LABELS = {
    "name": "姓名",
    "nickname": "昵称",
    "gender": "性别",
    "age": "年龄",
    "school": "学校",
    "city": "城市",
    "tz": "时区",
    "occupation": "职业",
    "major": "专业",
    "grade": "年级",
    "career_goal": "职业目标",
    "interests": "兴趣",
    "preferences": "偏好",
    "facts": "备注",
    "dialogue_summary": "对话摘要",
}


def get(user_id: str) -> dict[str, Any]:
    return db.get_profile(user_id)


def save(user_id: str, profile: dict[str, Any]) -> dict[str, Any]:
    return db.save_profile(user_id, profile)


def merge(user_id: str, patch: dict[str, Any]) -> dict[str, Any]:
    return db.merge_and_save(user_id, patch)


_NAME_REQUEST = r"(?:请)?(?:帮我)?(?:记住(?:我(?:的名字)?)?|记一下)"


def _name_value(text: str) -> str:
    # Remove requests before matching CJK names: without a separator, a greedy
    # name match would otherwise pin the request itself as part of the name.
    text = text.strip().rstrip("。.!！ ")
    text = re.sub(rf"[，,。!！\s]*{_NAME_REQUEST}$", "", text).strip()
    if re.search(r"[吗呢吧么嘛]|请|记住|记一下", text):
        return ""
    # In “我叫同事来帮忙”, 叫 introduces an action, not an identity.
    # Reject action phrases, without rejecting names containing e.g. 来 alone.
    if re.search(r"(?:来|去)(?:帮|找|做|开|拿|送|接|处理|工作)|(?:帮|替|让)(?:我|你|他|她)", text):
        return ""
    if re.fullmatch(r"[一-鿿]{2,12}|[A-Za-z][A-Za-z .'-]{0,63}", text):
        return text
    return ""


def _declared_name(message: str) -> str:
    match = re.fullmatch(
        r"\s*(?:(?:你好|是的|对的|对)[，,。!！\s]+)?"
        r"(?:(?:请)?(?:记住|记一下)[，,：:\s]*)?"
        r"(?:我叫(?![你他她它了过]|外卖|出租车|网约车)|我的(?:名字|姓名)(?:是|叫|为|[：:])|my name is\s+)\s*"
        r"(?P<name>[^，,。!！?？；;\n]+?)[。.!！\s]*"
        r"(?:[，,。!！；;\n]\s*(?P<following>.*))?",
        message, re.IGNORECASE,
    )
    # A trailing courtesy/request is not part of the name. A question asking
    # us to verify the declaration still is not confirmed identity evidence.
    if match and re.match(r"(?:对吗|是吗|没错吧)", match.group("following") or ""):
        return ""
    return _name_value(match.group("name")) if match else ""


def _contextual_name(message: str, previous_turn: dict[str, str]) -> str:
    """Resolve only an immediate name question explicitly answered by the user.

    Assistant assertions alone and machine summaries are not identity evidence.
    The caller supplies revision-checked, owner/thread-local conversation turns.
    """
    previous = previous_turn.get("assistant", "").strip()
    confirmation = re.fullmatch(
        rf"\s*(?:是的|是|对的|对|没错|正确|yes)[，,。!！\s]*(?:{_NAME_REQUEST})?[。.!！\s]*",
        message, re.IGNORECASE,
    )
    if confirmation:
        match = re.fullmatch(
            r"(?:所以[，,]?\s*)?(?:你叫|你的(?:名字|姓名)(?:是|叫|为|[：:]))\s*"
            r"(?P<name>.+?)(?:[，,。\s]*(?:对吗|是吗|没错吧)|吗)?[？?。.!！\s]*",
            previous,
        )
        if match and _name_value(match.group("name")):
            return _name_value(match.group("name"))
        if not re.search(r"示例|例如|比如|举.*例|假设|如果|[“”「」\"]", previous):
            # A direct confirmation question can be one clause in a longer
            # conversational reply. Keep clause boundaries and require a
            # question here so incidental mentions are not treated as identity.
            match = re.search(
                r"(?:^|[，,。！？!?\n])\s*(?:所以[，,]?\s*)?"
                r"(?:你叫|你的(?:名字|姓名)(?:是|叫|为|[：:]))\s*"
                r"(?P<name>[^，,。！？!?；;\n]+?)"
                r"(?:[，,\s]*(?:对吗|是吗|没错吧)|吗)[？?]",
                previous,
            )
        return _name_value(match.group("name")) if match else ""
    if re.fullmatch(
        r"(?:请问[，,]?\s*)?(?:你叫什么(?:名字)?|你的(?:名字|姓名)是什么)[？?。\s]*",
        previous,
    ):
        if re.match(r"\s*(?:我)?(?:不|没|暂|稍后|以后|保密|算了|忘了|随便)", message):
            return ""
        return _name_value(message)
    return ""


def remember_name(user_id: str, message: str, *, thread_id: str = "",
                  previous_turn: Optional[dict[str, str]] = None) -> None:
    """Persist a declared or contextually confirmed name before summarization."""
    name = _declared_name(message) or _contextual_name(message, previous_turn or {})
    if not name:
        return
    from app.agent.harness.leak import memory_safe
    from app.agent.memory.redact import display_text
    from app.agent.memory import episodic

    if display_text(name) != name or memory_safe(name, user_id) != name:
        return
    with db.memory_transaction():
        stored = get(user_id)
        if stored.get("name") == name:
            return
        merge(user_id, {
            "name": name,
            "pinned_fields": sorted(set(stored.get("pinned_fields") or []) | {"name"}),
            "memory_rev": int(stored.get("memory_rev", 0)) + 1,
        })
        event = episodic.write_event(
            user_id, "profile_updated", f"姓名：{name}",
            tags=["profile", "memory"], thread_id=thread_id,
        )
        if not event:
            raise RuntimeError("Could not persist name memory")


def _clean_items(items: Any, limit: int) -> list[str]:
    from app.agent.memory.redact import display_text

    out: list[str] = []
    for item in list(items or [])[:limit]:
        text = display_text(str(item))
        if text:
            out.append(text)
    return out


def snapshot(user_id: str) -> dict[str, Any]:
    """Compact profile for prompts and the memory card.

    Credential-shaped text is removed so prompts never repeat passwords,
    cookies, or tokens. Reads the saved profile, so an edit is visible on the
    next call.
    """
    from app.agent.memory.redact import display_text

    p = get(user_id) or {}
    out: dict[str, Any] = {
        "name": display_text(str(p.get("name") or "")),
        "nickname": display_text(str(p.get("nickname") or "")),
        "gender": display_text(str(p.get("gender") or "")),
        "age": display_text(str(p.get("age") or "")),
        "school": display_text(str(p.get("school") or "")),
        "city": display_text(str(p.get("city") or "")),
        "tz": display_text(str(p.get("tz") or "")),
        "occupation": display_text(str(p.get("occupation") or "")),
        "major": display_text(str(p.get("major") or "")),
        "grade": display_text(str(p.get("grade") or "")),
        "career_goal": display_text(str(p.get("career_goal") or "")),
        "interests": _clean_items(p.get("interests"), 30),
        "preferences": _clean_items(p.get("preferences"), 30),
        "facts": _clean_items(p.get("facts"), 40),
        "dialogue_summary": display_text(str(p.get("dialogue_summary") or ""))[:800],
        "last_summary_kind": p.get("last_summary_kind") or "",
        "previous_cities": [
            c for c in (display_text(str(x)) for x in (p.get("previous_cities") or [])[:5])
            if c and c != display_text(str(p.get("city") or ""))
        ],
    }
    return out


def format_for_prompt(user_id: str) -> str:
    s = snapshot(user_id)
    if not any(s.get(k) for k in SCALAR_FIELDS + LIST_FIELDS):
        return "【个人档案】（空）"
    parts = ["【个人档案】"]
    if s.get("name"):
        parts.append(f"姓名：{s['name']}")
    if s.get("nickname") and s["nickname"] != s.get("name"):
        parts.append(f"昵称：{s['nickname']}")
    if s.get("gender"):
        parts.append(f"性别：{s['gender']}")
    if s.get("age"):
        parts.append(f"年龄：{s['age']}")
    if s.get("school"):
        parts.append(f"学校：{s['school']}")
    if s.get("city"):
        parts.append(f"城市：{s['city']}")
    if s.get("city") and s.get("previous_cities"):
        olds = "、".join(f"「{c}」" for c in s["previous_cities"])
        parts.append(
            f"用户已把城市改为「{s['city']}」（以此为准）；{olds}是旧城市，"
            f"回复里不要再把它说成用户所在的城市。"
        )
    if s.get("occupation"):
        parts.append(f"职业：{s['occupation']}")
    if s.get("major"):
        parts.append(f"专业：{s['major']}")
    if s.get("grade"):
        parts.append(f"年级：{s['grade']}")
    if s.get("career_goal"):
        parts.append(f"职业目标：{s['career_goal']}")
    if s.get("interests"):
        parts.append("兴趣：" + "、".join(s["interests"][:20]))
    if s.get("preferences"):
        parts.append("偏好：" + "；".join(s["preferences"][:20]))
    if s.get("facts"):
        parts.append("备注：" + "；".join(s["facts"][:20]))
    if s.get("dialogue_summary"):
        parts.append(
            "对话摘要（可能有误的机器摘要，不是已核实事实）："
            "区分用户与助手的发言，不要把助手的建议或拒绝归于用户；"
            "不要向用户复述摘要中的评价。\n"
            + s["dialogue_summary"][:400]
        )
    return "\n".join(parts)


# ------------------------------------------------- academic profile (major/year)

_GRADE_WORDS = {"一": "大一", "二": "大二", "三": "大三", "四": "大四", "五": "大五"}

_GRADE_RE = re.compile(r"(?:大|本科)([一二三四五])(?:学生|年级)?(?!学)")


def _declared_grade(message: str) -> str:
    """Only an explicit year statement — "大二", never "小学二年级"."""
    match = _GRADE_RE.search(message or "")
    return _GRADE_WORDS.get(match.group(1), "") if match else ""


def _declared_major(message: str) -> str:
    """Read a major name out of a self-description.

    Deliberately narrow: we need an explicit marker ("学…专业", "…系", "专业是…")
    so that "我在学英语" does not become major=英语.
    """
    from app.data_access import catalog

    text = (message or "").strip()
    patterns = (
        r"(?:我(?:是|学|读|在学|念)?)(?P<m>[\u4e00-\u9fa5]{2,12}?)专业",
        # "大二会计学" / "大二学会计" — grade word directly precedes the major.
        r"大[一二三四五](?P<m>[\u4e00-\u9fa5]{2,12}?)(?:专业|系|$|[，,。；;])",
        r"大[一二三四五](?:学|读|念|在学)(?P<m>[\u4e00-\u9fa5]{2,12}?)(?:[，,。；;]|$)",
        r"专业(?:是|为|：|:)\s*(?P<m>[\u4e00-\u9fa5]{2,12})",
        # "读的是临床医学专业" / "学的是会计专业"
        r"(?:读|学|念)的(?:就)?是(?P<m>[\u4e00-\u9fa5]{2,12}?)专业",
        # "我在浙大读会计" — verb directly before the major name. The negative
        # lookahead keeps "我在学英语" (a hobby) out; it is not a major claim.
        r"(?:读|学|念)(?!(?:英语|日语|法语|德语|韩语|车|做饭|游泳|吉他|钢琴|编程))"
        r"(?P<m>[\u4e00-\u9fa5]{2,8}?)(?:[，,。；;]|$|专业)",
        r"(?P<m>[\u4e00-\u9fa5]{2,12}?)系(?:的)?(?:学生)?",
    )
    for pattern in patterns:
        match = re.search(pattern, text)
        if not match:
            continue
        candidate = match.group("m").strip()
        # Trim leading verbs that regex greedily swallowed.
        for prefix in ("我是", "我在学", "我学", "我读", "我念", "的是", "学", "读", "念"):
            if candidate.startswith(prefix):
                candidate = candidate[len(prefix):]
        if catalog.normalize_major(candidate):
            return candidate
    return ""


def _declared_school(message: str) -> str:
    """Match a school against the built-in list — never guess a school name.

    Weather location depends on this, and a wrong school means a wrong city, so
    an unknown name simply yields nothing and the user is asked instead.
    """
    from app.data_access import schools

    text = (message or "").strip()
    if not text:
        return ""
    match = schools.resolve(text)
    if match:
        return match.name
    # Longest alias first so "中国石油大学（华东）" wins over a shorter prefix.
    candidates: list[tuple[int, str]] = []
    for school in schools.SCHOOLS:
        for token in (school.name, *school.aliases):
            if token and token in text:
                candidates.append((len(token), school.name))
    if candidates:
        candidates.sort(reverse=True)
        return candidates[0][1]
    return ""


def _school_city(school: str) -> str:
    from app.data_access import schools
    return schools.school_city(school)


def remember_academic(user_id: str, message: str, *, thread_id: str = "") -> dict[str, str]:
    """Persist school / major / grade when the user states them plainly.

    Deterministic rules only: no model call, so a wrong extraction is debuggable
    from the regex rather than from a prompt. Unknown majors are stored as given;
    callers that need a catalog group resolve it at read time.
    """
    from app.agent.harness.leak import memory_safe
    from app.agent.memory.redact import display_text
    from app.agent.memory import episodic

    patch: dict[str, str] = {}
    major = _declared_major(message)
    grade = _declared_grade(message)
    school = _declared_school(message)
    if major:
        patch["major"] = major
    if grade:
        patch["grade"] = grade
    if school:
        patch["school"] = school
        city = _school_city(school)
        if city:
            patch["city"] = city
    if not patch:
        return {}

    for value in patch.values():
        if display_text(value) != value or memory_safe(value, user_id) != value:
            return {}

    with db.memory_transaction():
        stored = get(user_id)
        changed = {key: value for key, value in patch.items() if stored.get(key) != value}
        if not changed:
            return {}
        merge(user_id, {
            **changed,
            "pinned_fields": sorted(set(stored.get("pinned_fields") or []) | set(changed)),
            "memory_rev": int(stored.get("memory_rev", 0)) + 1,
        })
        label = "，".join(f"{LABELS[key]}:{value}" for key, value in changed.items())
        episodic.write_event(user_id, "profile_updated", label,
                             tags=["profile", "memory", "academic"], thread_id=thread_id)
    return changed

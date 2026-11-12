"""Generate a short conversation title from the first user message.

Uses the FAST tier on purpose: titles are cosmetic, and waiting on STRONG would
make the sidebar feel sluggish. Any failure falls back to a trimmed first
message, so a session never ends up nameless.
"""
from __future__ import annotations

import json
import logging
import re

logger = logging.getLogger(__name__)

MAX_TITLE = 16          # 中文按字算，16 字够表达一件事
_FALLBACK_MAX = 20

_SYSTEM = (
    "为下面这段对话起一个简短标题，让用户以后能在历史列表里认出它。\n"
    "要求：\n"
    "1. 4-12 个汉字（英文话题也用中文概括）\n"
    "2. 说清做了什么，例如「记高数作业」「六级备考计划」「改简历」\n"
    "3. 不要引号、句号、书名号，不要「对话」「聊天」这类空词\n"
    "4. 只输出标题本身，不要解释\n"
    "Return JSON: {\"title\": \"...\"}"
)


def _fallback(message: str) -> str:
    """Deterministic title from the first message — always safe to show."""
    text = " ".join((message or "").split())
    if not text:
        return "新对话"
    # 去掉开头的寒暄，让标题更贴近实际内容
    for prefix in ("你好", "您好", "嗨", "在吗", "小助", "我想", "帮我", "请", "麻烦"):
        if text.startswith(prefix):
            text = text[len(prefix):].lstrip("，,。. ")
    text = re.sub(r"[「」“”\"'《》]", "", text)
    return text[:_FALLBACK_MAX] or "新对话"


def generate(message: str) -> dict[str, str]:
    """Return ``{"title": ..., "source": "model"|"fallback"}``."""
    text = " ".join((message or "").split())
    if not text:
        return {"title": "新对话", "source": "fallback"}

    from app.gateway import llm_gateway

    try:
        raw = llm_gateway.chat_json(_SYSTEM,
                                    json.dumps({"message": text[:400]}, ensure_ascii=False),
                                    task="summary", fallback={}, timeout=8, max_tokens=60)
        if isinstance(raw, dict) and not raw.get("_parse"):
            title = str(raw.get("title") or "").strip()
            title = re.sub(r"[「」“”\"'《》。,.！!？?]", "", title)
            if 2 <= len(title) <= MAX_TITLE:
                return {"title": title, "source": "model"}
    except Exception:
        logger.warning("session_title_failed")

    return {"title": _fallback(text), "source": "fallback"}

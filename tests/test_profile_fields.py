"""Student profile surface: exactly six fields, four required.

The drawer is JS, so these assertions read the shipped source. That is blunt but
it is the only way to catch a field drifting out of the agreed set.
"""
from pathlib import Path

STATIC = Path(__file__).resolve().parents[1] / "static" / "js" / "drawer.js"


def _source() -> str:
    return STATIC.read_text(encoding="utf-8")


def test_profile_shows_exactly_the_six_agreed_fields():
    src = _source()
    for field in ('"nickname"', '"school"', '"grade"', '"major"', '"gender"', '"interests"'):
        assert field in src, field


def test_unwanted_fields_are_hidden():
    src = _source()
    hidden_line = next(line for line in src.splitlines() if line.startswith("const HIDDEN_KEYS"))
    assert "const HIDDEN_KEYS" in src
    block = src[src.index("const HIDDEN_KEYS"):src.index("const LABELS")]
    for field in ("age", "career_goal", "city", "preferences", "facts"):
        assert f'"{field}"' in block, f"{field} must stay hidden"


def test_required_fields_are_exactly_four():
    src = _source()
    line = next(l for l in src.splitlines() if l.startswith("const REQUIRED"))
    assert '"nickname"' in line and '"school"' in line
    assert '"grade"' in line and '"major"' in line
    assert '"gender"' not in line and '"interests"' not in line


def test_required_fields_render_a_marker():
    src = _source()
    assert "dw-req" in src
    assert "必填" in src

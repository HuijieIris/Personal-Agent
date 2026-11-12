"""Brand surface: naming, mascot assets, and that no old name leaks to users."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "static"


def _user_facing_files():
    return [p for p in STATIC.rglob("*.html") if "admin" not in p.parts] + \
           [p for p in STATIC.rglob("*.js") if "admin" not in p.parts]


def test_old_assistant_name_is_gone_from_ui():
    offenders = []
    for f in _user_facing_files():
        text = f.read_text(encoding="utf-8")
        if "小助" in text:
            offenders.append(str(f.relative_to(ROOT)))
    assert not offenders, f"仍有「小助」残留：{offenders}"


def test_old_product_name_is_gone_from_ui():
    offenders = []
    for f in _user_facing_files():
        text = f.read_text(encoding="utf-8")
        # 版本串里允许保留英文旧名说明，但标题/正文不该再出现
        if "<title>Personal Agent" in text or "<h1>Personal Agent" in text:
            offenders.append(str(f.relative_to(ROOT)))
    assert not offenders, offenders


def test_brand_name_appears():
    index = (STATIC / "index.html").read_text(encoding="utf-8")
    assert "有点长进" in index
    # 品牌名只用中文，不再带英文后缀
    assert "UPUP" not in index


def test_slogan_is_present():
    thread = (STATIC / "js" / "thread.js").read_text(encoding="utf-8")
    assert "大学不白过，每天 UP 一点。" in thread


def test_assistant_intro_uses_new_name():
    thread = (STATIC / "js" / "thread.js").read_text(encoding="utf-8")
    assert "小UP" in thread
    assert "升级打怪" in thread


def test_brand_assets_exist():
    assert (STATIC / "brand.svg").exists()
    assert (STATIC / "mascot.svg").exists()


def test_mascot_animation_respects_reduced_motion():
    css = (STATIC / "silk.css").read_text(encoding="utf-8")
    assert "mascotFloat" in css
    # reduced-motion 下必须关掉漂浮
    idx = css.find("prefers-reduced-motion")
    assert idx != -1
    tail = css[idx:]
    assert ".hero-mascot" in tail


def test_persona_prompt_uses_new_identity():
    p = ROOT / "app" / "prompts" / "chat.persona" / "v3.md"
    assert p.exists()
    text = p.read_text(encoding="utf-8")
    assert "小UP" in text
    assert "有点长进" in text
    # 安全与底线规则必须原样保留
    for rule in ("不编造", "不擅自外发", "不假装真人", "CRISIS_NOTE"):
        assert rule in text, rule


def test_prompt_leak_does_not_flag_brand_name():
    """「小UP」是正常品牌名，不能当成提示词泄漏。"""
    src = (ROOT / "app" / "agent" / "harness" / "prompt_leak.py").read_text(encoding="utf-8")
    # 只检查正则里是否把品牌名当成泄漏词，注释里提到名字无妨
    import re
    patterns = re.findall(r'r"([^"]+)"', src)
    joined = " ".join(patterns)
    assert "小助" not in joined
    assert "小UP" not in joined


def test_mascot_is_a_cat_silhouette():
    """小UP 的吉祥物是坐姿黑猫剪影。"""
    svg = (STATIC / "mascot.svg").read_text(encoding="utf-8")
    # 有耳朵、尾巴、大白眼
    assert "ellipse" in svg or "circle" in svg
    assert "#FFFFFF" in svg
    # 不再使用旧的紫色机器人配色
    assert "bodyGrad" not in svg


def test_avatar_uses_mascot_and_keeps_background_image():
    """background 简写会把 background-image 重置掉，必须分开写。"""
    css = (STATIC / "silk.css").read_text(encoding="utf-8")
    idx = css.find(".msg-avatar-up")
    block = css[idx:idx + 700]
    assert "background-image" in block
    # 不允许出现会重置图片的 background 简写
    assert "background: rgba" not in block


def test_sidebar_waits_for_session_before_loading():
    """会话未建立时请求 /api/sessions 会拿到空列表，必须先等 ensureSession。"""
    src = (STATIC / "js" / "sessions.js").read_text(encoding="utf-8")
    assert "paIdentityReady" in src
    app = (STATIC / "js" / "app.js").read_text(encoding="utf-8")
    assert "window.paIdentityReady" in app


def test_logo_is_a_cat_not_an_arrow():
    """品牌 Logo 换成黑猫剪影，不再使用向上的箭头。"""
    svg = (STATIC / "brand.svg").read_text(encoding="utf-8")
    # 猫的要素：耳朵三角、椭圆头、眼睛圆
    assert "ellipse" in svg
    assert "circle" in svg
    # 旧的箭头路径不应再出现
    assert "M17 36.5" not in svg
    assert "<rect x=\"13\" y=\"42\"" not in svg

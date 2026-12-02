"""A phone (iPhone Safari) zooms the whole page in when a text field with a font under 16px gets the focus, and the
page stays zoomed after «Send». Two guards: no CSS `font:<size> inherit` (an invalid shorthand the browser drops,
so the field falls back to the small default font), and a 16px floor for fields on touch screens."""
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

BAD = re.compile(r"font:\s*\d+(?:\.\d+)?px(?:/[\d.]+)?\s+inherit")
FLOOR = "textarea,select{font-size:16px!important}"


def test_no_invalid_font_shorthand():
    hits = [f"{p.name}:{i}" for p in sorted((ROOT / "scripts").rglob("*.py"))
            for i, ln in enumerate(p.read_text(encoding="utf-8").splitlines(), 1) if BAD.search(ln)]
    assert not hits, hits


def test_phone_pages_have_16px_floor():
    import channels_web
    assert "(pointer:coarse)" in channels_web.CSS and FLOOR in channels_web.CSS
    assert FLOOR in (ROOT / "scripts" / "dashboard.py").read_text(encoding="utf-8")


def test_chat_field_is_16px():
    src = (ROOT / "scripts" / "team_chat.py").read_text(encoding="utf-8")
    m = re.search(r"#tx\{[^}]*\}", src)
    assert m and "font-size:16px" in m.group(0)

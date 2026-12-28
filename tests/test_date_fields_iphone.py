# -*- coding: utf-8 -*-
"""A date or time field drawn by iOS ignores box-sizing and grows past the screen by its own padding (WebKit,
RenderThemeIOS::adjustInputElementButtonStyle): every page takes the system look off — TEST, no network."""
import os
import re
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import channels_web as CW  # noqa: E402
import team as T  # noqa: E402


@pytest.mark.parametrize("css, field", [(CW.CSS, "input[type=date]"), (CW.CSS, "input[type=time]"), (CW.CSS, "input[type=month]"),
                                        (T.CSS, ".tm-f input[type=time]"), (T.CSS, ".tm-f input[type=date]")])
def test_the_system_look_is_off(css, field):
    rules = [body for sel, body in re.findall(r"([^{}]+){([^{}]*)}", css) if field in [x.strip() for x in sel.split("*/")[-1].split(",")]]
    assert any("-webkit-appearance:none" in b and "min-width:0" in b for b in rules)

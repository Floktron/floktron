# -*- coding: utf-8 -*-
"""0.99.11: notes for iPhones — the page opened inside another app, and Safari without the Home Screen icon. TEST · FICTIONAL."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import channels_web as CW  # noqa: E402

SAFARI = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.1 Mobile/15E148 Safari/604.1"
SE15 = "Mozilla/5.0 (iPhone; CPU iPhone OS 15_8_4 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/15.6.7 Mobile/15E148 Safari/604.1"
CHROME_IOS = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) CriOS/131.0 Mobile/15E148 Safari/604.1"
WEBVIEW_IOS = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148"
FB_IOS = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 [FBAN/FBIOS;FBAV/450.0]"
ANDROID_WV = "Mozilla/5.0 (Linux; Android 14; Pixel 8; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/131.0 Mobile Safari/537.36"
ANDROID = "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Mobile Safari/537.36"


class _H:
    def __init__(self, ua):
        self.headers = {"User-Agent": ua}


def test_which_note():
    assert CW.note_key(_H(SAFARI)) == "" and CW.note_key(_H(SE15)) == "" and CW.note_key(_H(CHROME_IOS)) == ""
    assert CW.note_key(_H(WEBVIEW_IOS)) == "inapp_ios" and CW.note_key(_H(FB_IOS)) == "inapp_ios"
    assert CW.note_key(_H(ANDROID_WV)) == "inapp" and CW.note_key(_H(ANDROID)) == ""


def test_home_screen_note_only_on_iphone():
    for lang in ("en", "lv", "ru"):
        t = CW.W[lang]
        assert t["inapp_ios"] and t["home_ios"] and t["hide"]
        n = CW.home_note(t, _H(SAFARI))
        assert 'id="fkhome"' in n and "navigator.standalone" in n and "display:none" in n   # the phone decides; hidden until then
        assert CW.home_note(t, _H(ANDROID)) == ""
        assert CW.home_note(t, _H(SE15)) == ""                        # iOS below 16.4: the icon would not bring notifications — no promise

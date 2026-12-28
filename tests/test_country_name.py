"""The country of the company written as a word: the public holidays are counted; an unknown one is shown to the manager."""
import datetime
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import calendar_days as CD  # noqa: E402
import team  # noqa: E402
import worktime  # noqa: E402
from test_team import cfg_for  # noqa: E402

XMAS = datetime.date(2026, 12, 24)


@pytest.mark.parametrize("c, k", [("LV", "LV"), ("lv ", "LV"), ("Latvia", "LV"), ("Latvija", "LV"), ("LATVIJA", "LV"), ("Латвия", "LV"), ("Eesti", "EE"),
                                  ("Lietuva", "LT"), ("DE", "DE"), ("Latvi", "LATVI"), ("", ""), (None, "")])
def test_the_name_of_the_country(c, k):
    assert CD.code(c) == k
    assert (XMAS in CD.holidays(2026, c)) == (k in CD.FIXED) and CD.is_working(XMAS, {"company": {"country": c}}) == (k not in CD.FIXED)
    assert worktime._days_off({"company": {"country": c}})(XMAS) == (k in CD.FIXED)


def test_the_manager_sees_a_country_that_is_not_known(tmp_path):
    cfg = cfg_for(tmp_path)
    for c, seen in (("Latvija", None), ("Latvi", "Latvi"), ("", ""), ("DE", "DE")):
        cfg.setdefault("company", {})["country"] = c
        assert team.view(cfg)["hol"] == seen
    cfg["company"]["holidays"] = ["2026-12-30"]
    assert team.view(cfg)["hol"] is None                             # the company keeps its own list
    assert "d.hol==='string'" in team.JS
    for lang in ("en", "ru", "lv"):
        assert "{c}" in team.TX[lang]["hol_c"] and team.TX[lang]["hol_0"] and team.TX[lang]["hol_no"]


def test_a_receipt_from_home_is_not_from_abroad(monkeypatch):
    import receipts as RC
    monkeypatch.setattr(RC, "_q", lambda *a, **k: [])
    r = {"id": 1, "cat": "other", "day": "2026-12-20", "place": "", "amount": 5.0}
    for c in ("LV", "Latvija", "Латвия"):
        cfg = {"company": {"country": c}}
        assert not [x for x in RC._flags(cfg, r, {"country": "LV"}) if x.startswith("abroad")]
        assert "abroad:LT" in RC._flags(cfg, r, {"country": "LT"})

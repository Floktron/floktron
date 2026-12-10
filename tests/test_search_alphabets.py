"""0.99.80: the search of the team chat finds a name in any alphabet — «Nikolaj», «Nikolay», «Nikolajs» find «Николай»,
«sharov» finds «Šarovs» and «Шаров». The page and the computer make the same key.
TEST · FICTIONAL: every person and company here is invented."""
import json
import os
import shutil
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import team_chat as TC  # noqa: E402

NAMES = ["Николай TEST", "Nikolajs TEST", "Šarovs TEST", "Шаров Пётр TEST", "Валерий TEST", "Jānis TEST", "Щукин TEST", "Юлия TEST"]


@pytest.mark.parametrize("name,key", [("Николай", "nikolai"), ("Nikolay", "nikolai"), ("Nikolaj", "nikolai"), ("Šarovs", "sarovs"),
                                      ("Шаровс", "sarovs"), ("Щукин", "sukin"), ("Shchukin", "sukin"), ("Юлия", "iulia"),
                                      ("Julija", "iulia"), ("Jānis", "ianis"), ("Янис", "ianis"), ("Цой", "coi"), ("Tsoi", "coi")])
def test_one_key_for_every_spelling(name, key):
    assert TC.fz(name) == key


def test_data_q_keeps_what_was_written_and_the_key():
    assert TC.fz_q("Пётр TEST") == "пётр test petr test"


def test_page_script_has_no_backslashes_and_is_in_the_list_page():
    assert "\\" not in TC.FZ_JS and "function fkHit(" in TC.FZ_JS and TC.FZ_JS in TC.LIST_JS


@pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")
def test_page_and_computer_agree_and_find():
    js = (TC.FZ_JS + ";var W=" + json.dumps([TC.fz_q(n) for n in NAMES], ensure_ascii=False)
          + ";console.log(JSON.stringify({k:" + json.dumps(NAMES, ensure_ascii=False) + ".map(fkFz),"
          + "h:['nikolaj','Nikolay','nikolajs','sharov','valery','yanis','николай'].map(function(q){return W.filter(function(d){return fkHit(d,q.toLowerCase())}).length})}))")
    out = json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout)
    assert out["k"] == [TC.fz(n) for n in NAMES]
    assert out["h"] == [2, 2, 2, 2, 1, 1, 2]

# -*- coding: utf-8 -*-
"""0.99.85: a ray whose last letter is old and has nothing open is faded with its age; the panel puts the icon number back every 30 s."""
import datetime
import os
import shutil
import sys

import openpyxl

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import dashboard as db  # noqa: E402

TODAY = datetime.date.today()


def build(tmp, letter_day, status):
    shutil.copy(os.path.join(ROOT, "templates", "floktron_base_empty.xlsx"), tmp / "floktron_base.xlsx")
    shutil.copy(os.path.join(ROOT, "templates", "floktron_radar_empty.xlsx"), tmp / "floktron_radar.xlsx")
    wb = openpyxl.load_workbook(tmp / "floktron_base.xlsx")
    for name in ("Rays", "Tasks", "Receipts"):
        if wb[name].max_row > 1:
            wb[name].delete_rows(2, wb[name].max_row)
    lid = letter_day.strftime("%Y%m%d") + "-L1"
    wb["Rays"].append(["L1", "Sales", "Anna", "a@example.com", "en", "07:40", "Yes", "", ""])
    wb["Tasks"].append(["T1", letter_day.isoformat(), "L1", "call the client", "rule", letter_day.isoformat(), status, "", "", lid, ""])
    wb["Receipts"].append([letter_day.isoformat() + " 08:01", lid, "L1", "Accepted", "", "a@example.com", "<m1>"])
    wb.save(tmp / "floktron_base.xlsx")
    assert db.main(["--config", str(tmp / "none.yaml"), "--data", str(tmp)]) == 0
    return (tmp / "dashboard.html").read_text(encoding="utf-8")


def test_old_closed_letter_is_faded_with_its_age(tmp_path):
    html = build(tmp_path, TODAY - datetime.timedelta(days=20), "Done")
    assert 'class="ray old"' in html and "last letter 20 days ago" in html


def test_fresh_letter_is_not_faded(tmp_path):
    html = build(tmp_path, TODAY - datetime.timedelta(days=1), "Done")
    assert 'class="ray old"' not in html and "days ago" not in html


def test_old_letter_with_open_task_is_not_faded(tmp_path):
    html = build(tmp_path, TODAY - datetime.timedelta(days=20), "Sent")
    assert 'class="ray old"' not in html


def test_panel_puts_the_icon_number_back():
    import sections
    assert "setInterval(badges,30000)" in sections.JS

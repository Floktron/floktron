# -*- coding: utf-8 -*-
"""An example add-on: counts the open tasks and writes a card for the dashboard. Reads only (docs/ADDONS.md)."""
import datetime
import os
import sys

sys.path.insert(0, os.environ["FLOKTRON_SCRIPTS"])
import addon_api as F  # noqa: E402

rows = F.sheet("Tasks")
open_rows = [r for r in rows if str(r.get("Status") or "").strip().lower() not in ("done", "closed", "cancelled")]
line = f"Open tasks: {len(open_rows)} of {len(rows)}"
print(line)
if not F.dry():                                   # a trial run prints, and writes nothing
    F.card("Open tasks today", [line, f"Counted {datetime.datetime.now():%d.%m %H:%M}"])

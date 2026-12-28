# templates/

| File | Content | Status |
|---|---|---|
| `floktron_base_empty.xlsx` | Empty base: Rays, Tasks, Routes, Escalation, Receipts, Evening reports, Stock, Orders, Purchases, Invoices, Rentals, Thresholds, Run log | **ready (0.1.1)** — made by `scripts/base_create.py` |
| `floktron_radar_empty.xlsx` | Empty radar: Keywords, Sources (public source catalogue LV/LT/EE/DACH/EU), News_feeds, Signal_feed, Consultations, Players, Demand, Demand_history, Gaps, Run_log | **ready (0.5.0)** — made by `scripts/radar_create.py` |
| `floktron_content_empty.xlsx` | Empty content plan: Plan, Reserve, Media, Run_log | **ready (0.7.0)** — made by `scripts/content_create.py` |
| `industry/*.json` | Ready keywords and sources per industry for the radar (docs/INDUSTRY_PACKS.md) | **ready** |
| `addons/` | A sample add-on to copy (docs/ADDONS.md) | **ready** |
| `manager_profile.md` | The manager's working rules for the AI assistant (docs/MANAGER_PROFILE.md) | **ready** |
| `documents/invoice.json`, `advance.json`, `act.json`, `offer.json` | Empty document templates; copied into the company library by `scripts/library.py init` (docs/LIBRARY.md) | **ready (0.26.0)** |

The morning, evening and weekly letters have no template file: `scripts/send_morning.py` and `scripts/weekly_summary.py` build them.

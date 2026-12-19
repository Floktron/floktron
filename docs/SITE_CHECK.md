# Is your website up? — site check

Your own website — the company site, a shop, a landing page — can stop opening without anyone noticing: the hosting
had a problem, the certificate ran out, a publish left an empty page. FLOKTRON can look at it for you.

## What it checks

About every 30 minutes (it rides along with the collect run, `scripts/run.py collect`), for each site you list:

| Check | Green | Yellow | Red |
|---|---|---|---|
| Pages — the home page and the pages you list answer 200 and hold your word | all open | some do not open | the home page and half of the pages do not open |
| Speed of the home page | under 5 s | over 5 s | — |
| HTTPS certificate («the lock») | more than 14 days left | under 14 days | under 5 days, expired or not valid |

Before blaming the site it checks the internet of this computer itself. No internet here → the line says
«cannot check — no internet on this computer», not «the site is down», and nothing is sent.

## Where you see it

- **Dashboard → «🩺 Systems»** — one line per site, for example «Site example.com · opens · 11 of 11 pages · home 0.4 s ·
  certificate 63 more days». A yellow or red line says what to do and goes to «Needs attention» like any system line.
- **Telegram** (`notify: telegram`, the bot in `telegram.manager_chat_ids`) — when the home page does not open on two
  checks in a row (30–60 minutes), the manager gets ONE line; again at most every 6 hours while it is down; and one
  line «opens again» when it is back.

The computer asleep or switched off means no check — the dashboard then says «the check did not run since …».

## Settings

```yaml
site_check:
  enabled: true
  notify: telegram                 # telegram | none
  sites:
    - url: https://example.com
      word: Example                # optional: a word every page holds (your company name)
      pages: [/en/, /de/, /lv/]    # optional: more pages of the same site, e.g. the languages
```

Only `https://` addresses are checked; at most 30 pages per site.

Check by hand: `python3 scripts/site_check.py --dry` prints the result and writes nothing.

## What it does not do

It only opens your pages, like a visitor would. It does not log in, change anything on the site or the hosting, or
send anything to the FLOKTRON project. It is not an outside monitoring service: it sees the site from this computer only.
The result is in `data/site_check.json`.

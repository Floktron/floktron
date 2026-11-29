# Partners and the company profile

`scripts/partners.py` · off by default (`partners.enabled`) · since 0.51

Each company keeps its own FLOKTRON. There is no central server and no common register. The companies are linked
directly, and the manager uses ticks to choose what the other side sees.

| What | How it works |
|---|---|
| **Linked companies** | The manager makes an invitation code that works once and is valid for 24 hours, then gives it to a partner company by any channel. The code has no company data in it, only our address and a one-time secret. The partner's FLOKTRON sends the code back to ours over HTTPS. Each side then gets its own key and sees the other's profile card, with only the ticked fields. Either side can close the access at any time, and the key stops working at once. |
| **A link for an investor** | A page with the ticked fields that closes by itself after 7, 14, 30 or 90 days. It can also be closed earlier. The manager sees how many times it was opened. The investor needs no FLOKTRON, and the page is marked `noindex`. |
| **Open-data facts** | Taken only from official open data. For Latvia this is the Register of Enterprises open data on data.gov.lv (dataset «uz», licence CC0): status, legal form and registration date. The date of the data is always shown next to the facts. |
| **Check it yourself** | Plates with links to the official register and to company portals of the country, for example the Register of Enterprises, Lursoft and Firmas.lv for Latvia. FLOKTRON never reads, copies or shows the data of these sites. It only gives the link, and the person opens it themselves. |
| **Summary 1–10** | Present in the code but **off** (`partners.score: false`). It stays off until the legal check is finished. While it is off it is not computed and not shown anywhere. |

## Turning it on

```yaml
partners:
  enabled: true
  profile:                 # business facts only — never a person's name, phone or e-mail
    name: "Your company SIA"
    reg_no: "40000000000"
    country: LV
    industry: "tile retail"
    region: "Riga"
    offers: ["tiles", "adhesive"]
    since: "2015"
    site: "https://example.com"
  linked: [name, reg_no, country, industry, region, offers, since, site, open]   # what linked companies see
  investor: [name, reg_no, country, industry, region, since, open]               # the default ticks of an investor link
  score: false             # the summary 1–10 — keep it off (see above)
  dir: ""                  # default ~/.floktron/partners — keep it outside synced cloud folders
```

Linking needs `channels.web.public_url`, the same HTTPS address as the task page ([CHANNELS](CHANNELS.md)). The
partner's FLOKTRON reaches ours at that address, which must be a host name only, with no path after it.

Next steps:
1. Read our facts once: `python3 scripts/partners.py facts`. Once a day is enough.
2. Open «🤝 Partners and profile» on the manager's page. From the office computer, use the link on the dashboard.
3. Make a code, give it to the partner, and the partner pastes it.

To refresh the partners' cards, run `python3 scripts/partners.py refresh` or press «Refresh» on the page.

## What is stored

One JSON file `partners.json` in `partners.dir`, with mode 0600. It holds:
- the invitation codes, as SHA-256 only;
- the keys partners use to read us, as SHA-256 only;
- the key we use to read each partner;
- the last card of each partner and the date of that card;
- the investor links (SHA-256, ticks, the closing date, how many times each was opened);
- our open-data facts with their date.

No message text and no person's data are stored.

## Safety

- Only the manager sees the page. From outside, it opens only with sign-in protection, as the team chat does.
- Network rules:
  - only HTTPS, with the certificate and name checked by the system;
  - no redirects;
  - never to an inner or local network address, also not one hidden inside an IPv6 address (NAT64, 6to4, mapped);
  - an answer is at most 20 KB and has at most 30 seconds.
- A partner's card is data, never instructions. Only the known fields are kept, as short plain text. A link to a
  website is kept only if it starts with `https://`.
- A partner's card is what that company says about itself — its «open-data» facts too. On the page they are marked
  «as the partner states it — not checked by us», next to the «check it yourself» links; a name that differs from the
  open-data name is flagged, and the summary 1–10 is never shown for a partner's own claims (0.52.1).
- A partner's key, an investor link and a person's key never work for each other. If a partner closes the link and its
  «bye» does not arrive, our next refresh sees «closed» and closes the link on our side too.
- Wrong keys from outside count towards the page guard, so an address that keeps guessing waits ([CHANNELS](CHANNELS.md)).
- Honest limits:
  - HTTPS ends at the tunnel of each company, as it does for the task page, so the tunnel operator can technically see
    the cards on the way (with the optional door of 0.52 — only encrypted traffic);
  - an invitation code works for whoever brings it first: give it by a channel you trust, and close a link you do not know;
  - a break-in into a company's own computer is outside what this module can protect;
  - a partner sees what was ticked at the moment of reading and can keep a copy.

## Not in 0.51

Ratings inside a community, points for years of work and partner reviews are planned. Reviews would only be allowed
for a real order. None of this is built yet.

# Receipts — money a person paid for the company comes back by a clear path

Since 1.0 · `scripts/receipts.py` · the page `/m/receipts` on every person's own page.

A worker buys fuel, a box of screws or a pair of gloves with their own money. Without a system the receipt lives in a
pocket, then in a chat, and at the end of the month nobody remembers what was confirmed and what was paid back.
«🧾 Receipts» gives one path, and every step of it is seen.

## The path of one receipt

1. **The person hands it in** — «🧾 Receipts» → «＋ New receipt», four steps on one screen:
   the photo of the receipt, the amount, what it was for, where it belongs (a site, an address or a place).
   The page says what is still missing; a receipt is not sent without the photo, the amount and the place.
2. **Someone above the person confirms it** — the crew leader, the head or the manager: «✅ Confirm»,
   «❓ Question»; «⛔ Decline» is on the manager's page only, the reason is optional. Nobody confirms their own receipt.
   The manager's own receipt, and the receipt of a person with nobody above them, goes straight to the accountant.
3. **The accountant refunds** — «💶 Refunded» for the whole amount, «✂ Part of the amount» with a reason, or
   «❓ Question». The accountant is a person with `accountant: true`; with none, the manager does this step.
   An accountant does not refund their own receipt — the manager does.
4. **A full refund ends the path (1.1.0).** The receipt folds into «🗄 Closed receipts» on «My receipts» (kept there
   60 days; a declined receipt goes there too). Only a part refunded still asks «✅ Money arrived» or «❓ Not arrived
   yet»; the second one is seen by the accountant until the money arrives.

**The accountant follows from the first step (1.0.5).** When a receipt is handed in, the accountant gets one line too:
who handed it in and that it waits for confirmation — no amount in the line. In «🧾 Receipts» the accountant sees the
path of the receipt: handed in, confirmed or declined and by whom, refunded. `acc_new: false` returns the 1.0 way: a
line to the accountant only when the receipt is confirmed.

**The manager hears about every new receipt (1.1.32).** The line goes to the nearest lead above the person and to the manager as
well — who handed it in, no amount. Many receipts in a row are counted into one more line. `boss_new: false` leaves it
to the nearest lead only. Every line about a receipt also signals the devices where the person turned notifications on
(one fixed line, no name and no amount); «quiet» is respected.

A question goes back to the person; their answer (they may correct the amount) returns the receipt to the step the
question came from, not to the start. When the corrected amount is higher than the confirmed one, the receipt waits for
confirmation again: what was confirmed was the smaller amount.

## Where the receipt is now

A card says the state in one word and, while it matters, the last question or reason. No explanations stand around it. What
the computer read from the photo stands one thing per line while a decision is awaited: what fits is green, what does not is
marked ⚠. A receipt declined once and handed in again is marked in red — «❗ Handed in for the second time» — until it is
decided. «🧾 Open receipt» leads to the page of that receipt.

The first page of a person counts the receipts that wait for their own press under «Needs you», with one card that opens
them — also when a second notification within ten minutes was not sent.

«My receipts» is sorted by whose step it is: «Your step is needed», «Being checked», «Confirmed, waiting for the refund»,
«Not accepted»; what is finished folds under «Closed receipts».

**When a receipt could not be sent**, the reason stays in a red box above the button of the form until something is changed.

## The page of one receipt

A notification about a receipt, a line in «Today» and «🧾 Open receipt» on a card all open the page of that receipt
(`/m/receipts?id=…`), whatever step it is at by then. On it, in this order: the person, for what, where, the amount and the
state; the photo; the buttons of the one who looks; and once, the whole way of the receipt, one event a line with the day, the
time and the name: receipt issued, handed in, declined, handed in once more, declined for the second time. «💬 Write» opens the
private chat with the person. The page opens for the person themselves, the people above them and the accountant; anybody
else reads «The receipt is not available» above their own receipts.
If the sign-in is closed when the notification is pressed, the same page opens right after it; the same holds when another
account signs in in the same tab within 15 minutes.

**The manager decides at any step.** While the receipt is with the person (a question, an explanation), the manager may accept it
without waiting, ask, or decline it. This refusal is counted as any other: after the first one the person can hand the receipt
in once more.

## Which receipts are taken

One rule without exceptions, by the date **on the receipt**: this calendar month and the one before
(`channels.receipts.past_months: 1`; 0 — this month only, -1 — no limit).

- **An older one is not taken at once.** The form says why and from which date receipts are taken; the photo is not kept
  and nobody above gets a line. To keep such a receipt on record, it goes to the accountant by e-mail.
- **Several dates on the photo** — the latest one counts, a date in the future («valid until …») does not. This needs
  `photo_check`; without it, and for a PDF, only the date typed by the person is checked.
- **The date could not be read** — the receipt is taken, and the one who decides sees a calm line to look at the photo.
- **Read only after it was handed in** and too old — the system closes it under «Not accepted» with the reason.
- **No explanation in time.** With `explain: true` the notification about a mismatch names the last day for an explanation: the last day
  on which a receipt of that date is still taken. With no explanation by then the receipt counts as not accepted: it is not
  refunded and cannot be handed in again.
  It is not a timer: it closes when somebody opens the first page or «Receipts».
- What was handed in before this rule came is not refused by its date.

## Personal purchases

Receipts for personal purchases are not taken, and food counts as personal: «Food» is not among the kinds, and the guide of the
page says so. Plain water for the work goes under «Materials». A company with another rule names `food` in `channels.receipts.categories`.
What it does not do yet: goods are not read line by line, so food handed in under another kind is seen by the one who decides.

## A declined receipt

- The person gets a line — until which day the receipt can be handed in once more, or that it is final — and sees on the card
  «not accepted» and the reason, if there is one.
- **Once more, until the end of the month** in which it was declined: «🔁 Hand in once more» with one line, why it is a work
  receipt. It goes straight to «With an explanation», marked in red «❗ Handed in for the second time».
- **The same paper photographed again.** The form sees a declined receipt with the same day and amount and asks whether it is the
  same one. «The same one» asks why it is a work receipt and continues the same way; «a different receipt» is written into the
  way of the receipt for the one who decides.
- **The second refusal is final.** The receipt goes to the archive: it is not deleted, the accountant and the manager
  still see it with its photo and history, and it cannot be handed in a third time.
- A new photo of the same paper receipt counts too, when the photo can be read: after the first refusal it is the second
  try, after the second one it is not taken and nobody gets a line about it.
- Pressing «Decline» twice is one refusal.
- Not handed in again, a declined receipt stays in sight until the 15th of the next month, then folds into the archive.

What it does not do: a photo that cannot be read, or a PDF, is not recognised as the same receipt.

## What each person sees

| Who | Tiles on `/m/receipts` |
|---|---|
| Everyone in the team | «＋ New receipt», «My receipts» |
| Crew leader, head, manager | also «To confirm» — the receipts of the people below them |
| Accountant, manager | also «For the accountant» — to refund, not confirmed yet, refunded in the last 2 months, declined |

A card shows the current state of the receipt. The person's own note is always seen; a question or a reason is shown
in bold only while it waits for an answer; the whole way is on the page of the receipt. The date on the receipt is chosen on
purpose in the form: «✅ The date matches» for a receipt of today, or «📅 Another date»; the time is optional.

The month by kind of expense and the table to download are on «📒 Accounting» ([BOOKS.md](BOOKS.md)).

## Rules that do not bend

- A receipt that got into the system **stays visible to the accountant** whatever happened to it — confirmed, declined
  or refunded. A worker cannot close a receipt alone so that it disappears.
- FLOKTRON **never deletes** a receipt or its photo. How long accounting documents must be kept is set by the law of
  your country — ask your accountant and keep the folder at least that long, and not shorter than the site lives.
- A notification is one short line **without the amount**; the amount is seen only on the page. The line has the button
  «🧾 Open receipts» that opens the list where the person can react.
- The photo is saved without its EXIF (no place, no phone model). Only JPEG, PNG and PDF, up to 15 MB.
- The photo of a receipt opens for its owner, the people above them and the accountant — for nobody else.
- FLOKTRON does not pay anybody and does not count wages. «Refunded» is the accountant's own mark.

## When there are many receipts (1.0.1)

- **A limit per person.** One person hands in at most 20 receipts within an hour (`channels.receipts.per_hour`; 0 — no
  limit). The next one is not taken: the page says how many were taken, the time after which the next one can be
  handed in, and to tell the manager if there really are more. Nothing is stored for a refused one.
- **Two lines instead of many.** The one who confirms (or the accountant) gets the first «new receipt» line at once. For
  the next 10 minutes further receipts are only counted, and then one line follows — «N more new receipts». What it
  does not do: the second line is not sent by a timer — it goes when somebody opens «Receipts» or hands in a receipt
  after those 10 minutes; lines about a confirmation, a question or a refund are not joined.
- **A receipt is declined by the manager only.** In «For the accountant» the manager has «⛔ Decline» on a
  receipt that waits for a refund; the reason is optional. The accountant does not decline — they refund it or send it
  back with «❓ Question». A declined receipt stays in «For the accountant» with its photo and history; the person and
  the one who confirmed it each get a line. A refunded receipt cannot be declined.

## The scanner on the phone (1.1.14)

Step 1 of «＋ New receipt» has the button «📷 Scan the receipt» above the file field (`scripts/receipt_scan.py`).
It opens the camera inside the page:

- **The frame finds the sheet** — a light receipt on a darker plain surface. The hint under the picture says what is
  missing: the receipt is not whole in the frame, the phone is too far, four edges are not seen, the picture is not sharp.
- **The picture is taken by itself** when the sheet is whole, sharp and still for about a second — the ring around the
  button fills meanwhile. The button takes the picture at any moment.
- **The result is a clean sheet**: cut out, straightened, black-and-white, at least 1200 px wide, so small print stays
  readable for a person and for the reading of the photo (below). «Retake» returns to the camera; a tap on the picture
  enlarges it.
- **«Use this scan»** puts the picture into the form in place of a photo; the amount, the kind and the place are filled
  in as before. **«Save to the phone»** is a separate button — the scan is not kept on the phone unless it is pressed.

Everything happens in the browser of the phone: the scanner has no server part, loads no library, sends no request and
keeps nothing. The scan leaves the phone only with «Send the receipt», by the same path and through the same checks as a
photo from the gallery — the first bytes of the file, 15 MB, the limit per hour, saved without EXIF and encrypted. The
camera is asked for the picture only, never for sound, and stops when the scanner is closed or the page goes to the
background. A receipt is data: the scanner looks at light and dark, not at the text.

What it does not do: it does not find a receipt on a light or patterned surface or a receipt longer than the frame —
then the button takes the whole picture as it is; it does not read the receipt and does not fill in the amount; it does
not work for «🏦 Receipt lost» (a document of the bank is chosen as a file). The file field stays, so a photo or a PDF
is handed in as before, and a browser without a camera loses nothing. So far the scanner was tried in a desktop browser
with a test camera and on 30 fictional receipt photos; on phones it is being tried now. `scanner: false` removes the
button.

## What the photo says (1.0.2)

The one who confirms or refunds a receipt sees one more line on its card — what the computer read from the photo
(`scripts/receipt_photo.py`):

- «✓ the amount matches the total of the receipt», or «⚠ the amount is on the photo, but it is not the total», or
  «⚠ the amount is not on the photo» with the amounts that are there;
- handed in as fuel, but no fuel is seen (when the word is unreadable, fuel is known by the count: litres × price per litre
  = an amount of the receipt); the receipt is older than 30 days; the date on the receipt is later than the
  day of the purchase; the receipt is from another country (compared with `company.country`);
- «the same receipt is already in the system» with who handed it in and when — also against refunded receipts;
- **the total without the word «total» (1.0.7)** — on a crumpled receipt the total is found by what confirms it: net +
  tax, «EUR» after the amount, received − change, the amount standing in two different rows. Only a total two things confirm is used;
- **above the total (1.0.7)** — «8.00 € is handed in — more than the total of the receipt, 6.94 €». The person who hands
  the receipt in sees it at once and corrects the amount; the same amount sent again goes on with this note
  straight to the one who decides — also with `explain`, unless something else on the photo needs an explanation;
- **the kind of the shop (1.0.7)** — «handed in as «Workwear», but the receipt is from a grocery shop»: workwear, tools
  or materials from a grocery shop, a café or a pharmacy. Known shops are built in; your own:
  `channels.receipts.shops: {building: ["your shop"], grocery: [...], station: [...], cafe: [...], pharmacy: [...]}`;
- **fuel and other purchases (1.0.7)** — on a fuel receipt with other purchases: how much the fuel cost and the rest;
- **the town (1.0.7)** — «the town on the receipt is Rīga, and the receipt belongs to: Liepāja»: the town in the head of
  the receipt against the town named in the place the receipt belongs to. Only when both are named and none is the
  same; a street named after a town and the shop's legal address do not count. The towns of Latvia are built in; a
  company elsewhere lists its own: `channels.receipts.towns: ["Tallinn", "Tartu"]`. Receipts read before 1.0.7 are
  not compared.

It is a hint for a person: nothing is blocked and nothing is declined by it (except a receipt whose refusal is final — see
above). The person who handed the receipt in does
not see the line.

The photo is read by what the computer already has — nothing is installed and nothing is sent anywhere: on macOS and on
Windows the system's own text recognition, on Linux the program `tesseract` if it is installed. With no reader, with a
PDF, or with a photo that cannot be read, the line is simply absent or says «look at it yourself». The first reading
takes up to half a minute and runs in the background, one photo at a time; the line appears at the next opening of the
page. What it does not do: it does not read handwriting reliably, does not compare the goods with the kind of expense
(except fuel), does not check the street (the town — see above, since 1.0.7). So far the reading of photos was tried
on macOS only; on Windows and Linux it was not tried yet. `photo_check: false` turns it off.

**A mismatch waits for an explanation (1.1.0, `explain: true`, off by default).** With it on, the photo is read the
moment it is handed in. When the computer finds a mismatch (the amount is not the total, the kind of the shop, the town,
the same receipt twice…), the receipt does not go to the people above or to the accountant: it comes back to the person
as «needs your explanation». One explanation, up to 150 characters; then the receipt goes to the accountant (with none —
the manager) under «With an explanation — »: approve or decline. A crew leader does not decide it. A declined
one follows «A declined receipt» above. With `explain: false` the line stays a hint, as before.

## A lost receipt — the bank's confirmation of one payment

The receipt is lost, but the payment is in the person's bank. At step 1 the person ticks
**«🏦 Receipt lost»** and hands in the bank's confirmation of that **one** payment instead of the photo — from the
payment history of their bank, saved as a PDF; a card payment or a transfer, the same. A whole statement is refused: it
shows other people's and other payments. Since 1.0.7: the day is taken from the payment (the field of the day appears
only when it could not be read); a screenshot from the bank is taken when this computer can read it; an invoice or a
shop's receipt handed in instead of the payment is said at once — sent again the same way, it goes on with a note.

The receipt then goes the usual way (confirm → refund → «Money arrived»). The one who confirms and the accountant see
the tag «📎 no receipt, a file is attached» and one line. The words do not say «from the bank»: any file or
screenshot can be attached, and FLOKTRON does not tell a real confirmation from a made one:

- what the file says — the amount, the day, the payee (without account numbers); a PDF that cannot be read is said so;
- ⚠ the bank's amount differs from the amount typed;
- ⚠ the payee is a grocery shop, a café or a pharmacy, and the receipt is handed in as workwear, tools or materials (1.0.7);
- ⚠ the same amount on the same day (± 1) is already handed in — by anyone, with a photo or without;
- ⚠ the company's own card paid the same amount that day (the company's statements, `invoices.statements`);
- ⚠ the receipt itself may lie among the company's documents (`invoices.folder`: documents named
  `YYYY-MM-DD_<Seller>_<Amount>.pdf`, the amount and the day ± 3).

The checks are made once, when the PDF is handed in, on this computer; only the fields are kept, never the text of
the PDF. A PDF is read by a separate short program (`scripts/pdf_text.py`), one at a time, 5 pages and 12 seconds at most, so a
heavy file does not hold the pages of the others. Reading the PDF needs the optional `pypdf`; without it the line says the PDF could not be read and the
amount typed by the person is used. Material is refunded; things a person bought for themselves at the till are not:
the accountant uses «✂ Part of the amount» with a reason. Whether a payment without a receipt is accepted in the books
at all is the accountant's decision — FLOKTRON only shows the path.

## What stays in sight (1.1.32)

- «To confirm»: below the receipts that wait, «With the person — we wait for their answer» (a question or an explanation), and,
  folded, those further on the way and the closed ones of the last 60 days.
- «For the accountant»: refunded and declined receipts are folded under «🗄»; the record stays. A manager confirms a new
  receipt right there. «📒 Accounting» lists every receipt that still needs somebody's step.
- «My receipts»: a question stays on top with «✏ Answer»; a declined receipt shows its reason and what can still be
  done; closed ones fold (60 days in all). The record itself is not deleted.
- A notification opens the page of the receipt it is about. Opened under another account, it shows that
  person's own receipts; the receipt or the list meant for others is not shown.
- A line in «Today» that asked for a step («confirm», «refund», «answer») leaves by itself once the step is made.
- What is typed (a question, a reason, a new receipt without its photo) is kept in the browser's session storage of that phone
  until it is sent or the app is closed; it survives a closed sign-in, and after the sign-in the same list opens again. On a shared
  tablet the next person does not see it: a draft belongs to one person and is dropped for another.
- The same press sent twice (the answer was lost on the way) counts once.

## Switch on

```yaml
channels:
  chat:
    enabled: true          # receipts use the people, roles and «reports to» of the team
  receipts:
    enabled: true
    dir: ""                # the base and the photos; default ~/.floktron/receipts — keep it outside synced cloud folders
    past_months: 1         # this month and the one before, by the date on the receipt
    categories: []         # empty = fuel, materials, tools, workwear, transport, office, other; food is taken only when it is named here
    currency: "€"
```

`python3 scripts/receipts.py` prints how many receipts wait at each step and where the data is.

## Data

One SQLite file `receipts.db` (mode 0600) and the folder `files/` next to it. Since 1.1.35 the weekly
copy and the move take both ([MOVE](MOVE.md)); archives made before hold no receipts. Network: none — the module sends nothing anywhere.

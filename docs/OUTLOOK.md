# Outlook and Microsoft 365

FLOKTRON reads an Outlook.com or Microsoft 365 mailbox through Microsoft's own sign-in (OAuth 2.0). No password is
typed into FLOKTRON and none is stored.

## Why this is its own page

Microsoft closed password sign-in for outside programs (Outlook.com on 16.09.2024, Microsoft 365 earlier). A program
that wants to read a mailbox now has to:

1. be registered as an application in Microsoft Entra, in its own tenant;
2. ask for the exact mail permissions and nothing else — `IMAP.AccessAsUser.All`, `SMTP.Send`, `offline_access`;
3. send the person to Microsoft's sign-in page and receive a renewal key there (device-code flow, so it also works on
   a computer without a browser window of its own);
4. exchange that key for a short-lived access token on every run and keep the newest key safe;
5. open IMAP and SMTP with the token (mechanism `XOAUTH2`) instead of a password.

FLOKTRON does all five. The steps on your side take about five minutes.

## Connect

1. In `config/config.yaml`:

   ```yaml
   mail:
     provider: outlook
     user: you@outlook.com
   ```

2. Sign in:

   ```bash
   python scripts/mail/microsoft.py login
   ```

   FLOKTRON prints a page address and a one-time code. Open the page, type the code, sign in with the mailbox and
   allow reading and sending mail.

3. Check:

   ```bash
   python scripts/mail/microsoft.py check
   ```

   It opens INBOX read-only and says how many letters are there.

From now on every FLOKTRON script that reads mail (`collect_replies.py`, `mail_watch.py`, the accounting summary)
works with the Outlook mailbox the same way as with Gmail or Proton.

## Your own app registration (optional)

FLOKTRON signs in as the application «FLOKTRON», registered with Microsoft by SIA KOAGU ELEMENT — that is the name you
see on Microsoft's consent page. The application ID is public and gives nobody access to your mail: the renewal key
stays on your computer.

A company that wants everything under its own name can go the same way itself: join the Microsoft partner programme
(Partner Center) and have the organisation verified, register an application in Microsoft Entra with the same three
permissions, link it to the verified publisher, and set `mail.microsoft_client_id` (or the environment variable
`FLOKTRON_MS_CLIENT_ID`) to its Application (client) ID. The sign-in in FLOKTRON works the same.

## What is kept and where

| What | Where | For how long |
|---|---|---|
| Your password | nowhere — FLOKTRON never sees it | — |
| Renewal key (refresh token) | the system store: macOS Keychain, Windows Credential Manager or Linux Secret Service | until you sign out |
| Access token | memory of the running script only | about one hour |

Nothing of this is written to the journal or to any file.

## Sign out

```bash
python scripts/mail/microsoft.py logout
```

removes the key from the system store. To take the permission back on Microsoft's side too: account.microsoft.com →
Privacy → Apps and services.

## What works

- **Sign-in** with a personal Outlook.com mailbox or a Microsoft 365 work mailbox.
- **Reading**: INBOX and Junk, attachments included. Invoices and receipts from Outlook letters go into the accounting
  summary together with Gmail and Proton; replies to task letters are collected the same way.
- **Sending** through Microsoft's own server (`smtp.office365.com`, STARTTLS, XOAUTH2), with the same safety gate as
  for every other mailbox (`docs/MAIL_GATE.md`).

## Good to know

- Sign in with exactly the mailbox written in `mail.user`. If another Microsoft account is already open in the
  browser, use a private window — otherwise Microsoft may mix the two sessions and refuse the sign-in.
- Microsoft filters outgoing mail of every mailbox on its side. A newly created mailbox that starts sending letters
  with attachments from a program can have them held back without a notice. Send the first few letters to yourself
  and look into the recipient's mailbox before you rely on it for clients.
- In a company, the Microsoft 365 administrator can switch off IMAP/SMTP or the consent to outside applications; then
  the sign-in page says so and the administrator has to allow it.
- The key is kept in the system store: macOS Keychain (tested), Windows Credential Manager and Linux Secret Service
  through the `keyring` package (`pip install keyring`).

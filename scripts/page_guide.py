# -*- coding: utf-8 -*-
"""«📖 Guide» at the bottom of every page of /m: how this page works, in stages — to read, or to copy for one's own AI assistant.

Explanations live here and not between the buttons. The texts are the same for everyone: no name, amount or anything else of the
opened page is in them or in the copy. A third member of a stage is a condition: "boss" — the manager only, "lead" — a crew leader
and above, any other — a setting that is on or a term that is set. {…} is a term taken from the settings. A rule changes in the code → its line changes here.
No guide on purpose: a conversation (the field for typing is at the bottom), printing, the sign-in screens, a guest of a vehicle.
A language without texts and any fault leave the page as it was."""
import re
from html import escape

EN = {
"m": ("Today", [
    ("Overview", ["«Needs you»: tasks that wait for your answer.", "«Messages»: news of the last 3 days, no answer needed.", "Tap a button, its list opens."]),
    ("Decide a task", [
        "Swipe right: done. Left: not needed. The buttons do the same.",
        "A mistake: «Undo» at the bottom of the screen. Later: the button «Closed recently».",
        "💤 puts it off: until tomorrow, for 3 days, for a week. How many times is limited.",
        "What was put off comes back by itself.", "It cannot be put off any more: ✅ or ⛔ remains.", "Work has to be redone: write the reason and add photos in «Write about this task».", "No connection: the mark stays on the phone and goes by itself."]),
    ("Messages", ["Read it: swipe right or press «Remove».", "A receipt or a conversation opens with a button right in the message."]),
    ("Work time", [
        "«Start», «Pause» and «End» mark the shift.",
        "📍 The geopoint is recorded once, when you press «Start», with your permission on the phone.", "Without the permission the mark is kept without a geo point.",
        "No connection: the mark stays on the phone with its own time and goes by itself."], "time"),
    ("Settings", [
        "«Where tasks come»: Telegram, this page or mail.",
        "Icon on an iPhone: «Share», then «Add to Home Screen».",
        "Icon on Android: the ⋮ menu in Chrome, «Install app».", "The ntfy app: add the address shown on the page. Only word of a new task comes, no names or amounts."]),
    ("Geopoint request", [
        "You decide whether to send one geopoint. It goes only when you tap.",
        "Outside working time you may say no without a reason.",
        "The geopoint is kept for {p_keep} days."], "place")]),
"chat": ("Chat", [
    ("Conversations", ["The conversations of the team and the crews on top, people below.", "To write privately, tap the person's name in the list.", "The search looks by name, position, crew and conversation."]),
    ("Message", [
        "Text, a photo, a PDF and a voice message up to 2 minutes.",
        "A message of a work conversation can become a task: choose the person and the date.",
        "Amounts, bank details and passwords do not belong in messages."]),
    ("Urgent and question", [
        "🔴 «Urgent» comes through even in quiet time. No more than {urgent} a day.",
        "❓ «Needs an answer» puts the question to the person above.",
        "No answer in {wait} minutes of working time: the question goes one level up."]),
    ("Keeping", [
        "Work conversations are kept on the company's computer and deleted after {keep} days.",
        "Private ones are encrypted on the phones and deleted after {dm} days.",
        "The two people of a private conversation set its term under «⚙» at the top of it: 1, 7 or 30 days."]),
    ("Protection of the chat", [
        "Only the two of you read a private chat: it is encrypted on the phones.",
        "Strict mode: the text is blurred and seen while you keep a finger on the chat. Your signature lies over it and stays on a screenshot.",
        "The phone does not prevent screenshots."]),
    ("The app has not been opened yet", [
        "A private message stays on your phone and goes by itself when the person opens FLOKTRON. A reminder has been sent to them.",
        "A file can be sent after that."]),
    ("Voice message", [
        "Up to 2 minutes. Recording not saved: press 🎤 again.",
        "Recording unavailable: on this phone voice messages can only be listened to."]),
    ("Call", [
        "Sound and picture go between the two devices, encrypted. FLOKTRON does not record them.",
        "Ordinary connection: the other person may learn your network address.",
        "Quiet hours: no signal goes to the phone, the call is seen only on an open page.",
        "Not connected: check the internet and call again. If it repeats, tell the manager.",
        "The microphone is busy: close the other app.",
        "The browser does not support calls or encryption: open the page in Safari or Chrome on the phone."]),
    ("Limits", [
        "Limit of messages and calls: again in a minute.",
        "Limit of files and questions: the next day.",
        "Limit of urgent ones: send an ordinary message or call."]),
    ("For the manager", [
        "Private conversations of the team: you see that one goes on, never what is in it.",
        "A conversation goes to the archive under «⚙» at the top of it, and can come back. «Delete» erases it for good."], "boss")]),
"prefs": ("Notifications", [
    ("Turn on", [
        "Press «Turn on notifications on this device» and allow them.",
        "«Test» sends a trial notification.",
        "iPhone: open from the icon on the home screen.",
        "Android: install the app from Chrome and open it from the icon.", "Off: a closed app does not tell about anything new.", "After the test minimise the app: the signal comes in a few seconds."]),
    ("Quiet", ["For an hour, until the end of the day or until you turn it off.", "«Quiet hours» repeat every day.", "🔴 «Urgent» always comes through."]),
    ("What to send", [
        "No tick: the conversation stays in the list but makes no sound.",
        "You choose whose messages in work conversations notify you.",
        "Private messages always notify only the two of you.",
        "A notification has no text of the message."]),
    ("Telegram", ["The bot sends one line: there is something new. No text and no names.", "An ordinary reminder at most once in 90 seconds. Quiet and quiet hours apply here too.", "Not connected: open the invite from your manager and press Start."])]),
"work": ("Work", [
    ("Who is at work", ["Who started, who is on a pause, who finished, and the hours of today.", "Hours are corrected in «Week», not here."]),
    ("Confirm place", ["The request goes to a person on shift. They decide whether to send one point.", "Outside the shift: only to a person who allowed it.", "There is no constant tracking.", "{p_ans} min to answer. At most once per {p_rep} min per person. The geopoint is kept for {p_keep} days.", "Outside the shift only the manager sends a request. 🌙 marks the people who allowed it.", "In quiet hours outside the shift no request goes. Otherwise 🔴 «Urgent» gives a signal even when quiet is on."], "place")]),
"mine": ("My receipts", [
    ("Hand in", [
        "«New receipt»: the photo, the amount, what for, where it belongs, the date on the receipt.",
        "«Scan the receipt»: the frame finds the receipt and takes the picture. Until the receipt is sent, the picture stays on the phone.",
        "The date is today: one button. Otherwise choose another date.", "A similar receipt was declined: choose whether it is the same one or another.", "A limited number of receipts is taken in an hour. The page shows the time of the next one.", "The session has ended: sign in again, the text you typed is saved."]),
    ("Receipt lost", ["Tick «Receipt lost» and attach the bank's confirmation.", "One payment as a PDF, not the whole statement."]),
    ("Which are taken", ["Receipts from {since} on, by the date on the receipt.", "Send an older one to the accountant by e-mail."], "since"),
    ("Personal", ["Personal purchases are not handed in here. Plain water for the work goes under «Materials»."], "nofood"),
    ("Mismatch", ["The system compares the photo with what you typed.", "The amount is above the total, but it is right: send it again as it is. It goes on with a mark.",
        "Any other mismatch: press «Explain». Without it the receipt does not move.",
        "A last day may be named in the notification. With no explanation by then the receipt counts as not accepted: it is not refunded and cannot be handed in again."], "explain"),
    ("Decision", [
        "A crew leader or the manager confirms the receipt. Nobody confirms their own.",
        "Answer a question in the receipt itself. With no answer it is not refunded.",
        "The amount of a confirmed receipt became higher: it is confirmed once more.",
        "Declined: it may be handed in once more, until the end of the month of the refusal, with an explanation. After that the receipt is closed without a refund.",
        "The second refusal is final."]),
    ("Refund", ["The company transfers the money. The system makes no payments.", "Refunded in full: the receipt is closed.", "Refunded in part: press «Money arrived» or «Not arrived yet»."]),
    ("Archive", ["«Closed receipts» are shown for 60 days. The record itself is not deleted."])]),
"receipts": ("Receipts", [
    ("Buttons", [
        "«To confirm»: the receipts of your people that wait for a decision.",
        "«My receipts»: your own. On top are those that wait for a decision; longer than three days are red. What is finished is folded at the bottom."]),
    ("For the accountant", ["To refund, not confirmed yet, closed. The accountant and the manager see it."], "acc"),
    ("Hand in", ["The photo, the amount, what for, where it belongs, the date on the receipt.", "Receipt lost: the bank's confirmation of one payment, as a PDF."]),
    ("Which are taken", ["Receipts from {since} on, by the date on the receipt.", "Send an older one to the accountant by e-mail."], "since"),
    ("Personal", ["Personal purchases are not handed in here. Plain water for the work goes under «Materials»."], "nofood"),
    ("Decision", [
        "The person's crew leader or the manager confirms the receipt.",
        "«Question» returns it to the person. With no answer the receipt is not refunded.",
        "The amount of a confirmed receipt became higher: it waits for confirmation again.",
        "«Decline» is with the manager, and with the accountant after an explanation. The person is notified.",
        "«Write» opens the private chat, «Back» returns to the receipt.", "Nobody confirms their own receipt."]),
    ("Mismatch", ["The system compares the photo with what was typed.", "An amount above the total, sent again as it is, comes to you with a mark.",
        "Any other mismatch: the person explains. The accountant decides such a receipt; with none, the manager.",
        "A last day may be named in the notification. With no explanation by then the receipt counts as not accepted: it is not refunded and cannot be handed in again."], "explain"),
    ("Once more", ["A declined receipt may be handed in once more, until the end of the month of the refusal, with an explanation. After that it is closed without a refund.", "It is marked in red: «Handed in for the second time».", "The second refusal is final."]),
    ("Refund", ["The money goes through the bank. The system makes no payments.", "After the transfer press «Refunded».", "«Part of the amount»: give the amount and the reason."]),
    ("Keeping", ["Refunded and declined receipts are under «🗄».", "The system does not delete the records and the photos."])]),
"week": ("My week", [
    ("Marks", ["The hours come from the buttons «Start», «Pause» and «End».", "A mistake in a mark: the crew leader or the manager corrects the day.", "The page shows the hours from start to end, with the lunch in them. The accountant counts the lunch by the contract."]),
    ("The end is not marked", ["The clock stops at 00:00. After midnight a shift starts with a new «Start». A night shift by the contract goes on to its end by the contract.", "Without «End» only the working time by the contract counts.", "Started after the working time, on a day off or with no time in the contract: 0 hours.", "More or fewer hours in fact: «Change hours»."], "midnight"),
    ("Change hours", ["Choose the day and how many hours to add or take off.", "The hours count after the decision of the crew leader or the manager.", "Open until the week is approved."]),
    ("Submit the week", ["Press «Submit the week» once, at the end of the week.", "The crew leader or the manager approves it.", "Returned: the reason is on the page, submit it again."]),
    ("Deadline", ["On Tuesday at 00:00 a week not approved is accepted by itself."], "auto"),
    ("After the approval", ["The week is closed, only the manager can change it.", "The accountant marks «Paid». The system does not count rates and pay."]),
    ("Keeping", ["The record is kept for pay, on the company's computer.", "Something is wrong: write to your crew leader in «Chat»."]),
    ("My year", ["Every week of the year stays there, you can come back to any."])]),
"team_week": ("Team week", [
    ("Check", ["The button with a person's name: hours, days and receipts. Tap it to open.", "The search finds a part of a name, in Latin and Cyrillic letters.", "On top are the weeks that wait for a decision; longer than three days are red. «More» opens the rest, what is approved is folded at the bottom."]),
    ("The end is not marked", ["The clock stops at 00:00. After midnight a shift starts with a new «Start». A night shift by the contract goes on to its end by the contract.", "Without «End» only the working time by the contract counts.", "Started after the working time, on a day off or with no time in the contract: 0 hours.", "The person sends other hours with «Change hours», the crew leader or the manager accepts or rejects them."], "midnight"),
    ("Correct", ["«Correct a day»: start, end and the reason. The reason is written in «Journal of actions».", "«Extra hours»: from 15 minutes to 8 hours, on a line of their own.", "The earlier mark is kept."]),
    ("Approve", ["«Approve» closes the week.", "«Return»: write what is wrong. The person submits the week again.", "Nobody approves their own hours. The manager's week is approved when submitted."]),
    ("Deadline", ["On Tuesday at 00:00 a week not approved is accepted by itself.", "A correction of a closed week goes as a line into the open week."], "auto"),
    ("Pay", ["The accountant or the manager marks «Paid».", "The system does not count rates and pay."])]),
"year": ("Year", [("What is here", ["Every week of the year: hours, what is approved, what is paid.", "Tap the line of a week, it opens."])]),
"sites": ("Sites", [
    ("List", ["Tap the name of a site or a vehicle: its page opens.", "You see only those you have access to. The finished ones are folded at the bottom."]),
    ("New site", ["The manager or a head of department adds a site.", "Its conversation and passport appear together with it.", "«Vehicle»: the plate or inventory number, make and model."], "lead"),
    ("Keeping", ["The conversation is kept through the building and the warranty, then {site} months after the final act.", "The passport is kept until the manager deletes it."]),
    ("The archive of sites", ["A site put away is at the bottom of the list. It can be brought back."], "boss")]),
"site": ("Site", [
    ("New entry", [
        "What was done, a tape-measure reference, a photo.",
        "Write a spot down before it is covered: pipes, cables, hatches.",
        "The phone's GPS is wrong by 3–10 m. The tape measure and a photo with a landmark are more exact.",
        "The crew leader confirms a worker's entry.", "Important spots are recorded before they are covered: pipes, cables, hatches, underfloor heating."]),
    ("Passport", ["An entry can be corrected, the earlier version is kept.", "«Print»: the passport as a PDF."]),
    ("Archive", ["By month and with a search.", "«To the passport» copies a message with its photo into the passport. There it stays after the conversation is deleted."]),
    ("The stage of the site", ["«Handed over»: the date of the act and the warranty by the contract.", "«Finally closed»: from the date of the act the conversation is kept {site} months."], "lead"),
    ("Archive and deletion", [
        "The archive holds test, wrong and outdated entries. They are not in the passport or the print.",
        "An entry in the archive is edited after it is brought back to the passport.",
        "Only the manager archives and deletes a site. Deletion starts from the archive, the name of the site is typed exactly.",
        "A copy of an entry is saved as a new entry, photos are not copied."]),
    ("Geopoint request", [
        "The person decides whether to send one geopoint. The answer goes into the site report.",
        "Outside the shift: only to those who allowed it, and not in their quiet hours."], "place"),
    ("For the manager", ["«To the archive»: the site leaves the list, nothing is erased.", "«Delete for good»: only from the archive. The passport, the photos and the conversation are erased and cannot be brought back."], "boss")]),
"car": ("Vehicle", [
    ("The passport of the vehicle", ["Write down handover, return, service and damage, with photos.", "Give the mileage or engine hours and the fuel.", "Photograph the sides in the same order: then they can be compared.", "Photos are kept without hidden fields. The date of an entry is set by the person who wrote it.", "Handover and return: photos from all sides, mileage, fuel. Workshop: what was wrong and what was done."]),
    ("Before and after", ["Two entries with photos side by side.", "By default: the latest handover and the latest return.", "A person compares. The system does not look for damage."]),
    ("Document deadlines", ["The date is typed from the document.", "The manager is reminded 30 days before, 7 days before and when the date has passed."]),
    ("Written off", ["«Written off»: the conversation is kept {site} months more.", "The passport stays."], "lead"),
    ("Guest (a garage)", [
        "A guest sees only the passport of this vehicle: no chats, archive, people or tasks.",
        "A guest proposes an entry about their work, you confirm it.",
        "A guest is a new person added in «👥 Team» as a worker without a crew."], "lead")]),
"team": ("Team", [
    ("People and groups", ["«People»: everyone accepted, the last added on top. A card shows the name, the position and the lead.", "«Change» opens the profile: sign-in, contacts, language, role, place in the team, work time.", "No position filled in: the card has no such line. The position of a tester is marked with a colour.", "«Groups»: sites, crews and departments. Tap the name of a group, its people open.", "Contacts are kept only on the company's computer.", "The person fills in the «About me» card on their phone.", "A closed group: its people stay in the team. It can be brought back at the bottom of «Groups».", "The session has ended: sign in, open «👥 Team» and press «Continue». Unsaved changes stay on the phone."]),
    ("Take a person on", ["«Add a member»: the form, the role, who they report to.", "Show the QR code or send the link to the person privately, not to a group. «Copy the message»: the link with an explanation for the person.", "The code and the link are shown for 3 minutes and only while the page is open.", "The link works for 24 hours while no phone is added yet. Expired: «Change» → «New link».", "The person confirms the phone and the e-mail themselves.", "Only the person presses Start in Telegram and turns on the sign-in protection on their phone.", "No Telegram username: leave the field empty.", "QR code: the member points the phone camera at it.", "The number is not confirmed: press «📱 Confirm phone», or the person writes /phone to the bot.", "Work time needs a first name and a surname. A nickname is possible only with access to the page alone.", "Access to the page only: one link, a nickname instead of a name is fine."]),
    ("Group", ["«New group»: the kind, the name, the people, the lead.", "One person can be in several groups.", "The conversation of a group appears in «Chat» by itself; a site also gets a passport.", "Only accepted people are connected, without a new invite. The lead is picked from the people of the group.", "A member can leave the group: «Leave» in the conversation of the group.", "The crew of a person changes, the conversation of the crew changes too."]),
    ("Hours by the contract", ["«Work time»: yes or no.", "Hours a day are needed for overtime, lunch is taken off by the contract.", "«Company schedule»: the start, the end, the working days and the lunch, one for all. A day without «End» is counted by it.", "A new schedule or lunch counts for weeks not approved yet.", "For a person only what differs from it is filled in.", "The mark «no schedule set» on the page of the week: neither the company nor the person has a time, the hours do not count."]),
    ("New link", ["It is in the profile: «Change» → «New link».", "One for every case: the person has not signed in yet, the link expired, the phone is replaced or lost.", "The previous link and the notifications stop at once. For a person who has already signed in the system asks first.", "The bot is not connected yet: the message also has a new invite to the bot."]),
    ("Take a person off", ["The page, «Chat» and the bot close at once.", "Private conversations and the card «About me» are erased and cannot be brought back.", "The name, hours, receipts and work messages stay.", "There are hours or receipts: the record cannot be deleted, it stays in the archive.", "Hours not approved yet are approved after the switch-off too: «Team week».", "People report to this person: give them another head first."])]),
"nodes": ("My groups", [
    ("Group", ["«New group»: the kind, the name, the people, the lead.", "Only your own people, already accepted, can be added.", "The chat of the group appears by itself."]),
    ("Change", ["«Take off» removes a person from the group. They stay in the team.", "A closed group can be brought back at the bottom of the list."]),
    ("New person", ["The manager takes new people on."])]),
"partners": ("Partners", [
    ("Our profile", ["The ticks: what linked companies see.", "People, phones, receipts and hours never get here.", "You open the sites for checking a partner yourself. FLOKTRON does not take their data."]),
    ("Link companies", ["«Make a code» and give it to the partner. The code works once, for 24 hours.", "Put the partner's code into the field and press «Link».", "«Close access» works at once."]),
    ("Link for an investor", ["A page with the ticked fields, for 7 to 90 days.", "The link closes by itself."])]),
"books": ("Accounting", [
    ("Buttons", ["«Supplier invoices»: the company's open invoices.", "«Receipts to refund»: confirmed, waiting for the transfer.", "«Receipts not confirmed yet»: waiting for a lead.", "«Money not arrived»: the person has not received the transfer."]),
    ("Receipts of the month", ["Confirmed receipts by the day of the purchase, by kind.", "Declined and unconfirmed ones are not here."]),
    ("Access", ["Full access: the chief accountant and the manager.", "An assistant accountant sees the last 60 days, without the export."])]),
"export": ("Export", [
    ("Period", ["Last month, 6 months, a year, any month or your own dates.", "The language of the table is chosen on top."]),
    ("Format", ["«Excel»: a table of the period.", "«Month pack»: an archive for the accountant."]),
    ("After the export", ["Every export is written into the journal.", "The system files nothing with the tax office."])]),
"invoices": ("Supplier invoices", [
    ("List", ["Only the invoices the manager let through.", "A new supplier first waits for the manager.", "Tap the line of an invoice: the amount, the date due, the way of the document.", "The company's AI assistant reads the invoice. The amounts and the payment are checked by the program, without AI."]),
    ("Decide", ["The company's, personal or not accepted.", "The chief accountant or the manager decides. A decision can be undone.", "The system pays nothing."])]),
"journal": ("Journal of actions", [
    ("What is here", ["Who did what: receipts, weeks, decisions. Only the manager sees it."]),
    ("Find", ["Today, yesterday, 7 days, a month or your own period."]),
    ("Download", ["Excel or TXT for the chosen period. The file has every line."])]),
"me": ("About me", [
    ("Card", ["Fill in only what you want to show.", "The manager and those who can write to you privately see the card.", "Others see your hobbies only with the tick."]),
    ("Work name", ["Your colleagues see you so. A nickname is fine.", "Only the manager and the accountant see the name of the contract.", "The manager changes the role.", "The name looks like your real one: it is easy to recognise you by it. You may keep it or change it.", "The name does not repeat the name of another person and is written in one alphabet."]),
    ("Take my card", ["«FLOKTRON file» for another company or a business card for the phone.", "Contacts, the photo and hobbies go into the file by the ticks.", "Hours, pay, messages and the role never do."]),
    ("Fill in from a file", ["The fields fill in by themselves. Check them and press «Save»."])]),
"dbg": ("Debuggers", [
    ("What is here", ["Screenshots and notes about faults sent to the bot.", "Pictures are kept for 30 days. The question about the access date: «Allow» extends it, without an answer it ends on its day."]),
    ("Sort out", ["«In work», «Fixed», «Rejected» or «Put off».", "«A task for the assistant» makes a file and a line for your assistant."])]),
"dept": ("Departments", [
    ("What is here", ["Photos, files and notes people sent to the bot.", "Files are kept for 30 days.", "The manager switches a department on: in «👥 Team» or in the settings of the bot."]),
    ("Sort out", ["«Taken», «Rejected», «Later» or «In work».", "«Task» sends your words to the conversation of the group.", "«To a site» writes it into the passport of a site, with the photo."])]),
"desk": ("Desk", [
    ("Notes", [
        "Kept only on this computer, apart from the work data.",
        "Not opened for 90 days: the note goes to the archive. The search finds it there too.",
        "Up to 5 000 characters. A longer text is split into linked parts.",
        "⌘/Ctrl + Enter saves."]),
    ("Team", [
        "Contacts are kept only on this computer.",
        "The ready message is sent to the person privately, not to a group.",
        "The person presses Start in Telegram and turns on the sign-in protection on their own phone.",
        "Only accepted people are connected. The lead is picked from the people of the group.",
        "A crew in the archive: its people stay in the team. It can be brought back at the bottom of the list."]),
    ("Chat and geopoints", [
        "The desk shows the names of conversations and counters. The text stays in the chat.",
        "A geopoint request goes to a person on shift. They decide whether to send it. There are no coordinates on the desk."]),
    ("Meetings and results", [
        "Only official meeting addresses are shown. You open the link yourself.",
        "Results: save the captions or the chat of the meeting, or put a file into the inbox folder."]),
    ("Restore point", [
        "A copy of your settings at one moment. The first one is made by the morning run.",
        "A return first saves the settings of now, so it can be undone too.",
        "The database, letters and documents are not touched."]),
    ("Header", [
        "The buttons can be dragged. A double click on the free space brings back the earlier look. A button of your own opens an https:// link in a new tab.",
        "No room: take ☆ off another button."]),
    ("Debuggers", [
        "A screenshot or a note sent to the bot appears here. Pictures are kept for 30 days.",
        "A task for the assistant: a ready file and a line for the chat with it."])]),
}

LV = {
"m": ("Šodien", [
    ("Pārskats", ["«Jāizlemj»: uzdevumi, kas gaida jūsu atbildi.", "«Ziņas»: 3 dienu jaunumi, atbilde nav vajadzīga.", "Pieskarieties pogai, atvērsies saraksts."]),
    ("Izlemt uzdevumu", [
        "Velciet pa labi: izdarīts. Pa kreisi: nav vajadzīgs. Pogas dara to pašu.",
        "Kļūda: «Atcelt» ekrāna apakšā. Vēlāk: poga «Nesen aizvērti».",
        "💤 atliek: uz rītdienu, uz 3 dienām, uz nedēļu. Atlikšanas reižu skaits ir ierobežots.",
        "Atliktais atgriežas pats.", "Vairs atlikt nevar: paliek ✅ vai ⛔.", "Darbs jāpārtaisa: iemeslu un foto ierakstiet «Rakstīt par šo uzdevumu».", "Nav sakaru: atzīme paliek tālrunī un aiziet pati."]),
    ("Ziņas", ["Izlasījāt: velciet pa labi vai nospiediet «Noņemt».", "Čeks vai saruna atveras ar pogu tieši no ziņas."]),
    ("Darba laiks", [
        "«Sāku», «Pauze» un «Beidzu» atzīmē maiņu.",
        "📍 Ģeopunkts tiek saglabāts vienu reizi, nospiežot «Sāku», ar jūsu atļauju tālrunī.", "Bez atļaujas atzīme saglabājas bez ģeopunkta.",
        "Nav savienojuma: atzīme ar savu laiku paliek tālrunī un aiziet pati."], "time"),
    ("Iestatījumi", [
        "«Kur sūtīt uzdevumus»: Telegram, šī lapa vai e-pasts.",
        "Ikona iPhone tālrunī: «Kopīgot», tad «Pievienot sākuma ekrānam».",
        "Ikona Android tālrunī: Chrome izvēlne ⋮, «Instalēt lietotni».", "Lietotne ntfy: pievienojiet tajā lapā norādīto adresi. Pienāk tikai ziņa par jaunu uzdevumu, bez vārdiem un summām."]),
    ("Ģeopunkta pieprasījums", [
        "Jūs pats izlemjat, vai sūtīt vienu ģeopunktu. Tas aiziet tikai pēc jūsu pieskāriena.",
        "Ārpus darba laika var atteikt bez paskaidrojuma.",
        "Ģeopunkts tiek glabāts {p_keep} dienas."], "place")]),
"chat": ("Čats", [
    ("Sarunas", ["Augšā komandas un brigāžu sarunas, zemāk cilvēki.", "Lai rakstītu personīgi, pieskarieties lietotāja vārdam sarakstā.", "Meklē pēc vārda, amata, brigādes un sarunas."]),
    ("Ziņa", [
        "Var sūtīt tekstu, foto, PDF un balss ziņu līdz 2 minūtēm.",
        "Darba sarunas ziņu var pārvērst uzdevumā: izvēlieties cilvēku un termiņu.",
        "Summas, rekvizītus un paroles ziņās neraksta."]),
    ("Steidzami un jautājums", [
        "🔴 «Steidzami» pienāk arī klusumā. Ne vairāk kā {urgent} diennaktī.",
        "❓ «Vajadzīga atbilde» uzdod jautājumu tam, kas ir augstāk.",
        "Nav atbildes {wait} darba laika minūtes: jautājums pāriet līmeni augstāk."]),
    ("Glabāšana", [
        "Darba sarunas glabājas uzņēmuma datorā un tiek dzēstas pēc {keep} dienām.",
        "Personīgās ir šifrētas tālruņos un tiek dzēstas pēc {dm} dienām.",
        "Personīgās sarunas termiņu maina tās dalībnieki zem «⚙» sarunas augšā: 1, 7 vai 30 dienas."]),
    ("Sarakstes aizsardzība", [
        "Privāto saraksti lasa tikai abi dalībnieki: tā ir šifrēta tālruņos.",
        "Stingrais režīms: teksts ir izpludināts un redzams, kamēr turat pirkstu uz sarakstes. Pāri ir jūsu paraksts, tas paliek ekrānuzņēmumā.",
        "Tālrunis ekrānuzņēmumus neaizliedz."]),
    ("Lietotne vēl nav atvērta", [
        "Privātā ziņa glabājas jūsu tālrunī un aiziet pati, kad cilvēks atver FLOKTRON. Atgādinājums viņam nosūtīts.",
        "Failu var nosūtīt pēc tam."]),
    ("Balss ziņa", [
        "Līdz 2 minūtēm. Ieraksts nav saglabāts: nospiediet 🎤 vēlreiz.",
        "Ieraksts nav pieejams: šajā tālrunī balss ziņas var tikai klausīties."]),
    ("Zvans", [
        "Skaņa un attēls iet starp abām ierīcēm šifrēti. FLOKTRON tos neieraksta.",
        "Parasts savienojums: sarunbiedrs var uzzināt jūsu tīkla adresi.",
        "Klusās stundas: signāls uz tālruni nepienāk, zvans redzams tikai atvērtā lapā.",
        "Nav savienojuma: pārbaudiet internetu un zvaniet vēlreiz. Ja atkārtojas, pasakiet vadītājam.",
        "Mikrofons aizņemts: aizveriet otru lietotni.",
        "Pārlūkprogramma neatbalsta zvanus vai šifrēšanu: atveriet lapu tālruņa Safari vai Chrome."]),
    ("Limiti", [
        "Ziņu un zvanu limits: atkārtoti pēc minūtes.",
        "Failu un jautājumu limits: nākamajā dienā.",
        "Steidzamo limits: nosūtiet parastu ziņu vai piezvaniet."]),
    ("Vadītājam", [
        "Komandas personīgās sarunas: redzams, ka saruna notiek. Saturs nav redzams.",
        "Sarunu var ielikt arhīvā zem «⚙» sarunas augšā un atgriezt. «Dzēst» to izdzēš pavisam."], "boss")]),
"prefs": ("Paziņojumi", [
    ("Ieslēgt", [
        "Nospiediet «Ieslēgt paziņojumus šajā ierīcē» un atļaujiet.",
        "«Pārbaudīt» atsūta izmēģinājuma paziņojumu.",
        "iPhone: atveriet no ikonas sākuma ekrānā.",
        "Android: instalējiet lietotni no Chrome un atveriet no ikonas.", "Izslēgti: aizvērta lietotne par jauno neziņo.", "Pēc pārbaudes samaziniet lietotni: signāls pienāks pēc dažām sekundēm."]),
    ("Klusums", ["Uz stundu, līdz dienas beigām vai kamēr neizslēgsiet.", "«Klusās stundas» atkārtojas katru dienu.", "🔴 «Steidzami» pienāk vienmēr."]),
    ("Ko sūtīt", [
        "Noņemts ķeksis: saruna paliek sarakstā, bet neskan.",
        "Var izvēlēties, par kura ziņām darba sarunās paziņot.",
        "Par personīgajām ziņām vienmēr uzzina tikai jūs divi.",
        "Paziņojumā nav ziņas teksta."]),
    ("Telegram", ["Bots atsūta vienu rindu: ir jaunumi. Bez teksta un vārdiem.", "Parasts atgādinājums ne biežāk kā reizi 90 sekundēs. Klusums un klusās stundas darbojas arī šeit.", "Nav pieslēgts: atveriet vadītāja ielūgumu un nospiediet Start."])]),
"work": ("Darbs", [
    ("Kas ir darbā", ["Kas sāka, kas ir pauzē, kas beidza, un šodienas stundas.", "Stundas labo sadaļā «Nedēļa», nevis šeit."]),
    ("Apstiprināt vietu", ["Lūgums aiziet cilvēkam maiņā. Viņš pats izlemj, vai sūtīt vienu punktu.", "Ārpus maiņas: tikai tam, kas pats to atļāvis.", "Pastāvīgas izsekošanas nav.", "Atbildei {p_ans} min. Vienam cilvēkam ne biežāk kā reizi {p_rep} min. Ģeopunkts tiek glabāts {p_keep} dienas.", "Ārpus maiņas pieprasījumu sūta tikai vadītājs. 🌙 atzīmē tos, kas to atļāva.", "Klusajās stundās ārpus maiņas pieprasījums neaiziet. Citkārt 🔴 «Steidzami» dod signālu arī klusumā."], "place")]),
"mine": ("Mani čeki", [
    ("Iesniegšana", [
        "«Jauns čeks»: foto, summa, kam, kur attiecināt, datums uz čeka.",
        "«Skenēt čeku»: rāmis pats atrod čeku un uzņem attēlu. Līdz čeka nosūtīšanai attēls paliek tālrunī.",
        "Datums ir šodienas: viena poga. Citādi izvēlieties citu datumu.", "Līdzīgs čeks jau noraidīts: izvēlieties, vai tas ir tas pats vai cits.", "Stundā tiek pieņemts ierobežots čeku skaits. Lapā norādīts nākamā laiks.", "Sesija beigusies: pieslēdzieties vēlreiz, ievadītais teksts ir saglabāts."]),
    ("Čeks pazaudēts", ["Atzīmējiet «Čeks pazaudēts» un pievienojiet bankas apstiprinājumu.", "Vajadzīgs viens maksājums PDF formātā, nevis viss izraksts."]),
    ("Kurus pieņem", ["Čekus no {since}, pēc datuma uz čeka.", "Vecāku čeku nosūtiet grāmatvedim pa e-pastu."], "since"),
    ("Personīgi", ["Personīgos pirkumus šeit neiesniedz. Parasts ūdens darbam ir sadaļā «Materiāli»."], "nofood"),
    ("Nesakritība", ["Sistēma salīdzina foto ar to, ko ierakstījāt.", "Summa ir lielāka par kopsummu, bet pareiza: iesniedziet vēlreiz tāpat. Čeks aizies ar atzīmi.",
        "Cita nesakritība: nospiediet «Paskaidrot». Bez paskaidrojuma čeks nevirzās.",
        "Paziņojumā var būt norādīta pēdējā diena. Ja līdz tai paskaidrojuma nav, čeks netiek pieņemts: naudu par to neatmaksā, un vēlreiz to iesniegt nevar."], "explain"),
    ("Lēmums", [
        "Čeku apstiprina brigadieris vai vadītājs. Savu čeku neviens neapstiprina.",
        "Uz jautājumu atbildiet pašā čekā. Bez atbildes naudu neatmaksā.",
        "Apstiprināta čeka summa kļuva lielāka: to apstiprina vēlreiz.",
        "Noraidīts: var iesniegt vēl vienu reizi, līdz atteikuma mēneša beigām, ar paskaidrojumu. Pēc tam čeks ir slēgts bez atmaksas.",
        "Otrais atteikums ir galīgs."]),
    ("Atmaksa", ["Naudu pārskaita uzņēmums. Sistēma maksājumus neveic.", "Atmaksāts pilnībā: čeks ir slēgts.", "Atmaksāta daļa: nospiediet «Nauda saņemta» vai «Vēl nav saņemta»."]),
    ("Arhīvs", ["«Slēgtie čeki» redzami 60 dienas. Pats ieraksts netiek dzēsts."])]),
"receipts": ("Čeki", [
    ("Pogas", [
        "«Apstiprināt»: jūsu cilvēku čeki, kas gaida lēmumu.",
        "«Mani čeki»: jūsu pašu. Augšā čeki, kas gaida lēmumu; ilgāk par trim dienām atzīmēti sarkanā. Pabeigtais ir sakļauts apakšā."]),
    ("Grāmatvedim", ["Atmaksai, vēl neapstiprinātie, slēgtie. To redz grāmatvedis un vadītājs."], "acc"),
    ("Iesniegšana", ["Foto, summa, kam, kur attiecināt, datums uz čeka.", "Čeks pazaudēts: bankas apstiprinājums par vienu maksājumu, PDF formātā."]),
    ("Kurus pieņem", ["Čekus no {since}, pēc datuma uz čeka.", "Vecāku čeku nosūtiet grāmatvedim pa e-pastu."], "since"),
    ("Personīgi", ["Personīgos pirkumus šeit neiesniedz. Parasts ūdens darbam ir sadaļā «Materiāli»."], "nofood"),
    ("Lēmums", [
        "Čeku apstiprina dalībnieka brigadieris vai vadītājs.",
        "«Jautājums» atgriež čeku dalībniekam. Bez atbildes naudu neatmaksā.",
        "Apstiprināta čeka summa kļuva lielāka: tas atkal gaida apstiprinājumu.",
        "«Noraidīt» var vadītājs, pēc paskaidrojuma arī grāmatvedis. Dalībnieks saņem paziņojumu.",
        "«Rakstīt» atver personīgo čatu, «Atpakaļ» atgriež pie čeka.", "Savu čeku neviens neapstiprina pats."]),
    ("Nesakritība", ["Sistēma salīdzina foto ar ierakstīto.", "Summa, kas lielāka par kopsummu un iesniegta vēlreiz tāpat, pie jums nonāk ar atzīmi.",
        "Cita nesakritība: dalībnieks paskaidro. Par šādu čeku lemj grāmatvedis, ja tāda nav, vadītājs.",
        "Paziņojumā var būt norādīta pēdējā diena. Ja līdz tai paskaidrojuma nav, čeks netiek pieņemts: naudu par to neatmaksā, un vēlreiz to iesniegt nevar."], "explain"),
    ("Vēl viena reize", ["Noraidītu čeku var iesniegt vēl vienu reizi, līdz atteikuma mēneša beigām, ar paskaidrojumu. Pēc tam čeks ir slēgts bez atmaksas.", "Tāds čeks ir atzīmēts sarkanā: «Iesniegts otro reizi».", "Otrais atteikums ir galīgs."]),
    ("Atmaksa", ["Naudu pārskaita caur banku. Sistēma maksājumus neveic.", "Pēc pārskaitījuma nospiediet «Atmaksāts».", "«Daļa summas»: norādiet summu un iemeslu."]),
    ("Glabāšana", ["Atmaksātie un noraidītie čeki ir zem «🗄».", "Ierakstus un foto sistēma nedzēš."])]),
"week": ("Mana nedēļa", [
    ("Atzīmes", ["Stundas nāk no pogām «Sāku», «Pauze» un «Beidzu».", "Kļūda atzīmē: dienu labo brigadieris vai vadītājs.", "Lapā ir stundas no sākuma līdz beigām, pusdienas nav atskaitītas. Pusdienas pēc līguma ņem vērā grāmatvedis."]),
    ("Beigas nav atzīmētas", ["Skaitītājs apstājas plkst. 00:00. Pēc pusnakts maiņa sākas ar jaunu «Sāku». Nakts maiņa pēc līguma turpinās līdz līguma beigu laikam.", "Bez «Beidzu» skaita tikai darba laiku pēc līguma.", "Sākts pēc darba laika, brīvdienā vai bez laika līgumā: 0 stundu.", "Stundu patiesībā ir vairāk vai mazāk: «Mainīt stundas»."], "midnight"),
    ("Mainīt stundas", ["Izvēlieties dienu un cik stundu pielikt vai atņemt.", "Stundas skaita pēc brigadiera vai vadītāja lēmuma.", "Pieejams, kamēr nedēļa nav apstiprināta."]),
    ("Iesniegt nedēļu", ["«Iesniegt nedēļu» spiež vienu reizi, nedēļas beigās.", "Nedēļu apstiprina brigadieris vai vadītājs.", "Atgriezta: iemesls ir lapā, iesniedziet vēlreiz."]),
    ("Termiņš", ["Otrdien plkst. 00:00 neapstiprināta nedēļa tiek pieņemta pati."], "auto"),
    ("Pēc apstiprināšanas", ["Nedēļa ir slēgta, mainīt to var tikai vadītājs.", "«Izmaksāts» atzīmē grāmatvedis. Likmes un algu sistēma neaprēķina."]),
    ("Glabāšana", ["Uzskaite ir vajadzīga samaksai un glabājas uzņēmuma datorā.", "Kaut kas nav pareizi: rakstiet brigadierim sadaļā «Čats»."]),
    ("Mans gads", ["Visas gada nedēļas paliek tur, pie jebkuras var atgriezties."])]),
"team_week": ("Brigādes nedēļa", [
    ("Pārbaudīt", ["Poga ar lietotāja vārdu: stundas, dienas un čeki. Pieskarieties tai, lai atvērtu.", "Meklēšana saprot vārda daļu, latīņu un kirilicas burtiem.", "Augšā nedēļas, kas gaida lēmumu; ilgāk par trim dienām atzīmētas sarkanā. «Vēl» atver pārējo, apstiprinātais ir sakļauts apakšā."]),
    ("Beigas nav atzīmētas", ["Skaitītājs apstājas plkst. 00:00. Pēc pusnakts maiņa sākas ar jaunu «Sāku». Nakts maiņa pēc līguma turpinās līdz līguma beigu laikam.", "Bez «Beidzu» skaita tikai darba laiku pēc līguma.", "Sākts pēc darba laika, brīvdienā vai bez laika līgumā: 0 stundu.", "Citas stundas dalībnieks norāda ar «Mainīt stundas», brigadieris vai vadītājs tās pieņem vai noraida."], "midnight"),
    ("Labot", ["«Labot dienu»: sākums, beigas un iemesls. Iemesls ir lapā «Darbību žurnāls».", "«Papildu stundas»: no 15 minūtēm līdz 8 stundām, atsevišķā rindā.", "Iepriekšējā atzīme saglabājas."]),
    ("Apstiprināt", ["«Apstiprināt» slēdz nedēļu.", "«Atgriezt»: uzrakstiet, kas nav pareizi. Dalībnieks iesniegs nedēļu vēlreiz.", "Savas stundas neviens neapstiprina. Vadītāja nedēļa tiek apstiprināta iesniedzot."]),
    ("Termiņš", ["Otrdien plkst. 00:00 neapstiprināta nedēļa tiek pieņemta pati.", "Slēgtas nedēļas labojums ir rinda atvērtajā nedēļā."], "auto"),
    ("Samaksa", ["«Izmaksāts» atzīmē grāmatvedis vai vadītājs.", "Likmes un algu sistēma neaprēķina."])]),
"year": ("Gads", [("Kas šeit ir", ["Visas gada nedēļas: stundas, kas apstiprināts, kas izmaksāts.", "Pieskarieties nedēļas rindai, tā atvērsies."])]),
"sites": ("Objekti", [
    ("Saraksts", ["Pieskarieties objekta vai auto nosaukumam: atvērsies lapa.", "Redzami tikai tie, kuriem jums ir piekļuve. Pabeigtie ir sakļauti apakšā."]),
    ("Jauns objekts", ["Objektu izveido vadītājs vai nodaļas vadītājs.", "Kopā ar objektu parādās saruna un pase.", "«Auto»: valsts vai inventāra numurs, marka un modelis."], "lead"),
    ("Glabāšana", ["Sarakste glabājas visu būvniecības un garantijas laiku, tad vēl {site} mēn. pēc galīgā akta.", "Pase glabājas, kamēr to neizdzēš vadītājs."]),
    ("Objektu arhīvs", ["Noņemtais objekts ir saraksta apakšā. To var atgriezt."], "boss")]),
"site": ("Objekts", [
    ("Jauns ieraksts", [
        "Kas izdarīts, piesaiste ar mērlenti, foto.",
        "Mezglu pieraksta, pirms to aizsedz: caurules, kabeļus, lūkas.",
        "Tālruņa GPS kļūdās par 3–10 m. Mērlente un foto ar orientieri ir precīzāki.",
        "Dalībnieka ierakstu apstiprina brigadieris.", "Svarīgos mezglus ieraksta, pirms tos aizsedz: caurules, kabeļus, lūkas, silto grīdu."]),
    ("Pase", ["Ierakstu var labot, iepriekšējais variants saglabājas.", "«Drukāt»: pase PDF formātā."]),
    ("Arhīvs", ["Pa mēnešiem un ar meklēšanu.", "«Uz pasi» pārnes ziņu ar foto uz pasi. Tur tā paliek arī pēc sarakstes dzēšanas."]),
    ("Objekta posms", ["«Nodots»: akta datums un garantija pēc līguma.", "«Galīgi slēgts»: no akta datuma sarakste glabājas {site} mēn."], "lead"),
    ("Arhīvs un dzēšana", [
        "Arhīvā ir testa, kļūdainie un novecojušie ieraksti. Pasē un izdrukā tie nenonāk.",
        "Arhīva ierakstu labo pēc atgriešanas pasē.",
        "Objektu arhivē un dzēš tikai vadītājs. Dzēšana sākas no arhīva, objekta nosaukumu ievada precīzi.",
        "Ieraksta kopija tiek saglabāta kā jauns ieraksts, foto netiek kopēti."]),
    ("Ģeopunkta pieprasījums", [
        "Cilvēks pats izlemj, vai sūtīt vienu ģeopunktu. Atbilde nonāk objekta atskaitē.",
        "Ārpus maiņas: tikai tiem, kas to atļāva, un ne viņu klusajās stundās."], "place"),
    ("Vadītājam", ["«Uz arhīvu»: objekts pazūd no saraksta, nekas netiek dzēsts.", "«Dzēst pavisam»: tikai no arhīva. Tiek dzēsta pase, foto un sarakste, atgriezt nevar."], "boss")]),
"car": ("Auto", [
    ("Transportlīdzekļa pase", ["Pierakstiet izsniegšanu, atgriešanu, apkopi un bojājumus, ar foto.", "Norādiet nobraukumu vai motorstundas un degvielu.", "Fotografējiet puses vienā secībā: tad tās var salīdzināt.", "Foto tiek glabāti bez slēptajiem laukiem. Ieraksta datumu norāda tās autors.", "Izsniegšana un atgriešana: foto no visām pusēm, nobraukums, degviela. Serviss: kas bija bojāts un kas izdarīts."]),
    ("Pirms un pēc", ["Divi ieraksti ar foto blakus.", "Pēc noklusējuma: pēdējā izsniegšana un pēdējā atgriešana.", "Salīdzina cilvēks. Sistēma bojājumus nemeklē."]),
    ("Dokumentu termiņi", ["Datumu ieraksta no dokumenta.", "Vadītājs saņem atgādinājumu 30 dienas iepriekš, 7 dienas iepriekš un kad termiņš pagājis."]),
    ("Norakstīšana", ["«Norakstīts»: sarakste glabājas vēl {site} mēn.", "Pase paliek."], "lead"),
    ("Viesis (autoserviss)", [
        "Viesis redz tikai šīs mašīnas pasi: bez sarakstes, arhīva, cilvēkiem un uzdevumiem.",
        "Viesis piedāvā ierakstu par savu darbu, jūs to apstiprināt.",
        "Viesis ir jauns cilvēks, pievienots «👥 Komanda» kā darbinieks bez brigādes."], "lead")]),
"team": ("Komanda", [
    ("Cilvēki un grupas", ["«Cilvēki»: visi pieņemtie, pēdējie pievienotie augšā. Kartītē ir vārds, amats un vadītājs.", "«Labot» atver profilu: pieslēgšanās, kontakti, valoda, loma, vieta komandā, darba laiks.", "Amats nav norādīts: kartītē šīs rindas nav. Testētāja amats ir izcelts ar krāsu.", "«Grupas»: objekti, brigādes un nodaļas. Pieskarieties grupas nosaukumam, atvērsies tās cilvēki.", "Kontakti glabājas tikai uzņēmuma datorā.", "Kartīti «Par mani» dalībnieks aizpilda pats savā telefonā.", "Slēgta grupa: tās cilvēki paliek komandā. Grupu var atgriezt cilnes «Grupas» apakšā.", "Sesija beigusies: pieslēdzieties, atveriet «👥 Komanda» un nospiediet «Turpināt». Nesaglabātais paliek tālrunī."]),
    ("Pieņemt cilvēku", ["«Pievienot dalībnieku»: anketa, loma, kam pakļauts.", "Parādiet QR kodu vai nosūtiet saiti cilvēkam personīgi, nevis grupā. «Kopēt ziņu»: saite ar paskaidrojumu cilvēkam.", "Kods un saite redzami 3 minūtes un tikai, kamēr lapa ir atvērta.", "Saite darbojas 24 stundas, kamēr tālrunis vēl nav pievienots. Beigusies: «Labot» → «Jauna saite».", "Tālruni un e-pastu apstiprina pats cilvēks.", "Start Telegram un pieteikšanās aizsardzību ieslēdz tikai pats cilvēks savā telefonā.", "Telegram lietotājvārda nav: atstājiet lauku tukšu.", "QR kods: dalībnieks notēmē uz to tālruņa kameru.", "Numurs nav apstiprināts: nospiediet «📱 Apstiprināt tālruni», vai cilvēks raksta botam /phone.", "Darba laika uzskaitei vajadzīgs vārds un uzvārds. Segvārds iespējams tikai ar piekļuvi vienai lapai.", "Piekļuve tikai lapai: viena saite, vārda vietā var būt segvārds."]),
    ("Grupa", ["«Jauna grupa»: tips, nosaukums, cilvēki, vecākais.", "Viens cilvēks var būt vairākās grupās.", "Grupas saruna sadaļā «Čats» parādās pati, objektam arī pase.", "Pieslēdz tikai pieņemtos cilvēkus, bez jauna ielūguma. Vecāko izvēlas no grupas cilvēkiem.", "Dalībnieks var iziet no grupas pats: «Iziet» grupas sarunā.", "Mainās cilvēka grupa, mainās arī grupas saruna."]),
    ("Stundas pēc līguma", ["«Darba laika uzskaite»: jā vai nē.", "Stundas dienā vajadzīgas virsstundām, pusdienas atskaita pēc līguma.", "«Uzņēmuma grafiks»: sākums, beigas, darba dienas un pusdienas, viens visiem. Pēc tā skaita dienu bez «Beidzu».", "Jaunais grafiks un pusdienas attiecas uz neapstiprinātajām nedēļām.", "Cilvēkam aizpilda tikai to, kas atšķiras.", "Atzīme «grafiks nav norādīts» nedēļas lapā: laika nav ne uzņēmumam, ne cilvēkam, stundas neskaita."]),
    ("Jauna saite", ["Atrodas profilā: «Labot» → «Jauna saite».", "Viena visiem gadījumiem: cilvēks vēl nav pieslēdzies, saite beigusies, tālrunis nomainīts vai pazaudēts.", "Iepriekšējā saite un paziņojumi uzreiz pārstāj darboties. Ja cilvēks jau bija pieslēdzies, sistēma vispirms prasa apstiprinājumu.", "Bots vēl nav pievienots: ziņā būs arī jauns ielūgums botā."]),
    ("Atslēgt cilvēku", ["Lapa, «Čats» un bots aizveras uzreiz.", "Personīgās sarunas un kartīte «Par mani» tiek dzēstas, atgriezt nevar.", "Vārds, stundas, čeki un darba sarakste paliek.", "Ir stundas vai čeki: ierakstu dzēst nevar, tas paliek arhīvā.", "Neapstiprinātās stundas apstiprina arī pēc atslēgšanas: «Brigādes nedēļa».", "Ir padotie: vispirms norādiet viņiem citu vadītāju."])]),
"nodes": ("Manas grupas", [
    ("Grupa", ["«Jauna grupa»: tips, nosaukums, cilvēki, vecākais.", "Pievienot var tikai savus, jau pieņemtus cilvēkus.", "Grupas čats parādās pats."]),
    ("Mainīt", ["«Atslēgt» noņem cilvēku no grupas. Komandā viņš paliek.", "Slēgtu grupu var atgriezt saraksta apakšā."]),
    ("Jauns cilvēks", ["Jaunus cilvēkus pieņem vadītājs."])]),
"partners": ("Partneri", [
    ("Mūsu profils", ["Ķekši: ko redz saistītie uzņēmumi.", "Cilvēki, tālruņi, čeki un stundas šeit nenonāk.", "Vietnes partnera pārbaudei atverat jūs pats. FLOKTRON to datus neņem."]),
    ("Saistīt uzņēmumus", ["«Izveidot kodu» un nododiet to partnerim. Kods ir vienreizējs, darbojas 24 stundas.", "Partnera kodu ielīmējiet laukā un nospiediet «Saistīt».", "«Slēgt piekļuvi» darbojas uzreiz."]),
    ("Saite investoram", ["Lapa ar atzīmētajiem laukiem, no 7 līdz 90 dienām.", "Saite aizveras pati."])]),
"books": ("Grāmatvedība", [
    ("Pogas", ["«Piegādātāju rēķini»: uzņēmuma atvērtie rēķini.", "«Čeki atmaksai»: apstiprināti, gaida pārskaitījumu.", "«Čeki vēl nav apstiprināti»: gaida vadītāju.", "«Nauda nav saņemta»: dalībnieks nav saņēmis pārskaitījumu."]),
    ("Mēneša čeki", ["Apstiprinātie čeki pēc pirkuma dienas, pa izdevumu veidiem.", "Noraidīto un neapstiprināto šeit nav."]),
    ("Piekļuve", ["Pilna piekļuve: galvenais grāmatvedis un vadītājs.", "Grāmatveža palīgs redz pēdējās 60 dienas, bez izguves."])]),
"export": ("Izguve", [
    ("Periods", ["Iepriekšējais mēnesis, 6 mēneši, gads, jebkurš mēnesis vai savi datumi.", "Tabulas valodu izvēlas augšā."]),
    ("Formāts", ["«Excel»: perioda tabula.", "«Mēneša pakete»: arhīvs grāmatvedim."]),
    ("Pēc izguves", ["Katra izguve tiek ierakstīta žurnālā.", "Sistēma nodokļu iestādei neko neiesniedz."])]),
"invoices": ("Piegādātāju rēķini", [
    ("Saraksts", ["Tikai rēķini, ko vadītājs ir izlaidis.", "Jauns piegādātājs vispirms gaida vadītāja lēmumu.", "Pieskarieties rēķina rindai: summa, termiņš, dokumenta ceļš.", "Rēķinu nolasa uzņēmuma MI palīgs. Summas un maksājumu pārbauda programma, bez MI."]),
    ("Izlemt", ["Uzņēmuma, personīgs vai nav pieņemts.", "Lemj galvenais grāmatvedis vai vadītājs. Lēmumu var atsaukt.", "Sistēma neko neapmaksā."])]),
"journal": ("Darbību žurnāls", [
    ("Kas šeit ir", ["Kas ko izdarīja: čeki, nedēļas, lēmumi. Redz tikai vadītājs."]),
    ("Atrast", ["Šodien, vakar, 7 dienas, mēnesis vai savs periods."]),
    ("Lejupielādēt", ["Excel vai TXT par izvēlēto periodu. Failā ir visas rindas."])]),
"me": ("Par mani", [
    ("Kartīte", ["Aizpildiet tikai to, ko vēlaties parādīt.", "Kartīti redz vadītājs un tie, kas var jums rakstīt personīgi.", "Hobijus citi redz tikai ar ķeksi."]),
    ("Darba vārds", ["Tā jūs redz kolēģi. Var būt segvārds.", "Vārdu no līguma redz tikai vadītājs un grāmatvedis.", "Lomu maina vadītājs.", "Vārds līdzinās īstajam: pēc tā jūs viegli atpazīt. To var atstāt vai mainīt.", "Vārds neatkārto cita cilvēka vārdu un ir rakstīts vienā alfabētā."]),
    ("Paņemt kartīti", ["«FLOKTRON fails» citam uzņēmumam vai vizītkarte tālrunim.", "Kontakti, foto un hobiji nonāk failā pēc ķekšiem.", "Stundas, samaksa, sarakste un loma failā nenonāk."]),
    ("Ievadīt no faila", ["Lauki aizpildīsies paši. Pārbaudiet un nospiediet «Saglabāt»."])]),
"dbg": ("Atkļūdotāji", [
    ("Kas šeit ir", ["Ekrānuzņēmumi un piezīmes par kļūdām, kas atsūtītas botam.", "Attēlus glabā 30 dienas. Jautājums par piekļuves termiņu: «Atļaut» to pagarina, bez atbildes tā beidzas savā dienā."]),
    ("Izskatīt", ["«Darbā», «Izlabots», «Noraidīts» vai «Atlikt».", "«Uzdevums asistentam» sagatavo failu un rindu jūsu asistentam."])]),
"dept": ("Nodaļas", [
    ("Kas šeit ir", ["Foto, faili un piezīmes, ko dalībnieki atsūtīja botam.", "Failus glabā 30 dienas.", "Nodaļu ieslēdz vadītājs: sadaļā «👥 Komanda» vai bota iestatījumos."]),
    ("Izskatīt", ["«Pieņemts», «Noraidīts», «Vēlāk» vai «Darbā».", "«Uzdevums» nosūta jūsu vārdus grupas sarunā.", "«Uz objektu» ieraksta objekta pasē, ar foto."])]),
"desk": ("Pults", [
    ("Piezīmes", [
        "Glabājas tikai šajā datorā, atsevišķi no darba datiem.",
        "Nav atvērta 90 dienas: piezīme aiziet arhīvā. Meklēšana to atrod arī tur.",
        "Līdz 5 000 zīmēm. Garāks teksts tiek sadalīts saistītās daļās.",
        "⌘/Ctrl + Enter saglabā."]),
    ("Komanda", [
        "Kontakti glabājas tikai šajā datorā.",
        "Gatavo ziņu sūta cilvēkam personīgi, ne grupā.",
        "Start Telegram un pieteikšanās aizsardzību ieslēdz pats cilvēks savā telefonā.",
        "Pieslēdz tikai pieņemtos cilvēkus. Vecāko izvēlas no grupas cilvēkiem.",
        "Grupa arhīvā: tās cilvēki paliek komandā. Grupu var atgriezt saraksta apakšā."]),
    ("Saziņa un ģeopunkti", [
        "Pultī redzami sarunu nosaukumi un skaitītāji. Teksts paliek sarakstē.",
        "Ģeopunkta pieprasījums aiziet cilvēkam maiņā. Viņš pats izlemj, vai to sūtīt. Pultī koordinātu nav."]),
    ("Sapulces un rezultāti", [
        "Rāda tikai oficiālas sapulču adreses. Saiti atverat jūs pats.",
        "Rezultāti: saglabājiet sapulces subtitrus vai tērzēšanu vai ielieciet failu ienākošo mapē."]),
    ("Atjaunošanas punkts", [
        "Jūsu iestatījumu kopija vienā brīdī. Pirmo izveido rīta palaišana.",
        "Atgriešana vispirms saglabā pašreizējos iestatījumus, tāpēc arī to var atcelt.",
        "Datubāze, vēstules un dokumenti netiek skarti."]),
    ("Galvene", [
        "Pogas var pārvilkt. Dubultklikšķis brīvajā vietā atgriež iepriekšējo izskatu. Sava poga atver https:// saiti jaunā cilnē.",
        "Vietas nav: noņemiet ☆ citai pogai."]),
    ("Atkļūdotāji", [
        "Botam nosūtīts ekrānuzņēmums vai piezīme parādās šeit. Attēli glabājas 30 dienas.",
        "Uzdevums asistentam: gatavs fails un rinda čatam ar to."])]),
}

RU = {
"m": ("Сегодня", [
    ("Обзор", [
        "«Нужно решить»: дела, которые ждут вашего ответа.",
        "«Сообщения»: новости за 3 дня, отвечать на них не нужно.",
        "Нажмите на кнопку, откроется список."]),
    ("Решить дело", [
        "Смахните вправо: сделано. Влево: не нужно. Кнопки делают то же.",
        "Ошиблись: «Отменить» внизу экрана. Позже: кнопка «Закрыто недавно».",
        "💤 откладывает: на завтра, на 3 дня, на неделю. Число откладываний ограничено.",
        "Отложенное возвращается само.", "Откладывать больше нельзя: остаётся ✅ или ⛔.", "Работу нужно переделать: причину и фото напишите в «Написать по делу».", "Нет связи: отметка сохраняется в телефоне и уходит сама."]),
    ("Сообщения", ["Прочитали: смахните вправо или нажмите «Убрать».", "Чек или разговор открывается кнопкой прямо из сообщения."]),
    ("Рабочее время", [
        "«Начал», «Пауза» и «Закончил» отмечают смену.",
        "📍 Геоточка записывается один раз, при нажатии «Начал», с вашего разрешения в телефоне.",
        "Без разрешения отметка сохраняется без геоточки.",
        "Нет связи: отметка сохраняется в телефоне со своим временем и уходит сама."], "time"),
    ("Настройки", [
        "«Куда присылать дела»: Telegram, эта страница или почта.",
        "Значок на iPhone: «Поделиться», затем «На экран Домой».",
        "Значок на Android: меню ⋮ в Chrome, «Установить приложение».", "Приложение ntfy: добавьте в нём адрес, указанный на странице. Приходит только сообщение о новом деле, без имён и сумм."]),
    ("Запрос геоточки", [
        "Вы сами решаете, отправить ли одну геоточку. Она уходит только по вашему нажатию.",
        "Вне рабочего времени можно отказаться без объяснений.",
        "Геоточка хранится {p_keep} дней."], "place")]),
"chat": ("Связь", [
    ("Разговоры", [
        "Сверху разговоры команды и бригад, ниже люди.",
        "Написать лично: нажмите на имя пользователя в списке.",
        "Поиск ищет по имени, должности, бригаде и разговору."]),
    ("Сообщение", [
        "Можно отправить текст, фото, PDF и голосовое до 2 минут.",
        "Сообщение из рабочего разговора можно сделать делом: выбрать человека и срок.",
        "Суммы, реквизиты и пароли в сообщениях не пишут."]),
    ("Срочно и вопрос", [
        "🔴 «Срочно» приходит даже в тишине. Не больше {urgent} в сутки.",
        "❓ «Нужен ответ» ставит вопрос тому, кто выше.",
        "Нет ответа {wait} минут рабочего времени: вопрос уходит на уровень выше."]),
    ("Хранение", [
        "Рабочие разговоры хранятся на компьютере фирмы и удаляются через {keep} дн..",
        "Личные зашифрованы на телефонах и удаляются через {dm} дн.",
        "Срок личного разговора меняют его участники под «⚙» вверху разговора: 1, 7 или 30 дней."]),
    ("Защита переписки", [
        "Личную переписку читают только двое: она зашифрована на телефонах.",
        "Строгий режим: текст размыт и виден, пока вы держите палец на переписке. Поверх лежит ваша подпись, она остаётся на снимке экрана.",
        "Снимок экрана телефон не запрещает."]),
    ("Приложение ещё не открыто", [
        "Личное сообщение хранится в вашем телефоне и уходит само, когда человек откроет FLOKTRON. Напоминание ему отправлено.",
        "Файл можно отправить после этого."]),
    ("Голосовое", [
        "До 2 минут. Запись не сохранена: нажмите 🎤 ещё раз.",
        "Запись недоступна: на этом телефоне голосовые можно только слушать."]),
    ("Звонок", [
        "Звук и изображение идут между двумя устройствами в зашифрованном виде. FLOKTRON их не записывает.",
        "Обычное соединение: собеседник может узнать адрес вашей сети.",
        "Тихие часы: сигнал на телефон не приходит, звонок виден только на открытой странице.",
        "Нет соединения: проверьте интернет и повторите. Если повторяется, сообщите управляющему.",
        "Микрофон занят: закройте другое приложение.",
        "Браузер не поддерживает звонки или шифрование: откройте страницу в Safari или Chrome на телефоне."]),
    ("Лимиты", [
        "Лимит сообщений и вызовов: повторите через минуту.",
        "Лимит файлов и вопросов: на следующий день.",
        "Лимит срочных: отправьте обычное сообщение или позвоните."]),
    ("Для управляющего", [
        "Личные разговоры команды: видно, что разговор идёт. Содержание не видно.",
        "Разговор можно убрать в архив под «⚙» вверху разговора и вернуть. После удаления вернуть его нельзя."], "boss")]),
"prefs": ("Уведомления", [
    ("Включить", [
        "Нажмите «Включить уведомления на этом устройстве» и разрешите.",
        "«Проверить» присылает пробное уведомление.",
        "iPhone: откройте со значка на экране «Домой».",
        "Android: установите приложение из Chrome и откройте со значка.", "Выключены: закрытое приложение не сообщит о новом.", "После проверки сверните приложение: сигнал придёт через несколько секунд."]),
    ("Тишина", ["На час, до конца дня или пока не выключите.", "«Тихие часы» повторяются каждый день.", "🔴 «Срочно» приходит всегда."]),
    ("Что присылать", ["Снятая галочка: разговор остаётся в списке, но не звонит.", "Можно выбрать, от кого уведомлять в рабочих разговорах.", "О личных сообщениях уведомления приходят всегда только вам двоим.", "В уведомлении нет текста сообщения."]),
    ("Telegram", ["Бот присылает одну строку: есть новое. Без текста и имён.", "Обычное напоминание не чаще раза в 90 секунд. Тишина и тихие часы действуют и здесь.", "Не подключён: откройте приглашение руководителя и нажмите Start."])]),
"work": ("Работа", [
    ("Кто на работе", ["Кто начал, кто на паузе, кто закончил, и часы за сегодня.", "Часы исправляются в «Моя неделя», а не здесь."]),
    ("Подтвердить место", [
        "Просьба уходит человеку на смене. Он сам решает, отправить ли одну точку.",
        "Вне смены: только тому, кто сам это разрешил.",
        "Постоянного слежения нет.", "На ответ {p_ans} мин. Одному человеку не чаще раза в {p_rep} мин. Геоточка хранится {p_keep} дней.", "Вне смены запрос отправляет только управляющий. 🌙 отмечает тех, кто это разрешил.", "В тихие часы вне смены запрос не уходит. В остальное время 🔴 «Срочно» подаёт сигнал и при включённой тишине."], "place")]),
"mine": ("Мои чеки", [
    ("Подача", [
        "«Новый чек»: фото, сумма, на что, куда отнести, число на чеке.",
        "«Сканировать чек»: рамка сама находит чек и делает снимок. До отправки чека снимок остаётся в телефоне.",
        "Число совпадает с сегодняшним: одна кнопка. Иначе выберите другое число.", "Похожий чек уже отклонён: выберите, тот же это чек или другой.", "За час принимается ограниченное число чеков. На странице указано время следующего.", "Сеанс завершён: войдите снова, введённый текст сохранён."]),
    ("Чек потерян", ["Отметьте «Чек потерян» и приложите подтверждение банка.", "Нужен один платёж в PDF, не вся выписка."]),
    ("Какие принимаются", ["Чеки с {since}, по дате на чеке.", "Более старый отправьте бухгалтеру письмом."], "since"),
    ("Личное", ["Личные покупки сюда не подаются. Обычная вода для работы идёт в «Материалы»."], "nofood"),
    ("Расхождение", ["Система сверяет фото с тем, что вы указали.", "Сумма больше итога, но верная: подайте ещё раз так же. Чек уйдёт на проверку с пометкой.",
        "Другое расхождение: нажмите «Пояснить». Без пояснения чек не рассматривается.",
        "В уведомлении может быть назван последний день. Если до него нет пояснения, чек считается не принятым: деньги по нему не возмещаются, подать его снова нельзя."], "explain"),
    ("Решение", [
        "Чек подтверждает руководитель или управляющий. Свой чек никто не подтверждает.",
        "На вопрос ответьте в самом чеке. Без ответа чек не возмещается.",
        "Сумма подтверждённого чека стала больше: его подтверждают ещё раз.",
        "Не принят: подать ещё раз можно один раз, до конца месяца отказа, с пояснением. Срок прошёл: чек закрыт без возмещения.",
        "Второй отказ окончательный."]),
    ("Возмещение", [
        "Деньги переводит фирма. Система платежей не делает.",
        "Возмещён полностью: чек закрыт.",
        "Возмещена часть: нажмите «Деньги пришли» или «Ещё не пришли»."]),
    ("Архив", ["«Закрытые чеки» видны 60 дней. Сама запись не удаляется."])]),
"receipts": ("Чеки", [
    ("Кнопки", [
        "«Подтвердить»: чеки ваших людей, которые ждут решения.",
        "«Мои чеки»: ваши собственные. Сверху чеки, которые ждут решения; дольше трёх дней отмечены красным. Законченное свёрнуто внизу."]),
    ("Для бухгалтера", ["К возмещению, ещё не подтверждённые, закрытые. Её видят бухгалтер и управляющий."], "acc"),
    ("Подача", [
        "Фото, сумма, на что, куда отнести, число на чеке.",
        "Чек потерян: подтверждение банка об одном платеже, в PDF."]),
    ("Какие принимаются", ["Чеки с {since}, по дате на чеке.", "Более старый отправьте бухгалтеру письмом."], "since"),
    ("Личное", ["Личные покупки сюда не подаются. Обычная вода для работы идёт в «Материалы»."], "nofood"),
    ("Решение", [
        "Чек подтверждает руководитель участника или управляющий.",
        "«Вопрос» возвращает чек участнику. Без ответа чек не возмещается.",
        "Сумма подтверждённого чека стала больше: он снова ждёт подтверждения.",
        "«Отклонить» может управляющий, после пояснения и бухгалтер. Участник получит уведомление.",
        "«Написать» открывает личный чат, «Назад» возвращает к чеку.", "Свой чек никто не подтверждает."]),
    ("Расхождение", ["Система сверяет фото с тем, что указано.", "Сумма больше итога, поданная ещё раз так же, приходит к вам с пометкой.",
        "Другое расхождение: участник даёт пояснение. Такой чек решает бухгалтер, без него управляющий.",
        "В уведомлении может быть назван последний день. Если до него нет пояснения, чек считается не принятым: деньги по нему не возмещаются, подать его снова нельзя."], "explain"),
    ("Повторная подача", [
        "Отклонённый чек подаётся ещё один раз, до конца месяца отказа, с пояснением. Срок прошёл: чек закрыт без возмещения.",
        "Такой чек отмечен красным: «Подан второй раз».",
        "Второй отказ окончательный."]),
    ("Возмещение", [
        "Деньги переводят через банк. Система платежей не делает.",
        "После перевода нажмите «Возмещено».",
        "«Часть суммы»: укажите сумму и причину."]),
    ("Хранение", ["Возмещённые и отклонённые чеки лежат под «🗄».", "Записи и фото система не удаляет."])]),
"week": ("Моя неделя", [
    ("Отметки", [
        "Часы идут от кнопок «Начал», «Пауза» и «Закончил».",
        "Ошибка в отметке: день исправляет бригадир или управляющий.",
        "На странице часы от начала до конца, без вычета обеда. Обед по договору учитывает бухгалтер."]),
    ("Окончание не отмечено", ["Счётчик останавливается в 00:00. После полуночи смена начинается новым нажатием «Начал». Ночная смена по договору идёт до конца по договору.", "Без «Закончил» засчитывается только рабочее время по договору.", "Начало после рабочего времени, в выходной или без времени в договоре: 0 часов.", "Часов на самом деле больше или меньше: «Изменить часы»."], "midnight"),
    ("Изменить часы", ["Выберите день и сколько часов добавить или убавить.", "Часы считаются после решения бригадира или управляющего.", "Доступно, пока неделя не утверждена."]),
    ("Подать неделю", ["«Подать неделю» нажимают один раз, в конце недели.", "Неделю утверждает бригадир или управляющий.", "Вернули: причина написана на странице, подайте снова."]),
    ("Срок", ["Во вторник в 00:00 неутверждённая неделя принимается сама."], "auto"),
    ("После утверждения", ["Неделя закрыта, изменить её может только управляющий.", "«Выплачено» отмечает бухгалтер. Ставки и суммы система не считает."]),
    ("Хранение", ["Учёт ведётся для оплаты и хранится на компьютере фирмы.", "Что-то не так: напишите бригадиру в «Связи»."]),
    ("Мой год", ["Все недели года остаются там, к любой можно вернуться."])]),
"team_week": ("Неделя бригады", [
    ("Проверить", ["Кнопка с именем пользователя: часы, дни и чеки. Нажмите на неё, чтобы открыть.", "Поиск понимает часть имени, латиницей и кириллицей.", "Сверху недели, которые ждут решения; дольше трёх дней отмечены красным. «Ещё» открывает остальное, утверждённое свёрнуто внизу."]),
    ("Окончание не отмечено", ["Счётчик останавливается в 00:00. После полуночи смена начинается новым нажатием «Начал». Ночная смена по договору идёт до конца по договору.", "Без «Закончил» засчитывается только рабочее время по договору.", "Начало после рабочего времени, в выходной или без времени в договоре: 0 часов.", "Другие часы участник указывает в «Изменить часы», бригадир или управляющий принимает их или отклоняет."], "midnight"),
    ("Исправить", [
        "«Исправить день»: начало, конец и причина. Причина записывается в «Журнал действий».",
        "«Дополнительные часы»: от 15 минут до 8 часов, отдельной строкой.",
        "Прежняя отметка сохраняется."]),
    ("Утвердить", [
        "«Утвердить неделю» закрывает её.",
        "«Вернуть»: напишите, что не так. Участник подаст неделю снова.",
        "Свои часы никто не утверждает. Неделя управляющего утверждается при подаче."]),
    ("Срок", ["Во вторник в 00:00 неутверждённая неделя принимается сама.", "Поправка закрытой недели идёт строкой в открытую неделю."], "auto"),
    ("Оплата", ["«Выплачено» отмечает бухгалтер или управляющий.", "Ставки и суммы система не считает."])]),
"year": ("Год", [("Что здесь", ["Все недели года: часы, что утверждено, что оплачено.", "Нажмите на строку недели, она откроется."])]),
"sites": ("Объекты", [
    ("Список", ["Нажмите на название объекта или машины: откроется страница.", "Видны только те, к которым у вас есть доступ. Законченные свёрнуты внизу."]),
    ("Новый объект", ["Объект добавляет управляющий или руководитель отдела.", "Вместе с объектом появляются разговор и паспорт.", "«Машина»: госномер или инвентарный номер, марка и модель."], "lead"),
    ("Хранение", [
        "Переписка хранится всю стройку и гарантию, затем {site} мес. после окончательного акта.",
        "Паспорт хранится, пока его не удалит управляющий."]),
    ("Архив объектов", ["Объект из архива находится внизу списка. Его можно вернуть."], "boss")]),
"site": ("Объект", [
    ("Новая запись", [
        "Что сделано, привязка рулеткой, фото.",
        "Узел записывают до того, как его закроют: трубы, кабели, люки.",
        "GPS телефона ошибается на 3–10 м. Рулетка и фото с ориентиром точнее.",
        "Запись участника подтверждает бригадир.", "Важные узлы записываются до того, как их закроют: трубы, кабели, люки, тёплый пол."]),
    ("Паспорт", ["Запись можно исправить, прежний вариант сохраняется.", "«Печать»: паспорт в PDF."]),
    ("Архив переписки", ["По месяцам и с поиском.", "«В паспорт» переносит сообщение с фото в паспорт. Там оно остаётся и после удаления переписки."]),
    ("Этап объекта", [
        "«Сдан»: дата акта и гарантия по договору.",
        "«Окончательно закрыт»: с даты акта переписка хранится {site} мес."], "lead"),
    ("Архив и удаление", [
        "В архиве лежат тестовые, ошибочные и устаревшие записи. В паспорт и в печать они не попадают.",
        "Запись из архива правят после возврата в паспорт.",
        "Объект убирает в архив и удаляет только управляющий. Удаление начинается из архива, название объекта вводится точно.",
        "Копия записи сохраняется как новая запись, фото не копируются."]),
    ("Запрос геоточки", [
        "Человек сам решает, отправить ли одну геоточку. Ответ попадает в отчёт объекта.",
        "Вне смены: только тем, кто это разрешил, и не в их тихие часы."], "place"),
    ("Для управляющего", [
        "«В архив»: объект уходит из списка, ничего не стирается.",
        "«Удалить навсегда»: только из архива. Паспорт, фото и переписка удаляются, вернуть их нельзя."], "boss")]),
"car": ("Машина", [
    ("Паспорт машины", ["Записывайте выдачу, возврат, обслуживание и повреждения, с фото.", "Укажите пробег или моточасы и топливо.", "Фотографируйте стороны машины в одном и том же порядке: тогда снимки можно сравнить.", "Фото хранятся без скрытых полей. Дату записи ставит тот, кто её написал.", "Выдача и возврат: фото со всех сторон, пробег, топливо. Сервис: с чем сдали и что сделали."]),
    ("До и после", ["Две записи с фото стоят рядом.", "По умолчанию: последняя выдача и последний возврат.", "Сравнение выполняет человек. Система повреждения не определяет."]),
    ("Сроки документов", ["Укажите дату, которая стоит в документе.", "Напоминание приходит управляющему за 30 дней, за 7 дней и когда срок пройдёт."]),
    ("Списание", ["«Снята с учёта»: переписка хранится ещё {site} мес.", "Паспорт машины остаётся."], "lead"),
    ("Гость (автосервис)", [
        "Гость видит только паспорт этой машины: без переписки, архива, людей и дел.",
        "Гость предлагает запись о своей работе, вы её подтверждаете.",
        "Гость: новый человек, добавленный в «👥 Команде» работником без бригады."], "lead")]),
"team": ("Команда", [
    ("Люди и группы", ["«Люди»: все принятые, последние добавленные наверху. На карточке имя, должность и руководитель.", "«Изменить» открывает профиль: вход, контакты, язык, роль, место в команде, рабочее время.", "Должность не указана: строки на карточке нет. Должность тестера выделена цветом.", "«Группы»: объекты, бригады и отделы. Нажмите на название группы, откроются её люди.", "Контакты хранятся только на компьютере фирмы.", "Карточку «О себе» участник заполняет сам на телефоне.", "Закрытая группа: её люди остаются в команде. Вернуть группу можно внизу вкладки «Группы».", "Сеанс завершён: войдите, откройте «👥 Команда» и нажмите «Продолжить». Несохранённое остаётся в телефоне."]),
    ("Принять человека", [
        "«Добавить участника»: анкета, роль, кому подчиняется.",
        "Покажите QR-код или отправьте ссылку человеку лично, не в группу. «Скопировать сообщение»: ссылка с пояснением для человека.",
        "Код и ссылка видны 3 минуты и только пока страница открыта.",
        "Ссылка действует 24 часа, если телефон ещё не добавлен. Истекла: «Изменить» → «Новая ссылка».",
        "Телефон и e-mail подтверждает сам человек.", "Start в Telegram и защиту входа включает только сам человек на своём телефоне.", "Имени в Telegram нет: оставьте поле пустым.", "QR-код: участник наводит на него камеру телефона.", "Номер не подтверждён: нажмите «📱 Подтвердить телефон», или человек пишет боту /phone.", "Для учёта рабочего времени нужны имя и фамилия. Никнейм возможен только при доступе к одной странице.", "Доступ только к странице: одна ссылка, вместо имени можно никнейм."]),
    ("Группа", ["«Новая группа»: тип, название, люди, старший.", "Один человек может быть в нескольких группах.", "Разговор группы появляется в «Связи» сам, у объекта ещё и паспорт.", "Подключаются только принятые люди, без нового приглашения. Старший выбирается из людей группы.", "Участник может выйти из группы сам: «Выйти» в разговоре группы.", "Сменилась группа человека, меняется и разговор группы."]),
    ("Часы по договору", ["«Учёт рабочего времени»: да или нет.", "Часы в день нужны для сверхурочных, обед вычитается по договору.", "«График фирмы»: начало, конец, рабочие дни и обед, один на всех. По нему считается день без «Закончил».", "Новый график и обед действуют для неутверждённых недель.", "У человека заполняется только отличие от графика фирмы.", "Отметка «график не указан» на странице недели: нет времени ни у фирмы, ни у человека, часы не считаются."]),
    ("Новая ссылка", ["Находится в профиле: «Изменить» → «Новая ссылка».", "Одна для всех случаев: человек ещё не вошёл, ссылка истекла, телефон заменён или потерян.", "Прежняя ссылка и уведомления сразу перестают работать. Если человек уже входил, система сначала спросит подтверждение.", "Бот ещё не подключён: в сообщении будет и новое приглашение в бот."]),
    ("Отключить человека", [
        "Страница, «Связь» и бот закрываются сразу.",
        "Личные разговоры и карточка «О себе» удаляются, вернуть их нельзя.",
        "Имя, часы, чеки и рабочая переписка остаются.", "Есть часы или чеки: запись удалить нельзя, она остаётся в архиве.", "Неутверждённые часы утверждаются и после отключения: «Неделя бригады».", "Есть подчинённые: сначала укажите им другого руководителя."])]),
"nodes": ("Мои группы", [
    ("Группа", ["«Новая группа»: тип, название, люди, старший.", "Подключить можно только своих, уже принятых людей.", "Общий чат группы появляется сам."]),
    ("Изменить", ["«Отключить» убирает человека из группы. В команде он остаётся.", "Закрытую группу можно вернуть внизу списка."]),
    ("Новый человек", ["Принимает управляющий."])]),
"partners": ("Партнёры", [
    ("Наш профиль", ["Галочки: что видят связанные фирмы.", "Люди, телефоны, чеки и часы сюда не попадают.", "Сайты для проверки партнёра открываете вы сами. FLOKTRON их данные не берёт."]),
    ("Связать фирмы", ["«Сделать код» и передайте его партнёру. Код одноразовый, действует 24 часа.", "Код партнёра вставьте в поле и нажмите «Связать».", "«Закрыть доступ» действует сразу."]),
    ("Ссылка для инвестора", ["Страница с отмеченными полями, от 7 до 90 дней.", "Ссылка закрывается сама."])]),
"books": ("Бухгалтерия", [
    ("Кнопки", [
        "«Счета поставщиков»: открытые счета фирмы.",
        "«Чеки к возмещению»: подтверждены, ждут перевода.",
        "«Чеки ещё не подтверждены»: ждут руководителя.",
        "«Деньги не пришли»: участник не получил перевод."]),
    ("Чеки за месяц", ["Подтверждённые чеки по дню покупки, по видам расхода.", "Отклонённых и неподтверждённых здесь нет."]),
    ("Доступ", ["Полный доступ: главный бухгалтер и управляющий.", "Помощник бухгалтера видит последние 60 дней, без выгрузки."])]),
"export": ("Выгрузка", [
    ("Период", ["Прошлый месяц, 6 месяцев, год, любой месяц или свои даты.", "Язык таблицы выбирается сверху."]),
    ("Формат", ["«Excel»: таблица за период.", "«Пакет месяца»: архив для бухгалтера."]),
    ("После выгрузки", ["Каждая выгрузка записывается в журнал.", "Система в налоговую ничего не подаёт."])]),
"invoices": ("Счета поставщиков", [
    ("Список", ["Только счета, которые управляющий пропустил.", "Новый поставщик сначала ждёт его решения.", "Нажмите на строку счёта: сумма, срок, путь документа.", "Счёт читает ИИ-помощник фирмы. Суммы и платёж сверяет программа, без ИИ."]),
    ("Решить", ["«Фирма», «Личное» или «Не принято».", "Решает главный бухгалтер или управляющий. Решение можно вернуть.", "Система ничего не оплачивает."])]),
"journal": ("Журнал действий", [
    ("Что здесь", ["Кто что сделал: чеки, недели, решения. Видит только управляющий."]),
    ("Найти", ["Сегодня, вчера, 7 дней, месяц или свой период."]),
    ("Скачать", ["Excel или TXT за выбранный период. В файле все строки."])]),
"me": ("О себе", [
    ("Карточка", ["Заполните только то, что хотите показать.", "Карточку видят управляющий и те, кто может писать вам лично.", "Хобби видны другим, только если стоит галочка."]),
    ("Рабочее имя", ["Так вас видят коллеги. Можно никнейм.", "Имя из договора видят только управляющий и бухгалтер.", "Роль меняет управляющий.", "Имя похоже на настоящее: по нему вас легко узнать. Его можно оставить или сменить.", "Имя не повторяет имя другого человека и пишется одним алфавитом."]),
    ("Забрать карточку", ["«Файл FLOKTRON» для другой фирмы или визитка для телефона.", "Контакты, фото и хобби попадают в файл по галочкам.", "Часы, оплаты, переписка и роль в файл не попадают."]),
    ("Занести из файла", ["Поля заполнятся сами. Проверьте и нажмите «Сохранить»."])]),
"dbg": ("Отладчики", [
    ("Что здесь", ["Скриншоты и пометки об ошибках, которые прислали боту.", "Картинки хранятся 30 дней. Вопрос о сроке доступа: «Разрешить» продлевает его, без ответа он закончится в свой день."]),
    ("Разобрать", ["«В работе», «Исправлено», «Отклонено» или «Отложить».", "«Задача для помощника» готовит файл и строку для вашего помощника."])]),
"dept": ("Отделы", [
    ("Что здесь", ["Фото, файлы и заметки, которые участники прислали боту.", "Файлы хранятся 30 дней.", "Отдел включает управляющий: в «👥 Команде» или в настройках бота."]),
    ("Разобрать", ["«Принято», «Отклонено», «Позже» или «В работе».", "«Задание» отправляет ваши слова в разговор группы.", "«В объект» записывает в паспорт объекта, с фото."])]),
"desk": ("Пульт", [
    ("Заметки", [
        "Хранятся только на этом компьютере, отдельно от рабочих данных.",
        "Не открывали 90 дней: заметка уходит в архив. Поиск находит её и там.",
        "До 5 000 знаков. Длинный текст делится на связанные части.",
        "⌘/Ctrl + Enter сохраняет."]),
    ("Команда", [
        "Контакты хранятся только на этом компьютере.",
        "Готовое сообщение отправляется человеку лично, не в группу.",
        "Start в Telegram и защиту входа включает сам человек на своём телефоне.",
        "Подключаются только принятые люди. Старший выбирается из людей группы.",
        "Группа в архиве: её люди остаются в команде. Вернуть группу можно внизу списка."]),
    ("Связь и геоточки", [
        "На пульте видны названия разговоров и счётчики. Текст остаётся в переписке.",
        "Запрос геоточки уходит человеку на смене. Он сам решает, отправить ли её. Координат на пульте нет."]),
    ("Встречи и итоги", [
        "Показываются только официальные адреса встреч. По ссылке вы переходите сами.",
        "Итоги: сохраните субтитры или чат встречи либо положите файл в папку входящих."]),
    ("Точка восстановления", [
        "Копия ваших настроек на один момент. Первая создаётся утренним прогоном.",
        "Возврат сначала сохраняет нынешние настройки, поэтому его тоже можно отменить.",
        "База, письма и документы не затрагиваются."]),
    ("Шапка", [
        "Кнопки перетаскиваются. Двойной щелчок по свободному месту возвращает прежний вид. Своя кнопка открывает ссылку https:// в новой вкладке.",
        "Мест нет: снимите ☆ с другой кнопки."]),
    ("Отладчики", [
        "Скриншот или пометка, отправленные боту, появляются здесь. Картинки хранятся 30 дней.",
        "Задача для помощника: готовый файл и строка для чата с ним."])]),
}

T = {"en": EN, "lv": LV, "ru": RU}
UI = {"en": dict(h="📖 Guide", copy="📋 Copy for the assistant", ok="✅ Copied", bad="Not copied",
                 ask="Explain in plain words how this works and answer my questions. Below is the guide from the program FLOKTRON, the page «{p}»."),
      "lv": dict(h="📖 Pamācība", copy="📋 Kopēt asistentam", ok="✅ Nokopēts", bad="Neizdevās nokopēt",
                 ask="Paskaidro vienkāršiem vārdiem, kā tas darbojas, un atbildi uz maniem jautājumiem. Zemāk ir pamācība no programmas FLOKTRON, lapa «{p}»."),
      "ru": dict(h="📖 Руководство", copy="📋 Скопировать для помощника", ok="✅ Скопировано", bad="Не скопировалось",
                 ask="Объясни простыми словами, как это работает, и ответь на мои вопросы. Ниже руководство из программы FLOKTRON, страница «{p}».")}
PATHS = {"/m": "m", "/m/chat": "chat", "/m/chat/prefs": "prefs", "/m/work": "work", "/m/receipts": "receipts", "/m/receipts/new": "mine",
         "/m/week": "week", "/m/week/team": "team_week", "/m/week/year": "year", "/m/site": "sites", "/m/site/o": "site", "/m/site/e": "site",
         "/m/site/a": "site", "/m/site/cmp": "car", "/m/team": "team", "/m/nodes": "nodes", "/m/partners": "partners", "/m/books": "books",
         "/m/books/export": "export", "/m/invoices": "invoices", "/m/journal": "journal", "/m/me": "me", "/m/dbg": "dbg", "/m/dept": "dept"}
END = '<div id="msg"></div>'
# Explanations between the buttons that the guide now says: they leave the page only together with the guide that says them.
SITE_H = ("pin_note", "sn.arch_note", "sn.log_note", "sn.e_note", "sn.e_offer_note", "sn.hist_note", "sn.saved_where", "sa.s_arch_note")
HINTS = {"m": [("channels_web", "i_hint"), ("channels_web", "home")], "work": [("place_page", k) for k in ("only", "off_note", "rules")], "chat": [("team_chat", "foot")],
         "prefs": [("team_chat", k) for k in ("quiet_note", "convs_note", "from_note", "from_dm", "dev_note", "tg_note")],
         "week": [("week", "note")], "year": [("week", "yr_keep")], "books": [("books", "rule")], "invoices": [("invoices_page", "intro")],
         "sites": [("sites", k) for k in ("foot", "new_note", "sa.list_note")], "site": [("sites", k) for k in ("stage_note", "gps_note") + SITE_H] + [("place_page", "sp_note")],
         "car": [("sites", k) for k in ("v_stage_note", "cmp_note", "g_note", "v_pfoot") + SITE_H], "partners": [("partners", k) for k in ("invite_sub", "inv_sub", "mine_sub", "check_sub")],
         "me": [("about_me", k) for k in ("sub", "name_h", "imp_s", "take_s")]}

CSS = """<style>.rkv{margin:22px 0 0;border:2px solid var(--line,#e3e6ea);border-radius:14px;background:var(--card,#fff);color:var(--ink,#1A365D)}
.rkv summary{margin:0;color:var(--ink,#1A365D);list-style:none;cursor:pointer;display:flex;align-items:center;gap:10px;box-sizing:border-box;min-height:52px;padding:10px 14px;font-weight:700;font-size:16px}
.rkv summary::-webkit-details-marker{display:none}.rkv summary::after{content:"";margin-left:auto;flex:none;width:9px;height:9px;border:solid currentColor;border-width:0 2px 2px 0;transform:rotate(45deg);opacity:.6}
.rkv details[open]>summary::after,.rkv[open]>summary::after{transform:rotate(-135deg)}.rkv details{border-top:1px solid var(--line,#e3e6ea)}
.rkv details summary i{flex:none;width:26px;height:26px;line-height:26px;text-align:center;border-radius:50%;background:#1A365D;color:#fff;font-style:normal;font-size:14px}
.rkv ul{margin:0;padding:0 16px 14px 50px;font-size:16px;line-height:1.45}.rkv li{margin:0 0 8px}
.rkv .rkc{border-top:1px solid var(--line,#e3e6ea);padding:12px 14px}.rkv .rkc button{width:100%;min-height:52px;border:0;border-radius:12px;background:#1d4ed8;color:#fff;font-size:16px;font-weight:700;cursor:pointer}
.rkv .rkc button.ok{background:#3b7a1f}.rkv textarea{position:absolute;left:-200vw;width:1px;height:1px;opacity:0}</style>"""

# navigator.clipboard may be closed (a page inside a frame, an old phone) — then the hidden field is selected and copied.
JS = r"""document.addEventListener('click',function(e){var b=e.target.closest&&e.target.closest('.rkv [data-rk]');if(!b)return;
var t=b.parentNode.querySelector('textarea'),n=b.getAttribute('data-rk');
function k(ok){b.textContent=b.getAttribute(ok?'data-ok':'data-bad');b.classList.toggle('ok',ok);setTimeout(function(){b.textContent=n;b.classList.remove('ok')},2500)}
function z(){var ok=false;try{t.focus({preventScroll:true});t.select();t.setSelectionRange(0,t.value.length);ok=document.execCommand('copy');t.blur()}catch(x){}k(ok)}
if(navigator.clipboard&&navigator.clipboard.writeText)navigator.clipboard.writeText(t.value).then(function(){k(true)},z);else z()});
(function(){var K='fk-gd'+location.pathname,r=0;try{r=performance.getEntriesByType('navigation')[0].type==='reload'}catch(x){}
function A(){return[].slice.call(document.querySelectorAll('details.rkv,.rkv details'))}
if(r)try{(JSON.parse(sessionStorage.getItem(K)||'[]')).forEach(function(i){var d=A()[i];if(d)d.open=true})}catch(x){}
document.addEventListener('toggle',function(e){if(e.target.closest&&e.target.closest('.rkv'))try{sessionStorage.setItem(K,JSON.stringify(A().map(function(d,i){return d.open?i:-1}).filter(function(i){return i>=0})))}catch(x){}},true)})();"""


def facts(cfg, u):
    """What of this company and this person changes the text: the role, what is switched on, the terms."""
    import channels as C
    import place_check as PC
    import receipts as RC
    import sites as ST
    import team_chat as TC
    import week as WK
    import worktime as WT
    rc, first = RC.scfg(cfg), RC.taken_from(cfg)
    w, chat, role = cfg.get("worktime") or {}, TC.scfg(cfg), TC.people(cfg).get(u["id"]) or {}
    pc = PC.cfg(w)
    return {"boss": bool(u.get("manager")), "lead": bool(u.get("manager")) or role.get("role") in ("boss", "head", "lead"),
            "guest": bool(TC.is_guest(role)), "acc": bool(role) and RC.sees_all(cfg, u["id"], TC.people(cfg)),
            "time": bool(u.get("time")) and bool(w.get("enabled")), "place": (w.get("place_check") or {}).get("enabled") is True,
            "explain": rc["explain"], "since": f"{first:%d.%m.%Y}" if first else "", "nofood": "food" not in rc["categories"], "auto": WK.auto(cfg), "midnight": bool(WT.midnight_cfg(w)), "keep": chat["keep_days"], "dm": chat["dm_days"],
            "urgent": TC.ucfg(cfg)["per_day"], "p_ans": pc["answer_min"], "p_rep": pc["repeat_min"], "p_keep": pc["keep_days"], "wait": TC.qcfg(cfg)["wait"], "site": ST.scfg(cfg)["keep_months"], "lang": C.lang_of(cfg)}


def key_of(path, body, f):
    """Which guide a page has; "" — none."""
    if f["guest"]:
        return ""
    k = PATHS.get(path, "")
    if k == "receipts" and not (f["lead"] or f["acc"]):
        return "mine"
    if k == "week" and 'id="lpq"' in body:                    # a person without own hours gets the week of the crew at this address
        return "team_week"
    return "car" if k == "site" and f["car"] else k


def is_car(cfg, path, query):
    """The page of a site at this address is the page of a vehicle or a machine."""
    import sites as ST
    q = re.search(r"(?:^|&)id=(\w{1,20})(?:&|$)", query)
    if not q or not path.startswith("/m/site/"):
        return False
    e = ST._entry(cfg, q.group(1)) if path == "/m/site/e" else None
    s = ST.site(cfg, e["site"] if e else q.group(1))
    return bool(s and ST.is_veh(s))


def stages(lang, key, f):
    return [(s[0], [re.sub(r"\{(\w+)\}", lambda m: str(f[m.group(1)]), x) for x in s[1]]) for s in T[lang][key][1] if len(s) < 3 or f.get(s[2])]


def text(lang, key, f):
    """The same words for the assistant: the request, the name of the page, the stages."""
    return UI[lang]["ask"].format(p=T[lang][key][0]) + "\n\n" + "\n\n".join(
        f"{i}. {h}\n" + "\n".join("- " + x for x in L) for i, (h, L) in enumerate(stages(lang, key, f), 1)) + "\n"


def block(lang, key, f):
    t = UI[lang]
    return (CSS + f'<details class="rkv" id="guide"><summary>{t["h"]}</summary>'
            + "".join(f'<details><summary><i>{i}</i>{escape(h)}</summary><ul>' + "".join(f"<li>{escape(x)}</li>" for x in L) + "</ul></details>"
                      for i, (h, L) in enumerate(stages(lang, key, f), 1))
            + f'<div class="rkc"><textarea readonly tabindex="-1" aria-hidden="true">{escape(text(lang, key, f))}</textarea>'
              f'<button type="button" data-rk="{t["copy"]}" data-ok="{t["ok"]}" data-bad="{t["bad"]}">{t["copy"]}</button></div></details>')


def hint(cfg, mod, k):
    """The text of an explanation: «key» or «group.key» of the module's texts."""
    import importlib
    m = importlib.import_module(mod)
    t = m.TEXT[m.lang(cfg)] if mod == "place_page" else (m.L if mod == "channels_web" else m.tx)(cfg)
    for z in k.split("."):
        t = t.get(z) or {}
    return str(t or "")


EMPTY = re.compile(r' ?<(div|p|span) class="(?:muted|pgm)"(?: style="[^"]*")?></\1>')          # a note whose text is empty leaves no gap


def bare(cfg, key, body):
    """The page without the explanations its guide has. {…} in a text is a term — any number fits."""
    for mod, k in HINTS.get(key, []):
        t = hint(cfg, mod, k)
        for x in dict.fromkeys((t, escape(t))) if t else ():
            body = re.sub(r'<(div|p) class="(?:muted|pgm)"[^>]*>' + re.sub(r"\\\{\w+\\\}", r"[^<]{1,90}", re.escape(x)) + r"</\1>", "", body)
    return EMPTY.sub("", body)


def put(cfg, u, path, query, body, csp=""):
    """A page of /m with the guide at its bottom. A page without a guide is returned as it came."""
    if path not in PATHS or body.count(END) != 1:
        return body
    import team_chat as TC
    f = facts(cfg, u)
    if f["lang"] not in T or TC.tx(cfg)["lock"] in body:       # the page only says «turn the sign-in protection on»
        return body
    f["car"] = is_car(cfg, path, query)
    key = key_of(path, body, f)
    if not key:
        return body
    m = re.search(r"script-src 'nonce-([\w\-]+)'", csp or "")
    if csp and not m:
        return body
    return bare(cfg, key, body).replace(END, block(f["lang"], key, f) + (f'<script nonce="{m.group(1)}">' if m else "<script>") + JS + "</script>" + END)


def desk(h, lang):
    """The dashboard page of the desk with its guide above the footer; the copy button works from /guide.js."""
    return h.replace("<footer>", block(lang, "desk", {}) + "<footer>", 1) if lang in T else h

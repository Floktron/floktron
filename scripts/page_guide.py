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
    ("Overview", ["«Needs you»: tasks that wait for your answer.", "«Messages»: news of the last 3 days, no answer needed.", "Tap a tile, its list opens."]),
    ("Decide a task", [
        "Swipe right: done. Left: not needed. The buttons do the same.",
        "A mistake: «Undo» at the bottom of the screen. Later: the tile «Closed recently».",
        "💤 puts it off: until tomorrow, for 3 days, for a week. How many times is limited.",
        "What was put off comes back by itself."]),
    ("Messages", ["Read it: swipe right or press «Remove».", "A receipt or a conversation opens with a button right in the message."]),
    ("Work time", [
        "«Start», «Pause» and «End» mark the shift.",
        "The place is taken as one point, only at «Start» and only if you allow it.",
        "No connection: the mark stays on the phone with its own time and goes by itself."], "time"),
    ("Settings", [
        "«Where tasks come»: Telegram, this page or mail.",
        "Icon on an iPhone: «Share», then «Add to Home Screen».",
        "Icon on Android: the ⋮ menu in Chrome, «Install app»."])]),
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
        "The two people of a private conversation set its term: 1, 7 or 30 days."]),
    ("For the manager", [
        "Private conversations of the team: you see that one goes on, never what is in it.",
        "A conversation can go to the archive and back. «Delete» erases it for good."], "boss")]),
"prefs": ("Notifications", [
    ("Turn on", [
        "Press «Turn on notifications on this device» and allow them.",
        "«Test» sends a trial notification.",
        "iPhone: open from the icon on the home screen.",
        "Android: install the app from Chrome and open it from the icon."]),
    ("Quiet", ["For an hour, until the end of the day or until you turn it off.", "«Quiet hours» repeat every day.", "🔴 «Urgent» always comes through."]),
    ("What to send", [
        "No tick: the conversation stays in the list but makes no sound.",
        "You choose whose messages in work conversations notify you.",
        "Private messages always notify only the two of you.",
        "A notification has no text of the message."]),
    ("Telegram", ["The bot sends one line: there is something new. No text and no names."])]),
"work": ("Work", [
    ("Who is at work", ["Who started, who is on a pause, who finished, and the hours of today.", "Hours are corrected in «Week», not here."]),
    ("Confirm place", ["The request goes to a person on shift. They decide whether to send one point.", "Outside the shift: only to a person who allowed it.", "There is no constant tracking."], "place")]),
"mine": ("My receipts", [
    ("Hand in", [
        "«New receipt»: the photo, the amount, what for, where it belongs, the date on the receipt.",
        "«Scan the receipt»: the frame finds the receipt and takes the picture. Until the receipt is sent, the picture stays on the phone.",
        "The date is today: one button. Otherwise choose another date."]),
    ("Receipt lost", ["Tick «Receipt lost» and attach the bank's confirmation.", "One payment as a PDF, not the whole statement."]),
    ("Which are taken", ["Receipts from {since} on, by the date on the receipt.", "Send an older one to the accountant by e-mail."], "since"),
    ("Personal", ["Personal purchases are not handed in here. Plain water for the work goes under «Materials»."], "nofood"),
    ("Mismatch", ["The system compares the photo with what you typed.", "The amount is above the total, but it is right: send it again as it is. It goes on with a mark.",
        "Any other mismatch: press «Explain». Without it the receipt does not move.",
        "A last day may be named in the notification. With no explanation by then the receipt counts as not accepted: it is not refunded and cannot be handed in again."], "explain"),
    ("Decision", [
        "A crew leader or the manager confirms the receipt. Nobody confirms their own.",
        "Answer a question in the receipt itself. With no answer it is not refunded.",
        "Declined: it may be handed in once more, until the end of the month of the refusal, with an explanation. After that the receipt is closed without a refund.",
        "The second refusal is final."]),
    ("Refund", ["The company transfers the money. The system makes no payments.", "Refunded in full: the receipt is closed.", "Refunded in part: press «Money arrived» or «Not arrived yet»."]),
    ("Archive", ["«Closed receipts» are shown for 60 days. The record itself is not deleted."])]),
"receipts": ("Receipts", [
    ("Tiles", [
        "«To confirm»: the receipts of your people that wait for a decision.",
        "«My receipts»: your own."]),
    ("For the accountant", ["To refund, not confirmed yet, closed. The accountant and the manager see it."], "acc"),
    ("Hand in", ["The photo, the amount, what for, where it belongs, the date on the receipt.", "Receipt lost: the bank's confirmation of one payment, as a PDF."]),
    ("Which are taken", ["Receipts from {since} on, by the date on the receipt.", "Send an older one to the accountant by e-mail."], "since"),
    ("Personal", ["Personal purchases are not handed in here. Plain water for the work goes under «Materials»."], "nofood"),
    ("Decision", [
        "The person's crew leader or the manager confirms the receipt.",
        "«Question» returns it to the person. With no answer the receipt is not refunded.",
        "«Decline» is with the manager, and with the accountant after an explanation. The person is notified.",
        "«Write» opens the private chat, «Back» returns to the receipt."]),
    ("Mismatch", ["The system compares the photo with what was typed.", "An amount above the total, sent again as it is, comes to you with a mark.",
        "Any other mismatch: the person explains. The accountant decides such a receipt; with none, the manager.",
        "A last day may be named in the notification. With no explanation by then the receipt counts as not accepted: it is not refunded and cannot be handed in again."], "explain"),
    ("Once more", ["A declined receipt may be handed in once more, until the end of the month of the refusal, with an explanation. After that it is closed without a refund.", "It is marked in red: «Handed in for the second time».", "The second refusal is final."]),
    ("Refund", ["The money goes through the bank. The system makes no payments.", "After the transfer press «Refunded».", "«Part of the amount»: give the amount and the reason."]),
    ("Keeping", ["Refunded and declined receipts are under «🗄».", "The system does not delete the records and the photos."])]),
"week": ("My week", [
    ("Marks", ["The hours come from the buttons «Start», «Pause» and «End».", "No end mark: the crew leader corrects the day.", "Lunch is taken off by the contract."]),
    ("Not confirmed", ["A shift goes on for {first} h without a mark: «Still at work?» is asked. After «Still working» it is asked again in {every} h, at night too it is one tap.", "Without an answer the shift goes on, but its hours are not counted until the end of work is given.", "The person, the crew leader or the manager gives the time of leaving.", "A week with such a shift is not approved and is not accepted by itself."], "confirm"),
    ("Marks on a day of leave", ["The start is on a day of leave or sick leave: the hours wait for the manager.", "«Work»: the hours are counted. «Not work»: they are not.", "On the first day of a sick leave the hours are counted as usual."], "away"),
    ("Explain a day", ["«Explain a day»: for example, the road between sites.", "The crew leader and the manager see it."]),
    ("Submit the week", ["Press «Submit the week» once, at the end of the week.", "The crew leader or the manager approves it.", "Returned: the reason is on the page, submit it again."]),
    ("Deadline", ["On Tuesday at 00:00 a week not approved is accepted by itself."], "auto"),
    ("After the approval", ["The week is closed, only the manager can change it.", "The accountant marks «Paid». The system does not count rates and pay."]),
    ("Keeping", ["The record is kept for pay, on the company's computer.", "Something is wrong: write to your crew leader in «Chat»."]),
    ("My year", ["Every week of the year stays there, you can come back to any."])]),
"leave": ("My leave", [
    ("Choose the days", ["14 days in a row: tap the first day, all the days are set at once.", "«Single days»: the first tap is the beginning, the second is the end. One day: tap it twice.", "Tap a picked day to take it off.", "The long part of the year stays whole. The single days run out before it."]),
    ("Send the request", ["For the next month ask by the {askby}th.", "The manager decides. Your crew leader sees the request at once.", "The answer comes as a message.", "A dot in the calendar: an important day at work. You may ask for it, the manager decides."]),
    ("The rest", ["You may take fewer days and go on working.", "The rest can be moved to the next year if the company agrees."]),
    ("You cannot come to work", ["«I am ill»: only today's date is sent. Nobody asks for a diagnosis.", "See a doctor: the doctor opens the sick leave.", "«Something urgent, personal»: choose the day, no reason is needed."])]),
"leave_team": ("Leave requests", [
    ("Decide", ["Tap a day that does not fit, the rest are approved.", "The 14 days in a row are approved or returned only as a whole.", "The person gets the answer at once."]),
    ("Matches", ["The page says who else is away on these days and who stands in.", "A match does not forbid: the decision is yours."]),
    ("Important days", ["A handover, concrete, a big delivery: such days get a dot in the calendar of the people.", "People do not see your text."])]),
"leave_who": ("Who is where", [
    ("The calendar", ["The number under a date: how many people are away.", "«?»: a request that has no answer yet.", "Tap a day to see the names."]),
    ("Who is seen", ["A crew leader sees only the people of their own crew.", "Sick leave is not named for a crew leader: the person is just «away»."]),
    ("Who stands in", ["Choose a person next to the request. The manager sees the choice.", "If that person is away on the same days, the page warns."]),
    ("Business trip", ["Choose the person and the dates.", "Days on a trip do not lessen the leave."], "boss")]),
"person": ("Card of a person", [
    ("What is here", ["Hours, receipts, leave and sick leave of one person for the month.", "«Missing» on top: what is not there yet for the documents.", "Tap a tile, its details open below."]),
    ("Leave and sick leave", ["Probation is ordinary work: hours and leave count from the first day.", "A sick leave not closed yet: leave the last day empty.", "Only the dates are written down, never a diagnosis or the number of the certificate.", "The rest of the leave moves to the next year only with the written consent of the person, for one year."]),
    ("Contact", ["«Write» opens a private conversation, «Call» dials the number."]),
    ("Documents", ["The file has hours, sick leave, leave and receipts, without phone, address, photo or messages.", "The program prepares the documents. The accountant checks and files them."])]),
"team_week": ("Team week", [
    ("Check", ["The tile with a person's name: hours, days and receipts. Tap it to open.", "The search finds a part of a name, in Latin and Cyrillic letters."]),
    ("Not confirmed", ["A shift goes on for {first} h without a mark: «Still at work?» is asked. After «Still working» it is asked again in {every} h, at night too it is one tap.", "Without an answer the shift goes on, but its hours are not counted until the end of work is given.", "The person, the crew leader or the manager gives the time of leaving.", "A week with such a shift is not approved and is not accepted by itself."], "confirm"),
    ("Marks on a day of leave", ["The start is on a day of leave or sick leave: the hours wait for the manager.", "«Work»: the hours are counted. «Not work»: they are not.", "On the first day of a sick leave the hours are counted as usual."], "away"),
    ("Correct", ["«Correct a day»: start, end and the reason. The person sees the reason.", "«Extra hours»: from 15 minutes to 8 hours, on a line of their own.", "The earlier mark is kept."]),
    ("Approve", ["«Approve» closes the week.", "«Return»: write what is wrong. The person submits the week again.", "Nobody approves their own hours. The manager's week is approved when submitted."]),
    ("Deadline", ["On Tuesday at 00:00 a week not approved is accepted by itself.", "A correction of a closed week goes as a line into the open week."], "auto"),
    ("Pay", ["The accountant or the manager marks «Paid».", "The system does not count rates and pay."])]),
"year": ("Year", [("What is here", ["Every week of the year: hours, what is approved, what is paid.", "Tap the line of a week, it opens."])]),
"sites": ("Sites", [
    ("List", ["Tap the name of a site or a vehicle: its page opens.", "You see only those you have access to."]),
    ("New site", ["The manager or a head of department adds a site.", "Its conversation and passport appear together with it.", "«Vehicle»: the plate or inventory number, make and model."], "lead"),
    ("Keeping", ["The conversation is kept through the building and the warranty, then {site} months after the final act.", "The passport is kept until the manager deletes it."]),
    ("The archive of sites", ["A site put away is at the bottom of the list. It can be brought back."], "boss")]),
"site": ("Site", [
    ("New entry", [
        "What was done, a tape-measure reference, a photo.",
        "Write a spot down before it is covered: pipes, cables, hatches.",
        "The phone's GPS is wrong by 3–10 m. The tape measure and a photo with a landmark are more exact.",
        "The crew leader confirms a worker's entry."]),
    ("Passport", ["An entry can be corrected, the earlier version is kept.", "«Print»: the passport as a PDF."]),
    ("Archive", ["By month and with a search.", "«To the passport» copies a message with its photo into the passport. There it stays after the conversation is deleted."]),
    ("The stage of the site", ["«Handed over»: the date of the act and the warranty by the contract.", "«Finally closed»: from the date of the act the conversation is kept {site} months."], "lead"),
    ("For the manager", ["«To the archive»: the site leaves the list, nothing is erased.", "«Delete for good»: only from the archive. The passport, the photos and the conversation are erased and cannot be brought back."], "boss")]),
"car": ("Vehicle", [
    ("The passport of the vehicle", ["Write down handover, return, service and damage, with photos.", "Give the mileage or engine hours and the fuel.", "Photograph the sides in the same order: then they can be compared."]),
    ("Before and after", ["Two entries with photos side by side.", "By default: the latest handover and the latest return.", "A person compares. The system does not look for damage."]),
    ("Document deadlines", ["The date is typed from the document.", "The manager is reminded 30 days before, 7 days before and when the date has passed."]),
    ("Written off", ["«Written off»: the conversation is kept {site} months more.", "The passport stays."], "lead")]),
"team": ("Team", [
    ("People and nodes", ["A node: a site, a crew or a department. Tap its name, its people open.", "«People»: everyone accepted. Tap the person's name, the card opens."]),
    ("Take a person on", ["«Add a member»: the form, the role, who they report to.", "Send the ready message to the person privately, not to a group.", "The invite to the bot works for 24 hours. Expired: «New invite».", "The person confirms the phone and the e-mail themselves."]),
    ("Node", ["«New node»: the kind, the name, the people, the lead.", "One person can be on several nodes.", "The conversation of a node appears in «Chat» by itself; a site also gets a passport."]),
    ("Hours by the contract", ["«Work time»: yes or no.", "Hours a day are needed for overtime, lunch is taken off by the contract."]),
    ("A new or lost phone", ["«New link»: the old one stops working at once."]),
    ("Take a person off", ["The page, «Chat» and the bot close at once.", "Private conversations and the card «About me» are erased and cannot be brought back.", "The name, hours, receipts and work messages stay."])]),
"nodes": ("My groups", [
    ("Group", ["«New node»: the kind, the name, the people, the lead.", "Only your own people, already accepted, can be added.", "The chat of the group appears by itself."]),
    ("Change", ["«Take off» removes a person from the group. They stay in the team.", "A closed group can be brought back at the bottom of the list."]),
    ("New person", ["The manager takes new people on."])]),
"partners": ("Partners", [
    ("Our profile", ["The ticks: what linked companies see.", "People, phones, receipts and hours never get here."]),
    ("Link companies", ["«Make a code» and give it to the partner. The code works once, for 24 hours.", "Put the partner's code into the field and press «Link».", "«Close access» works at once."]),
    ("Link for an investor", ["A page with the ticked fields, for 7 to 90 days.", "The link closes by itself."])]),
"books": ("Accounting", [
    ("Tiles", ["«Supplier invoices»: the company's open invoices.", "«Receipts to refund»: confirmed, waiting for the transfer.", "«Receipts not confirmed yet»: waiting for a lead.", "«Money not arrived»: the person has not received the transfer."]),
    ("Receipts of the month", ["Confirmed receipts by the day of the purchase, by kind.", "Declined and unconfirmed ones are not here."]),
    ("Access", ["Full access: the chief accountant and the manager.", "An assistant accountant sees the last 60 days, without the export."])]),
"export": ("Export", [
    ("Period", ["Last month, 6 months, a year, any month or your own dates.", "The language of the table is chosen on top."]),
    ("Format", ["«Excel»: a table of the period.", "«Month pack»: an archive for the accountant."]),
    ("After the export", ["Every export is written into the journal.", "The system files nothing with the tax office."])]),
"invoices": ("Supplier invoices", [
    ("List", ["Only the invoices the manager let through.", "A new supplier first waits for the manager.", "Tap the line of an invoice: the amount, the date due, the way of the document."]),
    ("Decide", ["The company's, personal or not accepted.", "The chief accountant or the manager decides. A decision can be undone.", "The system pays nothing."])]),
"journal": ("Journal of actions", [
    ("What is here", ["Who did what: receipts, weeks, decisions. Only the manager sees it."]),
    ("Find", ["Today, yesterday, 7 days, a month or your own period."]),
    ("Download", ["Excel or TXT for the chosen period. The file has every line."])]),
"me": ("About me", [
    ("Card", ["Fill in only what you want to show.", "The manager and those who can write to you privately see the card.", "Others see your hobbies only with the tick."]),
    ("Work name", ["Your colleagues see you so. A nickname is fine.", "Only the manager and the accountant see the name of the contract.", "The manager changes the role."]),
    ("Take my card", ["«FLOKTRON file» for another company or a business card for the phone.", "Contacts, the photo and hobbies go into the file by the ticks.", "Hours, pay, messages and the role never do."]),
    ("Fill in from a file", ["The fields fill in by themselves. Check them and press «Save»."])]),
"dbg": ("Debuggers", [
    ("What is here", ["Screenshots and notes about faults sent to the bot.", "Pictures are kept for 30 days."]),
    ("Sort out", ["«In work», «Fixed», «Rejected» or «Put off».", "«A task for the assistant» makes a file and a line for your assistant."])]),
"dept": ("Departments", [
    ("What is here", ["Photos, files and notes people sent to the bot.", "Files are kept for 30 days."]),
    ("Sort out", ["«Taken», «Rejected», «Later» or «In work».", "«Task» sends your words to the conversation of the group.", "«To a site» writes it into the passport of a site, with the photo."])]),
}

LV = {
"m": ("Šodien", [
    ("Pārskats", ["«Jāizlemj»: uzdevumi, kas gaida jūsu atbildi.", "«Ziņas»: 3 dienu jaunumi, atbilde nav vajadzīga.", "Pieskarieties flīzei, atvērsies tās saraksts."]),
    ("Izlemt uzdevumu", [
        "Velciet pa labi: izdarīts. Pa kreisi: nav vajadzīgs. Pogas dara to pašu.",
        "Kļūda: «Atcelt» ekrāna apakšā. Vēlāk: flīze «Nesen aizvērti».",
        "💤 atliek: uz rītdienu, uz 3 dienām, uz nedēļu. Atlikšanas reižu skaits ir ierobežots.",
        "Atliktais atgriežas pats."]),
    ("Ziņas", ["Izlasījāt: velciet pa labi vai nospiediet «Noņemt».", "Čeks vai saruna atveras ar pogu tieši no ziņas."]),
    ("Darba laiks", [
        "«Sāku», «Pauze» un «Beidzu» atzīmē maiņu.",
        "Vietu nosaka vienā punktā, tikai pie «Sāku» un ar jūsu atļauju.",
        "Nav savienojuma: atzīme ar savu laiku paliek tālrunī un aiziet pati."], "time"),
    ("Iestatījumi", [
        "«Kur sūtīt uzdevumus»: Telegram, šī lapa vai e-pasts.",
        "Ikona iPhone tālrunī: «Kopīgot», tad «Pievienot sākuma ekrānam».",
        "Ikona Android tālrunī: Chrome izvēlne ⋮, «Instalēt lietotni»."])]),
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
        "Personīgās sarunas termiņu maina tās dalībnieki: 1, 7 vai 30 dienas."]),
    ("Vadītājam", [
        "Komandas personīgās sarunas: redzams, ka saruna notiek. Saturs nav redzams.",
        "Sarunu var ielikt arhīvā un atgriezt. «Dzēst» to izdzēš pavisam."], "boss")]),
"prefs": ("Paziņojumi", [
    ("Ieslēgt", [
        "Nospiediet «Ieslēgt paziņojumus šajā ierīcē» un atļaujiet.",
        "«Pārbaudīt» atsūta izmēģinājuma paziņojumu.",
        "iPhone: atveriet no ikonas sākuma ekrānā.",
        "Android: instalējiet lietotni no Chrome un atveriet no ikonas."]),
    ("Klusums", ["Uz stundu, līdz dienas beigām vai kamēr neizslēgsiet.", "«Klusās stundas» atkārtojas katru dienu.", "🔴 «Steidzami» pienāk vienmēr."]),
    ("Ko sūtīt", [
        "Noņemts ķeksis: saruna paliek sarakstā, bet neskan.",
        "Var izvēlēties, par kura ziņām darba sarunās paziņot.",
        "Par personīgajām ziņām vienmēr uzzina tikai jūs divi.",
        "Paziņojumā nav ziņas teksta."]),
    ("Telegram", ["Bots atsūta vienu rindu: ir jaunumi. Bez teksta un vārdiem."])]),
"work": ("Darbs", [
    ("Kas ir darbā", ["Kas sāka, kas ir pauzē, kas beidza, un šodienas stundas.", "Stundas labo sadaļā «Nedēļa», nevis šeit."]),
    ("Apstiprināt vietu", ["Lūgums aiziet cilvēkam maiņā. Viņš pats izlemj, vai sūtīt vienu punktu.", "Ārpus maiņas: tikai tam, kas pats to atļāvis.", "Pastāvīgas izsekošanas nav."], "place")]),
"mine": ("Mani čeki", [
    ("Iesniegšana", [
        "«Jauns čeks»: foto, summa, kam, kur attiecināt, datums uz čeka.",
        "«Skenēt čeku»: rāmis pats atrod čeku un uzņem attēlu. Līdz čeka nosūtīšanai attēls paliek tālrunī.",
        "Datums ir šodienas: viena poga. Citādi izvēlieties citu datumu."]),
    ("Čeks pazaudēts", ["Atzīmējiet «Čeks pazaudēts» un pievienojiet bankas apstiprinājumu.", "Vajadzīgs viens maksājums PDF formātā, nevis viss izraksts."]),
    ("Kurus pieņem", ["Čekus no {since}, pēc datuma uz čeka.", "Vecāku čeku nosūtiet grāmatvedim pa e-pastu."], "since"),
    ("Personīgi", ["Personīgos pirkumus šeit neiesniedz. Parasts ūdens darbam ir sadaļā «Materiāli»."], "nofood"),
    ("Nesakritība", ["Sistēma salīdzina foto ar to, ko ierakstījāt.", "Summa ir lielāka par kopsummu, bet pareiza: iesniedziet vēlreiz tāpat. Čeks aizies ar atzīmi.",
        "Cita nesakritība: nospiediet «Paskaidrot». Bez paskaidrojuma čeks nevirzās.",
        "Paziņojumā var būt norādīta pēdējā diena. Ja līdz tai paskaidrojuma nav, čeks netiek pieņemts: naudu par to neatmaksā, un vēlreiz to iesniegt nevar."], "explain"),
    ("Lēmums", [
        "Čeku apstiprina brigadieris vai vadītājs. Savu čeku neviens neapstiprina.",
        "Uz jautājumu atbildiet pašā čekā. Bez atbildes naudu neatmaksā.",
        "Noraidīts: var iesniegt vēl vienu reizi, līdz atteikuma mēneša beigām, ar paskaidrojumu. Pēc tam čeks ir slēgts bez atmaksas.",
        "Otrais atteikums ir galīgs."]),
    ("Atmaksa", ["Naudu pārskaita uzņēmums. Sistēma maksājumus neveic.", "Atmaksāts pilnībā: čeks ir slēgts.", "Atmaksāta daļa: nospiediet «Nauda saņemta» vai «Vēl nav saņemta»."]),
    ("Arhīvs", ["«Slēgtie čeki» redzami 60 dienas. Pats ieraksts netiek dzēsts."])]),
"receipts": ("Čeki", [
    ("Flīzes", [
        "«Apstiprināt»: jūsu cilvēku čeki, kas gaida lēmumu.",
        "«Mani čeki»: jūsu pašu."]),
    ("Grāmatvedim", ["Atmaksai, vēl neapstiprinātie, slēgtie. To redz grāmatvedis un vadītājs."], "acc"),
    ("Iesniegšana", ["Foto, summa, kam, kur attiecināt, datums uz čeka.", "Čeks pazaudēts: bankas apstiprinājums par vienu maksājumu, PDF formātā."]),
    ("Kurus pieņem", ["Čekus no {since}, pēc datuma uz čeka.", "Vecāku čeku nosūtiet grāmatvedim pa e-pastu."], "since"),
    ("Personīgi", ["Personīgos pirkumus šeit neiesniedz. Parasts ūdens darbam ir sadaļā «Materiāli»."], "nofood"),
    ("Lēmums", [
        "Čeku apstiprina dalībnieka brigadieris vai vadītājs.",
        "«Jautājums» atgriež čeku dalībniekam. Bez atbildes naudu neatmaksā.",
        "«Noraidīt» var vadītājs, pēc paskaidrojuma arī grāmatvedis. Dalībnieks saņem paziņojumu.",
        "«Rakstīt» atver personīgo čatu, «Atpakaļ» atgriež pie čeka."]),
    ("Nesakritība", ["Sistēma salīdzina foto ar ierakstīto.", "Summa, kas lielāka par kopsummu un iesniegta vēlreiz tāpat, pie jums nonāk ar atzīmi.",
        "Cita nesakritība: dalībnieks paskaidro. Par šādu čeku lemj grāmatvedis, ja tāda nav, vadītājs.",
        "Paziņojumā var būt norādīta pēdējā diena. Ja līdz tai paskaidrojuma nav, čeks netiek pieņemts: naudu par to neatmaksā, un vēlreiz to iesniegt nevar."], "explain"),
    ("Vēl viena reize", ["Noraidītu čeku var iesniegt vēl vienu reizi, līdz atteikuma mēneša beigām, ar paskaidrojumu. Pēc tam čeks ir slēgts bez atmaksas.", "Tāds čeks ir atzīmēts sarkanā: «Iesniegts otro reizi».", "Otrais atteikums ir galīgs."]),
    ("Atmaksa", ["Naudu pārskaita caur banku. Sistēma maksājumus neveic.", "Pēc pārskaitījuma nospiediet «Atmaksāts».", "«Daļa summas»: norādiet summu un iemeslu."]),
    ("Glabāšana", ["Atmaksātie un noraidītie čeki ir zem «🗄».", "Ierakstus un foto sistēma nedzēš."])]),
"week": ("Mana nedēļa", [
    ("Atzīmes", ["Stundas nāk no pogām «Sāku», «Pauze» un «Beidzu».", "Nav beigu atzīmes: dienu izlabos brigadieris.", "Pusdienas atskaita pēc līguma."]),
    ("Nav apstiprināts", ["Maiņa ilgst {first} st. bez atzīmēm: parādās jautājums «Vai vēl esat darbā?». Pēc «Vēl strādāju» tas atkārtojas pēc {every} st. Nakts maiņu apstiprina tāpat, ar vienu pieskārienu.", "Bez atbildes maiņa turpinās, bet tās stundas neskaita, kamēr nav norādīts beigu laiks.", "Beigu laiku norāda pats cilvēks, brigadieris vai vadītājs.", "Nedēļu ar šādu maiņu neapstiprina, un pati tā netiek pieņemta."], "confirm"),
    ("Atzīme atvaļinājuma dienā", ["Maiņas sākums ir atvaļinājuma vai slimības dienā: stundas gaida vadītāju.", "«Darbs»: stundas skaita. «Nav darbs»: neskaita.", "Slimības lapas pirmajā dienā stundas skaita kā parasti."], "away"),
    ("Paskaidrot dienu", ["«Paskaidrot dienu»: piemēram, ceļš starp objektiem.", "Paskaidrojumu redz brigadieris un vadītājs."]),
    ("Iesniegt nedēļu", ["«Iesniegt nedēļu» spiež vienu reizi, nedēļas beigās.", "Nedēļu apstiprina brigadieris vai vadītājs.", "Atgriezta: iemesls ir lapā, iesniedziet vēlreiz."]),
    ("Termiņš", ["Otrdien plkst. 00:00 neapstiprināta nedēļa tiek pieņemta pati."], "auto"),
    ("Pēc apstiprināšanas", ["Nedēļa ir slēgta, mainīt to var tikai vadītājs.", "«Izmaksāts» atzīmē grāmatvedis. Likmes un algu sistēma neaprēķina."]),
    ("Glabāšana", ["Uzskaite ir vajadzīga samaksai un glabājas uzņēmuma datorā.", "Kaut kas nav pareizi: rakstiet brigadierim sadaļā «Čats»."]),
    ("Mans gads", ["Visas gada nedēļas paliek tur, pie jebkuras var atgriezties."])]),
"leave": ("Mans atvaļinājums", [
    ("Izvēlēties dienas", ["14 dienas pēc kārtas: nospiediet pirmo dienu, visas dienas atzīmējas uzreiz.", "«Atsevišķas dienas»: pirmais spiediens ir sākums, otrais beigas. Viena diena: nospiediet to divreiz.", "Nospiediet izvēlētu dienu, lai to noņemtu.", "Gada garā daļa paliek vesela. Atsevišķās dienas beidzas pirms tās."]),
    ("Nosūtīt pieteikumu", ["Nākamajam mēnesim piesakieties līdz {askby}. datumam.", "Lemj vadītājs. Brigadieris pieteikumu redz uzreiz.", "Atbilde atnāk ziņojumā.", "Punkts kalendārā: svarīga diena darbā. Lūgt to var, lemj vadītājs."]),
    ("Atlikums", ["Var ņemt mazāk dienu un turpināt strādāt.", "Pārējo var pārcelt uz nākamo gadu, ja uzņēmums piekrīt."]),
    ("Nevarat ierasties darbā", ["«Saslimu»: nosūta tikai šodienas datumu. Diagnozi neviens neprasa.", "Vērsieties pie ārsta: darbnespējas lapu atver ārsts.", "«Steidzama personīga lieta»: izvēlieties dienu, iemesls nav jāraksta."])]),
"leave_team": ("Atvaļinājumu pieteikumi", [
    ("Izlemt", ["Nospiediet dienu, kas neder. Pārējās tiek apstiprinātas.", "14 dienas pēc kārtas apstiprina vai atgriež tikai kopā.", "Cilvēks atbildi saņem uzreiz."]),
    ("Sakritības", ["Lapa parāda, kas vēl šajās dienās nebūs un kas aizvietos.", "Sakritība neaizliedz: lēmums ir jūsu."]),
    ("Svarīgas dienas", ["Objekta nodošana, betons, liela piegāde: šajās dienās dalībnieku kalendārā ir punkts.", "Jūsu tekstu dalībnieki neredz."])]),
"leave_who": ("Kas kur ir", [
    ("Kalendārs", ["Skaitlis zem datuma: cik cilvēku nav.", "«?»: pieteikums, uz kuru vēl nav atbildes.", "Nospiediet dienu, lai redzētu vārdus."]),
    ("Ko var redzēt", ["Brigadieris redz tikai savus cilvēkus.", "Slimību brigadierim nenosauc: cilvēka vienkārši nav."]),
    ("Kas aizvieto", ["Izvēlieties cilvēku pie pieteikuma. Izvēli redz vadītājs.", "Ja viņa šajās dienās nav, lapa brīdina."]),
    ("Komandējums", ["Izvēlieties cilvēku un datumus.", "Komandējuma dienas atvaļinājumu nesamazina."], "boss")]),
"person": ("Cilvēka kartīte", [
    ("Kas šeit ir", ["Viena cilvēka stundas, čeki, atvaļinājums un slimība mēnesī.", "Augšā redzams, kā dokumentiem vēl trūkst.", "Nospiediet flīzi, sīkāk atvērsies zemāk."]),
    ("Atvaļinājums un darbnespēja", ["Pārbaudes laiks ir parasts darbs: stundas un atvaļinājumu skaita no pirmās dienas.", "Darbnespēja vēl nav noslēgta: pēdējo dienu atstājiet tukšu.", "Ieraksta tikai datumus, bez diagnozes un lapas numura.", "Atlikumu pārceļ uz nākamo gadu tikai ar cilvēka rakstveida piekrišanu un uz vienu gadu."]),
    ("Sazināties", ["No kartītes var uzrakstīt privāti vai piezvanīt."]),
    ("Dokumenti", ["Failā ir stundas, slimība, atvaļinājums un čeki. Tālruņa, adreses, foto un sarakstes tajā nav.", "Programma dokumentus sagatavo. Pārbauda un iesniedz grāmatvedis."])]),
"team_week": ("Brigādes nedēļa", [
    ("Pārbaudīt", ["Flīze ar lietotāja vārdu: stundas, dienas un čeki. Pieskarieties tai, lai atvērtu.", "Meklēšana saprot vārda daļu, latīņu un kirilicas burtiem."]),
    ("Nav apstiprināts", ["Maiņa ilgst {first} st. bez atzīmēm: parādās jautājums «Vai vēl esat darbā?». Pēc «Vēl strādāju» tas atkārtojas pēc {every} st. Nakts maiņu apstiprina tāpat, ar vienu pieskārienu.", "Bez atbildes maiņa turpinās, bet tās stundas neskaita, kamēr nav norādīts beigu laiks.", "Beigu laiku norāda pats cilvēks, brigadieris vai vadītājs.", "Nedēļu ar šādu maiņu neapstiprina, un pati tā netiek pieņemta."], "confirm"),
    ("Atzīme atvaļinājuma dienā", ["Maiņas sākums ir atvaļinājuma vai slimības dienā: stundas gaida vadītāju.", "«Darbs»: stundas skaita. «Nav darbs»: neskaita.", "Slimības lapas pirmajā dienā stundas skaita kā parasti."], "away"),
    ("Labot", ["«Labot dienu»: sākums, beigas un iemesls. Iemeslu redz dalībnieks.", "«Papildu stundas»: no 15 minūtēm līdz 8 stundām, atsevišķā rindā.", "Iepriekšējā atzīme saglabājas."]),
    ("Apstiprināt", ["«Apstiprināt» slēdz nedēļu.", "«Atgriezt»: uzrakstiet, kas nav pareizi. Dalībnieks iesniegs nedēļu vēlreiz.", "Savas stundas neviens neapstiprina. Vadītāja nedēļa tiek apstiprināta iesniedzot."]),
    ("Termiņš", ["Otrdien plkst. 00:00 neapstiprināta nedēļa tiek pieņemta pati.", "Slēgtas nedēļas labojums ir rinda atvērtajā nedēļā."], "auto"),
    ("Samaksa", ["«Izmaksāts» atzīmē grāmatvedis vai vadītājs.", "Likmes un algu sistēma neaprēķina."])]),
"year": ("Gads", [("Kas šeit ir", ["Visas gada nedēļas: stundas, kas apstiprināts, kas izmaksāts.", "Pieskarieties nedēļas rindai, tā atvērsies."])]),
"sites": ("Objekti", [
    ("Saraksts", ["Pieskarieties objekta vai auto nosaukumam: atvērsies lapa.", "Redzami tikai tie, kuriem jums ir piekļuve."]),
    ("Jauns objekts", ["Objektu izveido vadītājs vai nodaļas vadītājs.", "Kopā ar objektu parādās saruna un pase.", "«Auto»: valsts vai inventāra numurs, marka un modelis."], "lead"),
    ("Glabāšana", ["Sarakste glabājas visu būvniecības un garantijas laiku, tad vēl {site} mēn. pēc galīgā akta.", "Pase glabājas, kamēr to neizdzēš vadītājs."]),
    ("Objektu arhīvs", ["Noņemtais objekts ir saraksta apakšā. To var atgriezt."], "boss")]),
"site": ("Objekts", [
    ("Jauns ieraksts", [
        "Kas izdarīts, piesaiste ar mērlenti, foto.",
        "Mezglu pieraksta, pirms to aizsedz: caurules, kabeļus, lūkas.",
        "Tālruņa GPS kļūdās par 3–10 m. Mērlente un foto ar orientieri ir precīzāki.",
        "Dalībnieka ierakstu apstiprina brigadieris."]),
    ("Pase", ["Ierakstu var labot, iepriekšējais variants saglabājas.", "«Drukāt»: pase PDF formātā."]),
    ("Arhīvs", ["Pa mēnešiem un ar meklēšanu.", "«Uz pasi» pārnes ziņu ar foto uz pasi. Tur tā paliek arī pēc sarakstes dzēšanas."]),
    ("Objekta posms", ["«Nodots»: akta datums un garantija pēc līguma.", "«Galīgi slēgts»: no akta datuma sarakste glabājas {site} mēn."], "lead"),
    ("Vadītājam", ["«Uz arhīvu»: objekts pazūd no saraksta, nekas netiek dzēsts.", "«Dzēst pavisam»: tikai no arhīva. Tiek dzēsta pase, foto un sarakste, atgriezt nevar."], "boss")]),
"car": ("Auto", [
    ("Transportlīdzekļa pase", ["Pierakstiet izsniegšanu, atgriešanu, apkopi un bojājumus, ar foto.", "Norādiet nobraukumu vai motorstundas un degvielu.", "Fotografējiet puses vienā secībā: tad tās var salīdzināt."]),
    ("Pirms un pēc", ["Divi ieraksti ar foto blakus.", "Pēc noklusējuma: pēdējā izsniegšana un pēdējā atgriešana.", "Salīdzina cilvēks. Sistēma bojājumus nemeklē."]),
    ("Dokumentu termiņi", ["Datumu ieraksta no dokumenta.", "Vadītājs saņem atgādinājumu 30 dienas iepriekš, 7 dienas iepriekš un kad termiņš pagājis."]),
    ("Norakstīšana", ["«Norakstīts»: sarakste glabājas vēl {site} mēn.", "Pase paliek."], "lead")]),
"team": ("Komanda", [
    ("Cilvēki un mezgli", ["Mezgls: objekts, brigāde vai nodaļa. Pieskarieties tā nosaukumam, atvērsies tā cilvēki.", "«Cilvēki»: visi pieņemtie. Pieskarieties lietotāja vārdam, atvērsies kartīte."]),
    ("Pieņemt cilvēku", ["«Pievienot dalībnieku»: anketa, loma, kam pakļauts.", "Gatavo ziņu nosūtiet cilvēkam personīgi, nevis grupā.", "Ielūgums botā darbojas 24 stundas. Beidzies: «Jauns ielūgums».", "Tālruni un e-pastu apstiprina pats cilvēks."]),
    ("Mezgls", ["«Jauns mezgls»: tips, nosaukums, cilvēki, vecākais.", "Viens cilvēks var būt vairākos mezglos.", "Mezgla saruna sadaļā «Čats» parādās pati, objektam arī pase."]),
    ("Stundas pēc līguma", ["«Darba laika uzskaite»: jā vai nē.", "Stundas dienā vajadzīgas virsstundām, pusdienas atskaita pēc līguma."]),
    ("Jauns vai pazaudēts tālrunis", ["«Jauna saite»: vecā uzreiz pārstāj darboties."]),
    ("Atslēgt cilvēku", ["Lapa, «Čats» un bots aizveras uzreiz.", "Personīgās sarunas un kartīte «Par mani» tiek dzēstas, atgriezt nevar.", "Vārds, stundas, čeki un darba sarakste paliek."])]),
"nodes": ("Manas grupas", [
    ("Grupa", ["«Jauns mezgls»: tips, nosaukums, cilvēki, vecākais.", "Pievienot var tikai savus, jau pieņemtus cilvēkus.", "Grupas čats parādās pats."]),
    ("Mainīt", ["«Atslēgt» noņem cilvēku no grupas. Komandā viņš paliek.", "Slēgtu grupu var atgriezt saraksta apakšā."]),
    ("Jauns cilvēks", ["Jaunus cilvēkus pieņem vadītājs."])]),
"partners": ("Partneri", [
    ("Mūsu profils", ["Ķekši: ko redz saistītie uzņēmumi.", "Cilvēki, tālruņi, čeki un stundas šeit nenonāk."]),
    ("Saistīt uzņēmumus", ["«Izveidot kodu» un nododiet to partnerim. Kods ir vienreizējs, darbojas 24 stundas.", "Partnera kodu ielīmējiet laukā un nospiediet «Saistīt».", "«Slēgt piekļuvi» darbojas uzreiz."]),
    ("Saite investoram", ["Lapa ar atzīmētajiem laukiem, no 7 līdz 90 dienām.", "Saite aizveras pati."])]),
"books": ("Grāmatvedība", [
    ("Flīzes", ["«Piegādātāju rēķini»: uzņēmuma atvērtie rēķini.", "«Čeki atmaksai»: apstiprināti, gaida pārskaitījumu.", "«Čeki vēl nav apstiprināti»: gaida vadītāju.", "«Nauda nav saņemta»: dalībnieks nav saņēmis pārskaitījumu."]),
    ("Mēneša čeki", ["Apstiprinātie čeki pēc pirkuma dienas, pa izdevumu veidiem.", "Noraidīto un neapstiprināto šeit nav."]),
    ("Piekļuve", ["Pilna piekļuve: galvenais grāmatvedis un vadītājs.", "Grāmatveža palīgs redz pēdējās 60 dienas, bez izguves."])]),
"export": ("Izguve", [
    ("Periods", ["Iepriekšējais mēnesis, 6 mēneši, gads, jebkurš mēnesis vai savi datumi.", "Tabulas valodu izvēlas augšā."]),
    ("Formāts", ["«Excel»: perioda tabula.", "«Mēneša pakete»: arhīvs grāmatvedim."]),
    ("Pēc izguves", ["Katra izguve tiek ierakstīta žurnālā.", "Sistēma nodokļu iestādei neko neiesniedz."])]),
"invoices": ("Piegādātāju rēķini", [
    ("Saraksts", ["Tikai rēķini, ko vadītājs ir izlaidis.", "Jauns piegādātājs vispirms gaida vadītāja lēmumu.", "Pieskarieties rēķina rindai: summa, termiņš, dokumenta ceļš."]),
    ("Izlemt", ["Uzņēmuma, personīgs vai nav pieņemts.", "Lemj galvenais grāmatvedis vai vadītājs. Lēmumu var atsaukt.", "Sistēma neko neapmaksā."])]),
"journal": ("Darbību žurnāls", [
    ("Kas šeit ir", ["Kas ko izdarīja: čeki, nedēļas, lēmumi. Redz tikai vadītājs."]),
    ("Atrast", ["Šodien, vakar, 7 dienas, mēnesis vai savs periods."]),
    ("Lejupielādēt", ["Excel vai TXT par izvēlēto periodu. Failā ir visas rindas."])]),
"me": ("Par mani", [
    ("Kartīte", ["Aizpildiet tikai to, ko vēlaties parādīt.", "Kartīti redz vadītājs un tie, kas var jums rakstīt personīgi.", "Hobijus citi redz tikai ar ķeksi."]),
    ("Darba vārds", ["Tā jūs redz kolēģi. Var būt segvārds.", "Vārdu no līguma redz tikai vadītājs un grāmatvedis.", "Lomu maina vadītājs."]),
    ("Paņemt kartīti", ["«FLOKTRON fails» citam uzņēmumam vai vizītkarte tālrunim.", "Kontakti, foto un hobiji nonāk failā pēc ķekšiem.", "Stundas, samaksa, sarakste un loma failā nenonāk."]),
    ("Ievadīt no faila", ["Lauki aizpildīsies paši. Pārbaudiet un nospiediet «Saglabāt»."])]),
"dbg": ("Atkļūdotāji", [
    ("Kas šeit ir", ["Ekrānuzņēmumi un piezīmes par kļūdām, kas atsūtītas botam.", "Attēlus glabā 30 dienas."]),
    ("Izskatīt", ["«Darbā», «Izlabots», «Noraidīts» vai «Atlikt».", "«Uzdevums asistentam» sagatavo failu un rindu jūsu asistentam."])]),
"dept": ("Nodaļas", [
    ("Kas šeit ir", ["Foto, faili un piezīmes, ko dalībnieki atsūtīja botam.", "Failus glabā 30 dienas."]),
    ("Izskatīt", ["«Pieņemts», «Noraidīts», «Vēlāk» vai «Darbā».", "«Uzdevums» nosūta jūsu vārdus grupas sarunā.", "«Uz objektu» ieraksta objekta pasē, ar foto."])]),
}

RU = {
"m": ("Сегодня", [
    ("Обзор", [
        "«Нужно решить»: дела, которые ждут вашего ответа.",
        "«Сообщения»: новости за 3 дня, отвечать на них не нужно.",
        "Нажмите на плитку, откроется её список."]),
    ("Решить дело", [
        "Смахните вправо: сделано. Влево: не нужно. Кнопки делают то же.",
        "Ошиблись: «Отменить» внизу экрана. Позже: плитка «Закрыто недавно».",
        "💤 откладывает: на завтра, на 3 дня, на неделю. Число откладываний ограничено.",
        "Отложенное возвращается само."]),
    ("Сообщения", ["Прочитали: смахните вправо или нажмите «Убрать».", "Чек или разговор открывается кнопкой прямо из сообщения."]),
    ("Рабочее время", [
        "«Начал», «Пауза» и «Закончил» отмечают смену.",
        "Место берётся одной точкой, только при «Начал» и с вашего разрешения.",
        "Нет связи: отметка сохраняется в телефоне со своим временем и уходит сама."], "time"),
    ("Настройки", [
        "«Куда присылать дела»: Telegram, эта страница или почта.",
        "Значок на iPhone: «Поделиться», затем «На экран Домой».",
        "Значок на Android: меню ⋮ в Chrome, «Установить приложение»."])]),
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
        "Срок личного разговора меняют его участники: 1, 7 или 30 дней."]),
    ("Для управляющего", [
        "Личные разговоры команды: видно, что разговор идёт. Содержание не видно.",
        "Разговор можно убрать в архив и вернуть. После удаления вернуть его нельзя."], "boss")]),
"prefs": ("Уведомления", [
    ("Включить", [
        "Нажмите «Включить уведомления на этом устройстве» и разрешите.",
        "«Проверить» присылает пробное уведомление.",
        "iPhone: откройте со значка на экране «Домой».",
        "Android: установите приложение из Chrome и откройте со значка."]),
    ("Тишина", ["На час, до конца дня или пока не выключите.", "«Тихие часы» повторяются каждый день.", "🔴 «Срочно» приходит всегда."]),
    ("Что присылать", ["Снятая галочка: разговор остаётся в списке, но не звонит.", "Можно выбрать, от кого уведомлять в рабочих разговорах.", "О личных сообщениях уведомления приходят всегда только вам двоим.", "В уведомлении нет текста сообщения."]),
    ("Telegram", ["Бот присылает одну строку: есть новое. Без текста и имён."])]),
"work": ("Работа", [
    ("Кто на работе", ["Кто начал, кто на паузе, кто закончил, и часы за сегодня.", "Часы исправляются в «Неделе», а не здесь."]),
    ("Подтвердить место", [
        "Просьба уходит человеку на смене. Он сам решает, отправить ли одну точку.",
        "Вне смены: только тому, кто сам это разрешил.",
        "Постоянного слежения нет."], "place")]),
"mine": ("Мои чеки", [
    ("Подача", [
        "«Новый чек»: фото, сумма, на что, куда отнести, число на чеке.",
        "«Сканировать чек»: рамка сама находит чек и делает снимок. До отправки чека снимок остаётся в телефоне.",
        "Число совпадает с сегодняшним: одна кнопка. Иначе выберите другое число."]),
    ("Чек потерян", ["Отметьте «Чек потерян» и приложите подтверждение банка.", "Нужен один платёж в PDF, не вся выписка."]),
    ("Какие принимаются", ["Чеки с {since}, по дате на чеке.", "Более старый отправьте бухгалтеру письмом."], "since"),
    ("Личное", ["Личные покупки сюда не подаются. Обычная вода для работы идёт в «Материалы»."], "nofood"),
    ("Расхождение", ["Система сверяет фото с тем, что вы указали.", "Сумма больше итога, но верная: подайте ещё раз так же. Чек уйдёт на проверку с пометкой.",
        "Другое расхождение: нажмите «Пояснить». Без пояснения чек не рассматривается.",
        "В уведомлении может быть назван последний день. Если до него нет пояснения, чек считается не принятым: деньги по нему не возмещаются, подать его снова нельзя."], "explain"),
    ("Решение", [
        "Чек подтверждает руководитель или управляющий. Свой чек никто не подтверждает.",
        "На вопрос ответьте в самом чеке. Без ответа чек не возмещается.",
        "Не принят: подать ещё раз можно один раз, до конца месяца отказа, с пояснением. Срок прошёл: чек закрыт без возмещения.",
        "Второй отказ окончательный."]),
    ("Возмещение", [
        "Деньги переводит фирма. Система платежей не делает.",
        "Возмещён полностью: чек закрыт.",
        "Возмещена часть: нажмите «Деньги пришли» или «Ещё не пришли»."]),
    ("Архив", ["«Закрытые чеки» видны 60 дней. Сама запись не удаляется."])]),
"receipts": ("Чеки", [
    ("Плитки", [
        "«Подтвердить»: чеки ваших людей, которые ждут решения.",
        "«Мои чеки»: ваши собственные."]),
    ("Для бухгалтера", ["К возмещению, ещё не подтверждённые, закрытые. Её видят бухгалтер и управляющий."], "acc"),
    ("Подача", [
        "Фото, сумма, на что, куда отнести, число на чеке.",
        "Чек потерян: подтверждение банка об одном платеже, в PDF."]),
    ("Какие принимаются", ["Чеки с {since}, по дате на чеке.", "Более старый отправьте бухгалтеру письмом."], "since"),
    ("Личное", ["Личные покупки сюда не подаются. Обычная вода для работы идёт в «Материалы»."], "nofood"),
    ("Решение", [
        "Чек подтверждает руководитель участника или управляющий.",
        "«Вопрос» возвращает чек участнику. Без ответа чек не возмещается.",
        "«Отклонить» может управляющий, после пояснения и бухгалтер. Участник получит уведомление.",
        "«Написать» открывает личный чат, «Назад» возвращает к чеку."]),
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
        "Нет отметки ухода: день исправит бригадир.",
        "Обед вычитается по договору."]),
    ("Не подтверждено", ["Смена идёт {first} ч без отметок: появляется вопрос «Вы ещё на работе?». После «Ещё работаю» он повторится через {every} ч. Ночная смена подтверждается так же, одним нажатием.", "Без ответа смена продолжается, но её часы не считаются, пока не указано время ухода.", "Время ухода указывает сам человек, бригадир или управляющий.", "Неделя с такой сменой не утверждается и сама не принимается."], "confirm"),
    ("Отметка в день отпуска", ["Начало смены приходится на отпуск или больничный: часы ждут управляющего.", "«Работа»: часы считаются. «Не работа»: не считаются.", "В первый день больничного часы считаются как обычно."], "away"),
    ("Пояснить день", ["«Пояснить день»: например, дорога между объектами.", "Пояснение видят бригадир и управляющий."]),
    ("Подать неделю", ["«Подать неделю» нажимают один раз, в конце недели.", "Неделю утверждает бригадир или управляющий.", "Вернули: причина написана на странице, подайте снова."]),
    ("Срок", ["Во вторник в 00:00 неутверждённая неделя принимается сама."], "auto"),
    ("После утверждения", ["Неделя закрыта, изменить её может только управляющий.", "«Выплачено» отмечает бухгалтер. Ставки и суммы система не считает."]),
    ("Хранение", ["Учёт ведётся для оплаты и хранится на компьютере фирмы.", "Что-то не так: напишите бригадиру в «Связи»."]),
    ("Мой год", ["Все недели года остаются там, к любой можно вернуться."])]),
"leave": ("Мой отпуск", [
    ("Выбрать дни", ["14 дней подряд: нажмите первый день, все дни встанут сразу.", "«Отдельные дни»: первое нажатие задаёт начало, второе конец. Один день: нажмите его два раза.", "Нажмите на выбранный день, чтобы убрать его.", "Длинная часть года остаётся целой. Отдельные дни заканчиваются раньше неё."]),
    ("Отправить заявку", ["На следующий месяц заявку подают до {askby}-го числа.", "Решает управляющий. Бригадир видит заявку сразу.", "Ответ придёт уведомлением.", "Точка в календаре: важный день на работе. Попросить его можно, решит управляющий."]),
    ("Остаток", ["Можно взять меньше дней и работать дальше.", "Остальное можно перенести на следующий год, если фирма согласна."]),
    ("Не можете выйти на работу", ["«Заболел»: отправляется только сегодняшняя дата. Диагноз никто не спрашивает.", "Обратитесь к врачу: больничный открывает врач.", "«Срочное личное»: выберите день, причину писать не нужно."])]),
"leave_team": ("Заявки на отпуск", [
    ("Решить", ["Нажмите день, который не подходит. Остальные одобряются.", "14 дней подряд одобряют или возвращают только целиком.", "Человек получает ответ сразу."]),
    ("Совпадения", ["Страница показывает, кого ещё нет в эти дни и кто заменит.", "Совпадение не запрещает: решение за вами."]),
    ("Важные дни", ["Сдача объекта, бетон, большая поставка: на этих днях в календаре участников стоит точка.", "Ваш текст участники не видят."])]),
"leave_who": ("Кто где", [
    ("Календарь", ["Число под датой: сколько людей нет.", "«?»: заявка, на которую ещё нет ответа.", "Нажмите на день, чтобы увидеть имена."]),
    ("Что видно", ["Бригадир видит только своих людей.", "Болезнь бригадиру не называется: человек просто отсутствует."]),
    ("Кто заменит", ["Выберите человека рядом с заявкой. Выбор видит управляющий.", "Если его самого нет в эти дни, страница предупредит."]),
    ("Командировка", ["Выберите человека и даты.", "Дни командировки отпуск не уменьшают."], "boss")]),
"person": ("Карточка человека", [
    ("Что здесь", ["Часы, чеки, отпуск и больничный одного человека за месяц.", "Наверху написано, чего ещё не хватает для документов.", "Нажмите плитку, подробности откроются ниже."]),
    ("Отпуск и больничный", ["Испытательный срок — обычная работа: часы и отпуск считаются с первого дня.", "Больничный ещё не закрыт: оставьте последний день пустым.", "Вносят только даты, без диагноза и номера листа.", "Остаток отпуска переносят на следующий год только с письменного согласия человека и на один год."]),
    ("Связаться", ["«Написать» открывает личный разговор, «Позвонить» набирает номер."]),
    ("Документы", ["В файле часы, больничный, отпуск и чеки. Телефона, адреса, фото и переписки в нём нет.", "Программа готовит документы. Проверяет и подаёт их бухгалтер."])]),
"team_week": ("Неделя бригады", [
    ("Проверить", ["Плитка с именем пользователя: часы, дни и чеки. Нажмите на неё, чтобы открыть.", "Поиск понимает часть имени, латиницей и кириллицей."]),
    ("Не подтверждено", ["Смена идёт {first} ч без отметок: появляется вопрос «Вы ещё на работе?». После «Ещё работаю» он повторится через {every} ч. Ночная смена подтверждается так же, одним нажатием.", "Без ответа смена продолжается, но её часы не считаются, пока не указано время ухода.", "Время ухода указывает сам человек, бригадир или управляющий.", "Неделя с такой сменой не утверждается и сама не принимается."], "confirm"),
    ("Отметка в день отпуска", ["Начало смены приходится на отпуск или больничный: часы ждут управляющего.", "«Работа»: часы считаются. «Не работа»: не считаются.", "В первый день больничного часы считаются как обычно."], "away"),
    ("Исправить", [
        "«Исправить день»: начало, конец и причина. Причину видит участник.",
        "«Доп. часы»: от 15 минут до 8 часов, отдельной строкой.",
        "Прежняя отметка сохраняется."]),
    ("Утвердить", [
        "«Утвердить неделю» закрывает её.",
        "«Вернуть»: напишите, что не так. Участник подаст неделю снова.",
        "Свои часы никто не утверждает. Неделя управляющего утверждается при подаче."]),
    ("Срок", ["Во вторник в 00:00 неутверждённая неделя принимается сама.", "Поправка закрытой недели идёт строкой в открытую неделю."], "auto"),
    ("Оплата", ["«Выплачено» отмечает бухгалтер или управляющий.", "Ставки и суммы система не считает."])]),
"year": ("Год", [("Что здесь", ["Все недели года: часы, что утверждено, что оплачено.", "Нажмите на строку недели, она откроется."])]),
"sites": ("Объекты", [
    ("Список", ["Нажмите на название объекта или машины: откроется страница.", "Видны только те, к которым у вас есть доступ."]),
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
        "Запись участника подтверждает бригадир."]),
    ("Паспорт", ["Запись можно исправить, прежний вариант сохраняется.", "«Печать»: паспорт в PDF."]),
    ("Архив переписки", ["По месяцам и с поиском.", "«В паспорт» переносит сообщение с фото в паспорт. Там оно остаётся и после удаления переписки."]),
    ("Этап объекта", [
        "«Сдан»: дата акта и гарантия по договору.",
        "«Окончательно закрыт»: с даты акта переписка хранится {site} мес."], "lead"),
    ("Для управляющего", [
        "«В архив»: объект уходит из списка, ничего не стирается.",
        "«Удалить навсегда»: только из архива. Паспорт, фото и переписка удаляются, вернуть их нельзя."], "boss")]),
"car": ("Машина", [
    ("Паспорт машины", ["Записывайте выдачу, возврат, обслуживание и повреждения, с фото.", "Укажите пробег или моточасы и топливо.", "Фотографируйте стороны машины в одном и том же порядке: тогда снимки можно сравнить."]),
    ("До и после", ["Две записи с фото стоят рядом.", "По умолчанию: последняя выдача и последний возврат.", "Сравнение выполняет человек. Система повреждения не определяет."]),
    ("Сроки документов", ["Укажите дату, которая стоит в документе.", "Напоминание приходит управляющему за 30 дней, за 7 дней и когда срок пройдёт."]),
    ("Списание", ["«Снята с учёта»: переписка хранится ещё {site} мес.", "Паспорт машины остаётся."], "lead")]),
"team": ("Команда", [
    ("Люди и узлы", ["Узел: объект, бригада или отдел. Нажмите на название узла, откроются его люди.", "«Люди»: все принятые. Нажмите на имя пользователя, откроется карточка."]),
    ("Принять человека", [
        "«Добавить участника»: анкета, роль, кому подчиняется.",
        "Готовое сообщение отправьте человеку лично, не в группу.",
        "Приглашение в бот действует 24 часа. Истекло: «Новое приглашение».",
        "Телефон и e-mail подтверждает сам человек."]),
    ("Узел", ["«Новый узел»: тип, название, люди, старший.", "Один человек может быть на нескольких узлах.", "Разговор узла появляется в «Связи» сам, у объекта ещё и паспорт."]),
    ("Часы по договору", ["«Учёт рабочего времени»: да или нет.", "Часы в день нужны для сверхурочных, обед вычитается по договору."]),
    ("Сменил или потерял телефон", ["«Новая ссылка»: старая сразу перестаёт работать."]),
    ("Отключить человека", [
        "Страница, «Связь» и бот закрываются сразу.",
        "Личные разговоры и карточка «О себе» удаляются, вернуть их нельзя.",
        "Имя, часы, чеки и рабочая переписка остаются."])]),
"nodes": ("Мои группы", [
    ("Группа", ["«Новый узел»: тип, название, люди, старший.", "Подключить можно только своих, уже принятых людей.", "Общий чат группы появляется сам."]),
    ("Изменить", ["«Отключить» убирает человека из группы. В команде он остаётся.", "Закрытую группу можно вернуть внизу списка."]),
    ("Новый человек", ["Принимает управляющий."])]),
"partners": ("Партнёры", [
    ("Наш профиль", ["Галочки: что видят связанные фирмы.", "Люди, телефоны, чеки и часы сюда не попадают."]),
    ("Связать фирмы", ["«Сделать код» и передайте его партнёру. Код одноразовый, действует 24 часа.", "Код партнёра вставьте в поле и нажмите «Связать».", "«Закрыть доступ» действует сразу."]),
    ("Ссылка для инвестора", ["Страница с отмеченными полями, от 7 до 90 дней.", "Ссылка закрывается сама."])]),
"books": ("Бухгалтерия", [
    ("Плитки", [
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
    ("Список", ["Только счета, которые управляющий пропустил.", "Новый поставщик сначала ждёт его решения.", "Нажмите на строку счёта: сумма, срок, путь документа."]),
    ("Решить", ["«Фирма», «Личное» или «Не принято».", "Решает главный бухгалтер или управляющий. Решение можно вернуть.", "Система ничего не оплачивает."])]),
"journal": ("Журнал действий", [
    ("Что здесь", ["Кто что сделал: чеки, недели, решения. Видит только управляющий."]),
    ("Найти", ["Сегодня, вчера, 7 дней, месяц или свой период."]),
    ("Скачать", ["Excel или TXT за выбранный период. В файле все строки."])]),
"me": ("О себе", [
    ("Карточка", ["Заполните только то, что хотите показать.", "Карточку видят управляющий и те, кто может писать вам лично.", "Хобби видны другим, только если стоит галочка."]),
    ("Рабочее имя", ["Так вас видят коллеги. Можно никнейм.", "Имя из договора видят только управляющий и бухгалтер.", "Роль меняет управляющий."]),
    ("Забрать карточку", ["«Файл FLOKTRON» для другой фирмы или визитка для телефона.", "Контакты, фото и хобби попадают в файл по галочкам.", "Часы, оплаты, переписка и роль в файл не попадают."]),
    ("Занести из файла", ["Поля заполнятся сами. Проверьте и нажмите «Сохранить»."])]),
"dbg": ("Отладчики", [
    ("Что здесь", ["Скриншоты и пометки об ошибках, которые прислали боту.", "Картинки хранятся 30 дней."]),
    ("Разобрать", ["«В работе», «Исправлено», «Отклонено» или «Отложить».", "«Задача для помощника» готовит файл и строку для вашего помощника."])]),
"dept": ("Отделы", [
    ("Что здесь", ["Фото, файлы и заметки, которые участники прислали боту.", "Файлы хранятся 30 дней."]),
    ("Разобрать", ["«Принято», «Отклонено», «Позже» или «В работе».", "«Задание» отправляет ваши слова в разговор группы.", "«В объект» записывает в паспорт объекта, с фото."])]),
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
         "/m/books/export": "export", "/m/invoices": "invoices", "/m/journal": "journal", "/m/me": "me", "/m/dbg": "dbg", "/m/dept": "dept",
         "/m/leave": "leave", "/m/leave/team": "leave_team", "/m/leave/who": "leave_who", "/m/books/person": "person"}
END = '<div id="msg"></div>'
# Explanations between the buttons that the guide now says: they leave the page only together with the guide that says them.
HINTS = {"m": [("channels_web", "i_hint")], "chat": [("team_chat", "foot")],
         "prefs": [("team_chat", k) for k in ("quiet_note", "convs_note", "from_note", "from_dm", "dev_note")],
         "week": [("week", "note")], "year": [("week", "yr_keep")], "books": [("books", "rule")], "invoices": [("invoices_page", "intro")],
         "sites": [("sites", k) for k in ("foot", "new_note")], "site": [("sites", k) for k in ("stage_note", "gps_note", "pin_note")],
         "car": [("sites", k) for k in ("v_stage_note", "cmp_note", "pin_note")], "partners": [("partners", k) for k in ("invite_sub", "inv_sub")],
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
    import leave as LV
    import receipts as RC
    import sites as ST
    import team_chat as TC
    import week as WK
    import worktime as WT
    import absences as AB
    cc = WT.confirm_cfg(WT.wcfg(cfg))
    rc, first = RC.scfg(cfg), RC.taken_from(cfg)
    w, chat, role = cfg.get("worktime") or {}, TC.scfg(cfg), TC.people(cfg).get(u["id"]) or {}
    return {"boss": bool(u.get("manager")), "lead": bool(u.get("manager")) or role.get("role") in ("boss", "head", "lead"),
            "guest": bool(TC.is_guest(role)), "acc": bool(role) and RC.sees_all(cfg, u["id"], TC.people(cfg)),
            "time": bool(u.get("time")) and bool(w.get("enabled")), "place": (w.get("place_check") or {}).get("enabled") is True,
            "explain": rc["explain"], "since": f"{first:%d.%m.%Y}" if first else "", "nofood": "food" not in rc["categories"], "auto": WK.auto(cfg), "confirm": bool(cc), "first": cc["first"] // 60 if cc else "", "every": cc["every"] // 60 if cc else "", "away": AB.enabled(cfg), "keep": chat["keep_days"], "dm": chat["dm_days"],
            "urgent": TC.ucfg(cfg)["per_day"], "wait": TC.qcfg(cfg)["wait"], "site": ST.scfg(cfg)["keep_months"], "lang": C.lang_of(cfg), "askby": LV._set(cfg, "ask_by", 20, 1, 28)}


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


def bare(cfg, key, body):
    """The page without the explanations its guide has. {…} in a text is a term — any number fits."""
    import importlib
    for mod, k in HINTS.get(key, []):
        m = importlib.import_module(mod)
        t = str((m.L if mod == "channels_web" else m.tx)(cfg).get(k) or "")
        for x in dict.fromkeys((t, escape(t))) if t else ():
            body = re.sub(r'<(div|p) class="muted"[^>]*>' + re.sub(r"\\\{\w+\\\}", r"[^<]{1,12}", re.escape(x)) + r"</\1>", "", body)
    return body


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

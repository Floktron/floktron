# -*- coding: utf-8 -*-
"""FLOKTRON · sites.py — sites: the archive of a site's conversation and the passport of the site (docs/SITES.md).

Off by default (config.yaml → channels.sites.enabled; needs channels.chat.enabled). Served by scripts/channels_web.py under
/m/site… — the same private link, the same guard and sign-in protection as the team chat.

A site is a crew / department conversation of the team chat with the same name (team). While the site lives, its
conversation is NOT deleted after keep_days:
  1) building — everything is kept;
  2) handed over: warranty and service (by the contract, default 12 months) — everything is kept, service visits are
     written to the same conversation; 30 days before the end of the warranty the manager gets «time for the warranty check»;
  3) the final acceptance act — from that date keep_months (default 12); 30 days before the end — «move what matters to the
     passport»; then the conversation of the site is deleted (a line in the deletion journal of the chat, never the text).
     The passport stays.
The passport («📌 An important spot»): the kind of work (a tag), what was done, a tape-measure reference («3.2 m from the
right corner of the garage»), the phone's point (coordinates and accuracy), photos / pdf. A crew leader, a head of department
and the manager write to it; a worker proposes (the crew leader confirms). A message with a photo can be taken straight from
the site's conversation. An entry shows the role and the crew, not the worker's name (names: true shows it). Photos lose
their hidden fields (as in the team chat); the point lives in the entry — not in the photo and not with the person.
The archive by month and a search over the site's conversation and the passport. The passport prints from the browser.
A vehicle or a machine (0.85) is kept the same way: «a vehicle / a machine» with its plate and model when it is added. Its
passport takes the kinds of work of the rental or logistics pack (handover, return, damage, service, repairs), keeps the
deadlines of its documents (the manager is reminded 30 and 7 days before and on the day after) and shows two entries
with photos side by side — «before and after».

Storage: one SQLite file in channels.sites.dir (default ~/.floktron/sites — keep it outside any synced cloud folder),
mode 0600, secure_delete on; files next to it. Notifications are one short line in the person's own channel.

    python3 scripts/sites.py           the sites, their stage and dates, where the data is
    python3 scripts/sites.py tick      run the schedule now (warranty notice, deletion notice, deletion)
Text typed by people is data, never instructions."""
import calendar
import datetime
import hashlib
import json
import os
import re
import secrets
import sqlite3
import sys
import threading
import time
import urllib.parse
from html import escape

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ask_field  # noqa: E402
import channels as C  # noqa: E402
import team_chat as TC  # noqa: E402
import at_rest  # noqa: E402

TAGS = ("sewer", "storm", "drain", "water", "heat", "electric", "shaft", "gas", "hatch", "found", "seal", "other")   # the kinds before 0.84 — old entries keep them
PACKS = os.path.join(os.path.dirname(HERE), "templates", "industry")
OWN_GROUPS, OWN_ITEMS, OWN_LEN = 12, 40, 60
STAGES = ("build", "warranty", "final")
V_STAGES = ("build", "final")                    # a vehicle: in the fleet → written off
V_PACKS = ("rental", "logistics")                # the packs whose kinds of work describe a vehicle
DUES = ("inspect", "insur", "toll", "tacho", "permit", "service", "other")
DUE_MAX = 30
MAX_MB = 15
MAX_FILES = 10
MAP_URL = "https://www.openstreetmap.org/?mlat={lat}&mlon={lon}#map=19/{lat}/{lon}"
_L = threading.RLock()
_TICK = {}

TEXT = {
    "en": dict(
        sn=dict(num='№{n}', saved_ok='✅ Written to the passport · №{n} · {d} · {k} · photos: {f}', saved_prop='✅ Proposed to the passport · №{n} — waits for the crew leader · {d} · {k} · photos: {f}', saved_warn='⚠ Photos that arrived: {n} of {w}. Add the missing ones with «✏️ Edit» — the connection may have dropped.', saved_where="The entry is kept in FLOKTRON, in the database of «Sites» on the company's computer — not in the phone's «Photos» and not in «Downloads». To find it: «🏗 Sites» → «{s}» → the passport or the search in the passport. The entry has its own link — {l}: there you can edit it and see what changed.", edit='✏️ Edit', offer='✏️ Propose a change', arch_btn='🗄 To the archive', arch_q='Move entry №{n} to the archive? It leaves the passport and the print; you can bring it back at any time.', unarch='↩ Back to the passport', del_forever='Delete for good', del_forever_q='Delete entry №{n} for good, with its photos and history? It cannot be brought back.', m_edited=' · edited {d}', m_offer=' · a change waits for the crew leader', m_arch=' · 🗄 in the archive since {d}', arch_h='🗄 The passport archive · {n}', arch_note='Test, wrong and outdated entries are moved here. They are not in the passport or the print; bring one back at any time. Only the manager deletes for good.', log_h='🧾 The site journal · {n}', log_note='Who and when: passport entries (added, edited, archived, brought back, deleted), stages, guests. It writes itself and cannot be edited.', log_empty='Empty so far.', e_h='📌 Passport entry №{n} · {s}', e_arch='🗄 In the archive since {d} · moved by {w}. Not in the passport or the print.', e_edit_h='✏️ Edit the entry', e_offer_h='✏️ Propose a change', e_rm="Photos in the entry — tick what to remove (it stays in «The entry's history»):", rm='remove', e_add='Add a photo or a pdf:', e_save='Save the change', e_offer_save='Propose the change', e_note="The previous version is not erased — it stays in «The entry's history»; the change is written to the site journal.", e_offer_note='The crew leader sees the change; the entry changes after they confirm it. Photos for the change — through the crew leader.', done_ok="✅ Edited. The previous version is kept below — «The entry's history».", done_pred='✅ The change is sent to the crew leader: the entry changes after they confirm it.', done_same='No changes.', done_files='✅ Photos added: {n}.', done_warn='⚠ New photos that arrived: {n} of {w} — try adding again.', offers_h='✏️ Changes waiting for confirmation', offer_from='A change from {w}', offer_ok='✅ Accept the change', offer_no='✕ Decline', offer_wait='waits for the crew leader', offer_rm='remove photos: ', hist_h="🕓 The entry's history", hist_note='How the entry looked before each change.', hist_was='before the change {d} · edited by {w}', elog_h="🧾 The entry's journal", f_kind='kind of work', f_text='what was done', f_ref='reference', f_date='date', e_archived='the entry is in the archive — first «↩ Back to the passport»', e_same='nothing changed', e_noedit='no right to change this entry', e_offer_who='a crew leader or above confirms a change', e_nooffer='no such change', e_arch_who='a crew leader or above moves an entry to the archive (the author — their own in the first 24 hours)', e_unarch_who='a crew leader or above brings it back', e_in_arch='the entry is in the archive already', e_not_arch='the entry is in the passport already', e_del_arch='first «🗄 To the archive»: deleting for good is possible only from the archive', ok_arch='Moved to the archive', ok_unarch='Back in the passport', ok_offer='The change is accepted', ok_offer_no='The change is declined', n_offer='🏗 «{n}»: a member proposed a change to entry №{e} of the passport — confirm it («🏗 Sites»).'),   # 0.99.14 — passport entries: saved, edit, history, archive, journal
        sa=dict(copy='⧉ Copy', copy_note='⧉ A copy of entry №{n}: change what is needed and save — it becomes a new entry. Photos are not copied.', del_q='Delete entry №{n} for good, with its photos and history? It cannot be brought back. If in doubt — «🗄 To the archive».', open='Open entry №{n}', log_more='show all · {n} more', s_arch_h='🗄 Move to the archive of sites', s_arch_note='Test, wrong or finished — it leaves the list for «The archive of sites». Nothing is erased: open it, edit it and bring it back at any time. Delete for good — from there.', s_arch_go='🗄 To the archive', s_arch_q='Move «{n}» to the archive of sites?', s_in_arch='🗄 In the archive since {d} · moved by {w}. Not in the list of sites; the passport, the journal and the conversation are kept, editing is possible.', s_back='↩ Back to the list of sites', s_del_h='Delete for good', s_del_note='Erases the passport, the photos, the history of the entries, the deadlines and the journal of the site — it cannot be brought back. The conversation of the site in the team chat is erased with it — the messages, the photos and the files.', s_del_note_keep='Erases the passport, the photos, the history of the entries, the deadlines and the journal of the site — it cannot be brought back. The conversation in the team chat stays and goes by the usual keeping time.', s_del_ph='type the name: {n}', s_del_q='Delete «{n}» for good? It cannot be brought back.', list_h='🗄 The archive of sites · {n}', list_row='in the archive since {d} · in the passport: {n}', list_note='Open, edit, bring back to the list or delete for good — on the page of the site.', e_who='only the manager moves a site to the archive', e_in='the site is in the archive already', e_out='the site is in the list already', e_del_who='only the manager deletes a site for good', e_del_arch='first «🗄 To the archive»: deleting for good is possible only from the archive', e_name='type the name of the site exactly — so that it is not deleted by mistake', ok_arch='Moved to the archive of sites', ok_back='Back in the list', ok_del='Deleted for good', l_arch='the site is moved to the archive', l_back='the site is back from the archive', why_del='site №{n} deleted for good', why_conv='the conversation of site №{n} — with the site'),   # 0.99.14 — a site as a whole: the archive of sites, delete for good; copy an entry
        t_new="🏗 New site", t_new_s="people, conversation and passport at once", t_veh="🚗 Vehicle", t_veh_s="or machine: handing out, service, deadlines", w_site="site", w_veh="vehicle", q_conv="💬 Conversation", q_conv_s="the messages of the site", q_new="📌 New entry", q_new_s="to the passport: what was done, photos", q_arch="🗂 Archive", q_arch_s="by month and search", q_print="🖨 Print", q_print_s="the passport as PDF", q_cmp_s="two entries with photos side by side", ctl_h="⚙️ Managing the site", ctl_hv="⚙️ Managing the vehicle",   # 0.99.90: tiles
        title="Sites", card="🏗 Sites", card_wait="waiting for confirmation: {n}", card_sub="· passport and archive", back="← Tasks", chat="💬 Team chat", sites="← Sites",
        tags={"sewer": "sewerage", "storm": "storm drain", "drain": "drainage", "water": "water", "heat": "underfloor heating / heating", "electric": "electrics / cables",
              "shaft": "shaft / riser", "gas": "gas", "hatch": "hatch / manhole", "found": "foundation", "seal": "waterproofing", "other": "other"},
        stages={"build": "building", "warranty": "handed over · warranty and service", "final": "finally closed"},
        s_build="Building: the whole conversation of the site is kept.", s_build_s="building",
        s_war="Handed over {d} · warranty and service until {g}: the whole conversation is kept, write service visits to the site's conversation.", s_war_s="warranty until {g}",
        s_gone="The conversation is deleted ({m} months after the final act). The passport stays.", s_gone_s="the conversation is deleted, the passport stays",
        s_fin="The final act {d} · the conversation is kept until {p}, then it is deleted. The passport stays.", s_fin_s="the conversation is kept until {p}",
        in_pass="in the passport: {n}", none="No sites yet.", new="＋ Add a site", name="the name of the site", team_same="crew / conversation — the same as the name", add="Add",
        new_note="The crew conversation with this name in the team chat becomes the conversation of the site: it is not deleted after the usual time while the site lives.",
        foot="The conversation of a site is kept during the whole building, the whole warranty and service time and {m} more months after the final acceptance act. The passport of the site — until the manager deletes it.",
        print="🖨 Passport for printing", passport="📘 The passport of the site", spot="📌 An important spot to the passport", propose=" (propose)",
        what="what was done: «storm drain Ø110, depth 0.8 m, slope to manhole K2»", ref="tape-measure reference: «3.2 m from the right corner of the garage along the gate axis»",
        gps="📍 Take the phone's point", gps_note="The phone's GPS is wrong by 3–10 m — a tape-measure reference and a photo with a landmark matter more.", save="Save to the passport",
        stage="The stage of the site", war_m="warranty, months (12)", stage_save="Save the stage",
        stage_note="«Handed over · warranty» — the date of the handover act and the warranty time by the contract. «Finally closed» — the date of the final acceptance act: the conversation is kept {m} months from it.",
        search_p="search in the passport", all="all", empty="The passport is empty. The crew leader marks important spots before they are covered: pipes, cables, hatches, underfloor heating.",
        arch="🗂 The archive of the conversation", search_a="search: hatch, pipe, storm drain…", open_conv="💬 Open the conversation of the site", arch_all="the whole conversation",
        arch_q="search «{q}»", search_c="search in the site's conversation", nothing="Nothing found.", voice="🎤 voice message", pin="📌 To the passport",
        pin_ask="Tape-measure reference (may be empty): «3.2 m from the corner of the house»", pin_note="«📌 To the passport» moves a message with its photo to the passport of the site — it is kept after the conversation is deleted.",
        photo="photo", proposed="· proposed, waits for the crew leader", ok_btn="✅ To the passport", no_btn="✕ Not needed", del_btn="Delete", del_q="Delete the entry from the passport?",
        crew=" · crew «{t}»", map="map", acc=" · ±{a} m", p_title="The passport of the site: {n}", p_print="🖨 Print → PDF", p_handed=" · handed over {d}", p_final=" · the final act {d}",
        p_n=" · entries: {n} · made {d}", p_none="No entries yet.", p_foot="Coordinates are the phone's point (the accuracy is shown); a tape-measure reference is from permanent landmarks.",
        ok="Done", fail="It did not work", offline="No connection — try again", saving="Saving…", saved="In the passport ✓", no_geo="The phone gives no location", taking="Taking the point…",
        got="The point is taken", geo_no="No location given — it works without a point, the tape-measure reference matters more", point="📍 {lat}, {lon} · accuracy ±{a} m",
        ok_new="The site is added", ok_stage="The stage is saved", ok_save="Saved", ok_del="Deleted",
        e_manage="the manager or a head of department does this", e_name="the name?", e_exists="there is such a site already", e_nosite="no such site", e_stage="the stage?", e_date="the date?",
        e_war="warranty: from 1 to 120 months", e_access="no access to the site",
        g_h="🔧 Guest (a workshop)", g_none="No guest yet.", g_add="Make a guest of this vehicle", g_off="Take off", g_sure="Take this guest off the vehicle? Its passport closes for them at once.",
        g_note="A guest signs in like everyone, with sign-in protection, and sees only the passport of this vehicle: no team conversations, no archive, no people, no tasks. What they did they propose as an entry — you confirm it. A guest is a new person added in «👥 Team» as a worker without a team.",
        g_nobody="Nobody to choose: first add the person in «👥 Team» on the desk — a worker, no team.", g_ok="The guest sees this vehicle now", g_ok_off="Taken off",
        g_err={"in_config": "this person is written in config.yaml — a guest is a person added in «👥 Team»", "no_person": "no such person", "not_free": "this person is already in a team of the company — a guest is a new person without a team", "has_reports": "people report to this person"}, e_text="write what was done (the pipe, the depth, where it goes)", e_kind="choose the kind of work (not in the list — «other» and write your own)",
        kind_pick="kind of work…", kind_other="other — I will write it myself", kind_own="the kind of work in your own words", e_noentry="no such entry",
        e_big="a file up to {n} MB", e_many="no more than {n} files in an entry", e_type="a photo (jpg, png) or a pdf", e_nomsg="no such message in the site's conversation",
        e_twice="this message is in the passport already", e_confirm="a crew leader or above confirms", e_del="only the manager deletes for good — move the entry to the archive",
        from_chat="a photo from the conversation",
        n_prop="🏗 «{n}»: a worker proposed an entry for the passport of the site — confirm it («🏗 Sites»).",
        n_war="🏗 «{n}»: the warranty ends on {d} — time for the warranty check. After the final act set the stage «Finally closed».",
        n_del="🏗 «{n}»: the conversation of the site will be deleted on {d} ({m} months after the final act). Move what matters to the passport of the site — it stays.",
        obj_site="a site (a building, a network)", obj_veh="a vehicle / a machine", plate="plate / inventory number", model="make and model",
        stages_v={'build': 'in the fleet', 'final': 'written off'}, v_build="In the fleet: the whole conversation of the vehicle is kept.", v_build_s="in the fleet",
        v_fin="Written off {d} · the conversation is kept until {p}, then it is deleted. The passport stays.",
        v_gone="The conversation is deleted ({m} months after the write-off). The passport stays.", v_stage="The state of the vehicle", v_stage_save="Save the state",
        v_stage_note="«Written off» — the date the vehicle left the fleet (sold, scrapped): the conversation is kept {m} months from it. The passport stays.",
        v_passport="📘 The passport of the vehicle", v_spot="📌 An entry to the passport",
        v_what="what happened: «handed over to the client, 84 210 km, fuel ¾, a scratch on the rear left door»", v_ref="mileage / engine hours, the invoice number (may be empty)",
        v_empty="The passport is empty. Write the handover and the return with photos from every side, services and repairs — who did it and by which invoice.",
        v_ptitle="The passport of the vehicle: {n}", v_pfinal=" · written off {d}",
        v_pfoot="Photos are kept without their hidden fields. The date of an entry is set by the person who wrote it.", due="📅 Document deadlines",
        dues={'inspect': 'roadworthiness test', 'insur': 'insurance', 'toll': 'road toll / vignette', 'tacho': 'tachograph calibration', 'permit': 'licence / permit', 'service': 'next service', 'other': 'other'},
        due_pick="document…", due_own="the name in your own words", due_until="valid until", due_note="a note: the policy number, where the paper is kept", due_add="Save the deadline",
        due_none="No deadlines yet. Enter the date a document ends — the manager is reminded 30 and 7 days before.", due_left="{n} days left", due_today="ends today",
        due_late="expired {n} days ago", due_n="deadlines: {n}", due_del_q="Remove the deadline?", e_due="choose the document", e_duemax="no more than {n} deadlines for a vehicle",
        e_nodue="no such deadline", e_lead="a crew leader or above does this", n_due="🚗 «{n}»: {w} is valid until {d} — {k} days left.", n_due_late="🚗 «{n}»: {w} expired on {d}.",
        n_vdel="🚗 «{n}»: the conversation of the vehicle will be deleted on {d} ({m} months after the write-off). Move what matters to the passport — it stays.", cmp="↔ Before and after",
        cmp_a="before", cmp_b="after", cmp_show="Show", cmp_none="Two entries with photos are needed to compare.",
        cmp_note="By default: the latest handover and the latest return; without them — the two latest entries with photos.",
        log_v={'new': 'vehicle added · conversation «{t}»', 'due': 'deadline: {w} until {d}', 'due_del': 'deadline removed: {w}'},
        push="🏗 FLOKTRON: new in «Sites»", why_del="site «{n}»: {m} months after the final act",
        log=dict(new="site added · crew «{t}»", stage="stage: {s} from {d}", war=", warranty {m} months", entry="passport №{e}: entry · {t}", prop="passport №{e}: proposal · {t}",
                 conf="passport №{e}: proposal confirmed", deleted="passport №{e}: deleted for good — {t}", declined="passport №{e}: the proposal is declined",
                 edited="passport №{e}: edited — {w}{by}", by=" (proposed by {w})", offered="passport №{e}: a change is proposed — {w}",
                 off_no="passport №{e}: the change is declined (proposed by {w})", archived="passport №{e}: moved to the archive", unarch="passport №{e}: brought back from the archive",
                 photo="passport №{e}: a photo added", rm_n="photos removed: {n}", rm_ask="remove photos: {n}", purged="conversation deleted: {n} messages (the passport stays)"),
        d=dict(title="Sites", n="sites", wait="waiting for confirmation", entries="entries", until="until", gone="conversation deleted", open="Open the sites", add="＋ Add a site or a vehicle")),
    "lv": dict(
        sn=dict(num='Nr.{n}', saved_ok='✅ Ierakstīts pasē · Nr.{n} · {d} · {k} · foto: {f}', saved_prop='✅ Ieteikts pasē · Nr.{n} — gaida brigadieri · {d} · {k} · foto: {f}', saved_warn='⚠ Pienākušas fotogrāfijas: {n} no {w}. Trūkstošās pievienojiet ar «✏️ Labot» — savienojums varēja pārtrūkt.', saved_where='Ieraksts glabājas FLOKTRON, «Objektu» datubāzē uzņēmuma datorā — nevis tālruņa «Fotoattēlos» un nevis «Lejupielādēs». Atrast: «🏗 Objekti» → «{s}» → pase vai meklēšana pasē. Ierakstam ir sava saite — {l}: tur to var labot un redzēt, kas mainīts.', edit='✏️ Labot', offer='✏️ Ieteikt labojumu', arch_btn='🗄 Uz arhīvu', arch_q='Pārvietot ierakstu Nr.{n} uz arhīvu? Tas pazudīs no pases un izdrukas; atgriezt var jebkurā brīdī.', unarch='↩ Atpakaļ pasē', del_forever='Dzēst pavisam', del_forever_q='Dzēst ierakstu Nr.{n} pavisam kopā ar fotogrāfijām un vēsturi? Atgriezt nebūs iespējams.', m_edited=' · labots {d}', m_offer=' · labojums gaida brigadieri', m_arch=' · 🗄 arhīvā kopš {d}', arch_h='🗄 Pases arhīvs · {n}', arch_note='Šeit pārvietoti testa, kļūdainie un novecojušie ieraksti. Pasē un izdrukā tie nenonāk; atgriezt var jebkurā brīdī. Dzēst pavisam — tikai vadītājs.', log_h='🧾 Objekta žurnāls · {n}', log_note='Kas un kad: pases ieraksti (pievienoja, laboja, uz arhīvu, atgrieza, dzēsa), posmi, viesi. Rakstās pats, labot nevar.', log_empty='Pagaidām tukšs.', e_h='📌 Pases ieraksts Nr.{n} · {s}', e_arch='🗄 Arhīvā kopš {d} · pārvietoja {w}. Pasē un izdrukā nenonāk.', e_edit_h='✏️ Labot ierakstu', e_offer_h='✏️ Ieteikt labojumu', e_rm='Fotogrāfijas ierakstā — atzīmējiet, ko noņemt («Ieraksta vēsturē» tā paliks):', rm='noņemt', e_add='Pievienot foto vai pdf:', e_save='Saglabāt labojumu', e_offer_save='Ieteikt labojumu', e_note='Iepriekšējā versija netiek dzēsta — tā paliek «Ieraksta vēsturē», labojums tiek ierakstīts objekta žurnālā.', e_offer_note='Labojumu redzēs brigadieris; ieraksts mainīsies pēc viņa apstiprinājuma. Fotogrāfijas labojumam — caur brigadieri.', done_ok='✅ Labots. Iepriekšējā versija saglabāta zemāk — «Ieraksta vēsture».', done_pred='✅ Labojums nosūtīts brigadierim: ieraksts mainīsies pēc apstiprinājuma.', done_same='Izmaiņu nav.', done_files='✅ Pievienotas fotogrāfijas: {n}.', done_warn='⚠ Pienākušas jaunas fotogrāfijas: {n} no {w} — mēģiniet pievienot vēlreiz.', offers_h='✏️ Labojumi apstiprināšanai', offer_from='Labojums no {w}', offer_ok='✅ Pieņemt labojumu', offer_no='✕ Noraidīt', offer_wait='gaida brigadieri', offer_rm='noņemt foto: ', hist_h='🕓 Ieraksta vēsture', hist_note='Kā ieraksts izskatījās pirms katra labojuma.', hist_was='pirms labojuma {d} · laboja {w}', elog_h='🧾 Ieraksta žurnāls', f_kind='darba veids', f_text='kas izdarīts', f_ref='piesaiste', f_date='datums', e_archived='ieraksts ir arhīvā — vispirms «↩ Atpakaļ pasē»', e_same='nekas nav mainīts', e_noedit='nav tiesību labot šo ierakstu', e_offer_who='labojumu apstiprina brigadieris vai augstāk', e_nooffer='tāda labojuma nav', e_arch_who='uz arhīvu pārvieto brigadieris vai augstāk (autors — savu ierakstu pirmajās 24 stundās)', e_unarch_who='atgriezt var brigadieris vai augstāk', e_in_arch='ieraksts jau ir arhīvā', e_not_arch='ieraksts jau ir pasē', e_del_arch='vispirms «🗄 Uz arhīvu»: dzēst pavisam var tikai no arhīva', ok_arch='Pārvietots uz arhīvu', ok_unarch='Atgriezts pasē', ok_offer='Labojums pieņemts', ok_offer_no='Labojums noraidīts', n_offer='🏗 «{n}»: dalībnieks ieteica labot pases ierakstu Nr.{e} — apstipriniet («🏗 Objekti»).'),   # 0.99.14 — passport entries: saved, edit, history, archive, journal
        sa=dict(copy='⧉ Kopēt', copy_note='⧉ Ieraksta Nr.{n} kopija: izlabojiet vajadzīgo un saglabājiet — būs jauns ieraksts. Fotogrāfijas netiek kopētas.', del_q='Dzēst ierakstu Nr.{n} pavisam kopā ar fotogrāfijām un vēsturi? Atgriezt nebūs iespējams. Ja šaubāties — «🗄 Uz arhīvu».', open='Atvērt ierakstu Nr.{n}', log_more='rādīt visu · vēl {n}', s_arch_h='🗄 Pārvietot uz objektu arhīvu', s_arch_note='Testa, kļūdains vai pabeigts — pazudīs no saraksta un būs «Objektu arhīvā». Nekas netiek dzēsts: atvērt, labot un atgriezt var jebkurā brīdī. Dzēst pavisam — no turienes.', s_arch_go='🗄 Uz arhīvu', s_arch_q='Pārvietot «{n}» uz objektu arhīvu?', s_in_arch='🗄 Arhīvā kopš {d} · pārvietoja {w}. Objektu sarakstā nav redzams; pase, žurnāls un sarakste saglabāti, labot var.', s_back='↩ Atpakaļ objektu sarakstā', s_del_h='Dzēst pavisam', s_del_note='Izdzēsīs pasi, fotogrāfijas, ierakstu vēsturi, termiņus un objekta žurnālu — atgriezt nebūs iespējams. Kopā ar to tiks izdzēsta arī objekta sarakste komandas čatā — ziņas, fotogrāfijas un faili.', s_del_note_keep='Izdzēsīs pasi, fotogrāfijas, ierakstu vēsturi, termiņus un objekta žurnālu — atgriezt nebūs iespējams. Sarakste komandas čatā paliek un tiks dzēsta pēc parastā glabāšanas termiņa.', s_del_ph='ierakstiet nosaukumu: {n}', s_del_q='Dzēst «{n}» pavisam? Atgriezt nebūs iespējams.', list_h='🗄 Objektu arhīvs · {n}', list_row='arhīvā kopš {d} · pasē: {n}', list_note='Atvērt, labot, atgriezt sarakstā vai dzēst pavisam — objekta lapā.', e_who='objektu uz arhīvu pārvieto tikai vadītājs', e_in='objekts jau ir arhīvā', e_out='objekts jau ir sarakstā', e_del_who='objektu pavisam dzēš tikai vadītājs', e_del_arch='vispirms «🗄 Uz arhīvu»: dzēst pavisam var tikai no arhīva', e_name='ierakstiet objekta nosaukumu precīzi — lai to neizdzēstu kļūdas pēc', ok_arch='Pārvietots uz objektu arhīvu', ok_back='Atgriezts sarakstā', ok_del='Dzēsts pavisam', l_arch='objekts pārvietots uz arhīvu', l_back='objekts atgriezts no arhīva', why_del='objekts Nr.{n} dzēsts pavisam', why_conv='objekta Nr.{n} sarakste — kopā ar objektu'),   # 0.99.14 — a site as a whole: the archive of sites, delete for good; copy an entry
        t_new="🏗 Jauns objekts", t_new_s="cilvēki, saruna un pase uzreiz", t_veh="🚗 Auto", t_veh_s="vai tehnika: izsniegšana, apkope, termiņi", w_site="objekts", w_veh="auto", q_conv="💬 Saruna", q_conv_s="objekta sarakste", q_new="📌 Jauns ieraksts", q_new_s="pasē: kas izdarīts, foto", q_arch="🗂 Arhīvs", q_arch_s="pa mēnešiem un meklēšana", q_print="🖨 Drukāt", q_print_s="pase PDF formātā", q_cmp_s="divi ieraksti ar foto blakus", ctl_h="⚙️ Objekta pārvaldība", ctl_hv="⚙️ Transportlīdzekļa pārvaldība",   # 0.99.90: tiles
        title="Objekti", card="🏗 Objekti", card_wait="gaida apstiprinājumu: {n}", card_sub="· pase un arhīvs", back="← Darbi", chat="💬 Komandas čats", sites="← Objekti",
        tags={"sewer": "kanalizācija", "storm": "lietus kanalizācija", "drain": "drenāža", "water": "ūdens", "heat": "siltā grīda / apkure", "electric": "elektrība / kabeļi",
              "shaft": "šahta / stāvvads", "gas": "gāze", "hatch": "lūka / aka", "found": "pamati", "seal": "hidroizolācija", "other": "cits"},
        stages={"build": "būvniecība", "warranty": "nodots · garantija un serviss", "final": "galīgi slēgts"},
        s_build="Būvniecība: objekta sarakste tiek glabāta visa.", s_build_s="būvniecība",
        s_war="Nodots {d} · garantija un serviss līdz {g}: sarakste tiek glabāta visa, servisa izbraukumus rakstiet objekta sarunā.", s_war_s="garantija līdz {g}",
        s_gone="Sarakste izdzēsta ({m} mēneši pēc galīgā akta). Pase paliek.", s_gone_s="sarakste izdzēsta, pase paliek",
        s_fin="Galīgais akts {d} · sarakste tiek glabāta līdz {p}, pēc tam tiek dzēsta. Pase paliek.", s_fin_s="sarakste tiek glabāta līdz {p}",
        in_pass="pasē: {n}", none="Objektu vēl nav.", new="＋ Pievienot objektu", name="objekta nosaukums", team_same="brigāde / saruna — tāda pati kā nosaukums", add="Pievienot",
        new_note="Brigādes saruna ar šo nosaukumu komandas čatā kļūst par objekta sarunu: kamēr objekts dzīvo, tā netiek dzēsta pēc parastā termiņa.",
        foot="Objekta sarakste tiek glabāta visu būvniecības laiku, visu garantijas un servisa laiku un vēl {m} mēnešus pēc galīgā pieņemšanas–nodošanas akta. Objekta pase — līdz to izdzēš vadītājs.",
        print="🖨 Pase drukāšanai", passport="📘 Objekta pase", spot="📌 Svarīgs mezgls pasē", propose=" (ieteikt)",
        what="kas izdarīts: «lietus kanalizācija Ø110, dziļums 0,8 m, slīpums uz aku K2»", ref="piesaiste ar mērlenti: «3,2 m no garāžas labā stūra pa vārtu asi»",
        gps="📍 Paņemt telefona punktu", gps_note="Telefona GPS kļūdās par 3–10 m — piesaiste ar mērlenti un foto ar orientieri ir svarīgāki.", save="Saglabāt pasē",
        stage="Objekta posms", war_m="garantija, mēn. (12)", stage_save="Saglabāt posmu",
        stage_note="«Nodots · garantija» — nodošanas akta datums un garantijas termiņš pēc līguma. «Galīgi slēgts» — galīgā pieņemšanas–nodošanas akta datums: no tā sarakste tiek glabāta {m} mēnešus.",
        search_p="meklēt pasē", all="visi", empty="Pase vēl ir tukša. Brigadieris atzīmē svarīgos mezglus, pirms tos aizsedz: caurules, kabeļus, lūkas, silto grīdu.",
        arch="🗂 Sarakstes arhīvs", search_a="meklēt: lūka, caurule, lietus kanalizācija…", open_conv="💬 Atvērt objekta sarunu", arch_all="visa sarakste",
        arch_q="meklēšana «{q}»", search_c="meklēt objekta sarakstē", nothing="Nekas nav atrasts.", voice="🎤 balss ziņa", pin="📌 Uz pasi",
        pin_ask="Piesaiste ar mērlenti (var tukšu): «3,2 m no mājas stūra»", pin_note="«📌 Uz pasi» pārnes ziņu ar foto uz objekta pasi — tā tiek glabāta arī pēc sarakstes dzēšanas.",
        photo="foto", proposed="· ieteikts, gaida brigadieri", ok_btn="✅ Uz pasi", no_btn="✕ Nevajag", del_btn="Dzēst", del_q="Dzēst ierakstu no pases?",
        crew=" · brigāde «{t}»", map="karte", acc=" · ±{a} m", p_title="Objekta pase: {n}", p_print="🖨 Drukāt → PDF", p_handed=" · nodots {d}", p_final=" · galīgais akts {d}",
        p_n=" · ieraksti: {n} · sastādīta {d}", p_none="Ierakstu vēl nav.", p_foot="Koordinātas ir telefona punkts (precizitāte norādīta); piesaiste ar mērlenti — no pastāvīgiem orientieriem.",
        ok="Gatavs", fail="Neizdevās", offline="Nav savienojuma — mēģini vēlreiz", saving="Saglabāju…", saved="Pasē ✓", no_geo="Telefons nedod atrašanās vietu", taking="Ņemu punktu…",
        got="Punkts ir", geo_no="Vieta nav dota — var arī bez punkta, piesaiste ar mērlenti ir svarīgāka", point="📍 {lat}, {lon} · precizitāte ±{a} m",
        ok_new="Objekts pievienots", ok_stage="Posms saglabāts", ok_save="Saglabāts", ok_del="Izdzēsts",
        e_manage="to dara vadītājs vai nodaļas vadītājs", e_name="nosaukums?", e_exists="šāds objekts jau ir", e_nosite="nav šāda objekta", e_stage="posms?", e_date="datums?",
        e_war="garantija: no 1 līdz 120 mēnešiem", e_access="nav piekļuves objektam",
        g_h="🔧 Viesis (autoserviss)", g_none="Viesa vēl nav.", g_add="Padarīt par šīs mašīnas viesi", g_off="Noņemt", g_sure="Noņemt šo viesi no mašīnas? Tās pase viņam aizvērsies uzreiz.",
        g_note="Viesis ienāk kā visi, ar pieteikšanās aizsardzību, un redz tikai šīs mašīnas pasi: bez komandas sarakstes, arhīva, cilvēkiem un uzdevumiem. Izdarīto viņš piedāvā kā ierakstu — apstiprināt jūs. Viesis ir jauns cilvēks, pievienots «👥 Komanda» kā darbinieks bez brigādes.",
        g_nobody="Nav, ko izvēlēties: vispirms pievienojiet cilvēku «👥 Komanda» uz pults — darbinieks, bez brigādes.", g_ok="Viesis tagad redz šo mašīnu", g_ok_off="Noņemts",
        g_err={"in_config": "šis cilvēks ir config.yaml — viesis ir cilvēks, pievienots «👥 Komanda»", "no_person": "nav tāda cilvēka", "not_free": "šis cilvēks jau ir uzņēmuma brigādē — viesis ir jauns cilvēks bez brigādes", "has_reports": "viņam ir pakļauti cilvēki"}, e_text="uzraksti, kas izdarīts (caurule, dziļums, kurp iet)", e_kind="izvēlies darbu veidu (nav sarakstā — «cits» un ieraksti pats)",
        kind_pick="darbu veids…", kind_other="cits — ierakstīšu pats", kind_own="darbu veids saviem vārdiem", e_noentry="nav šāda ieraksta",
        e_big="fails līdz {n} MB", e_many="ne vairāk kā {n} faili ierakstā", e_type="foto (jpg, png) vai pdf", e_nomsg="objekta sarunā nav šādas ziņas",
        e_twice="šī ziņa jau ir pasē", e_confirm="apstiprina brigadieris vai augstāk", e_del="dzēst pavisam var tikai vadītājs — pārvietojiet ierakstu uz arhīvu",
        from_chat="foto no sarunas",
        n_prop="🏗 «{n}»: darbinieks ieteica ierakstu objekta pasē — apstiprini («🏗 Objekti»).",
        n_war="🏗 «{n}»: garantija beidzas {d} — laiks garantijas apskatei. Pēc galīgā akta iestati posmu «Galīgi slēgts».",
        n_del="🏗 «{n}»: objekta sarakste tiks dzēsta {d} ({m} mēneši pēc galīgā akta). Svarīgo pārnes uz objekta pasi — tā paliek.",
        obj_site="objekts (ēka, tīkli)", obj_veh="auto / tehnika", plate="numurs / inventāra numurs", model="marka un modelis", stages_v={'build': 'autoparkā', 'final': 'norakstīts'},
        v_build="Autoparkā: transportlīdzekļa sarakste tiek glabāta visa.", v_build_s="autoparkā",
        v_fin="Norakstīts {d} · sarakste tiek glabāta līdz {p}, pēc tam tiek dzēsta. Pase paliek.", v_gone="Sarakste izdzēsta ({m} mēneši pēc norakstīšanas). Pase paliek.",
        v_stage="Transportlīdzekļa stāvoklis", v_stage_save="Saglabāt stāvokli",
        v_stage_note="«Norakstīts» — datums, kad transportlīdzeklis atstāja autoparku (pārdots, utilizēts): no tā sarakste tiek glabāta {m} mēnešus. Pase paliek.",
        v_passport="📘 Transportlīdzekļa pase", v_spot="📌 Ieraksts pasē", v_what="kas notika: «izsniegts klientam, 84 210 km, degviela ¾, skrāpējums uz kreisajām aizmugures durvīm»",
        v_ref="nobraukums / motorstundas, rēķina numurs (var tukšu)",
        v_empty="Pase vēl ir tukša. Pieraksti izsniegšanu un atgriešanu ar foto no visām pusēm, apkopes un remontus — kas darīja un pēc kura rēķina.",
        v_ptitle="Transportlīdzekļa pase: {n}", v_pfinal=" · norakstīts {d}", v_pfoot="Foto tiek glabāti bez slēptajiem laukiem. Ieraksta datumu norāda tas, kurš to rakstīja.",
        due="📅 Dokumentu termiņi",
        dues={'inspect': 'tehniskā apskate', 'insur': 'apdrošināšana', 'toll': 'autoceļu lietošanas nodeva / vinjete', 'tacho': 'tahogrāfa kalibrēšana', 'permit': 'licence / atļauja', 'service': 'nākamā apkope', 'other': 'cits'},
        due_pick="dokuments…", due_own="nosaukums saviem vārdiem", due_until="derīgs līdz", due_note="piezīme: polises numurs, kur glabājas dokuments", due_add="Saglabāt termiņu",
        due_none="Termiņu vēl nav. Ieraksti datumu, kad dokuments beidzas — vadītājs saņem atgādinājumu 30 un 7 dienas iepriekš.", due_left="atlikušas {n} dienas",
        due_today="beidzas šodien", due_late="beidzies pirms {n} dienām", due_n="termiņi: {n}", due_del_q="Noņemt termiņu?", e_due="izvēlies dokumentu",
        e_duemax="ne vairāk kā {n} termiņi vienam transportlīdzeklim", e_nodue="nav šāda termiņa", e_lead="to dara brigadieris vai augstāk",
        n_due="🚗 «{n}»: {w} ir derīgs līdz {d} — atlikušas {k} dienas.", n_due_late="🚗 «{n}»: {w} beidzās {d}.",
        n_vdel="🚗 «{n}»: transportlīdzekļa sarakste tiks dzēsta {d} ({m} mēneši pēc norakstīšanas). Svarīgo pārnes uz pasi — tā paliek.", cmp="↔ Pirms un pēc", cmp_a="pirms", cmp_b="pēc",
        cmp_show="Rādīt", cmp_none="Salīdzināšanai vajag divus ierakstus ar foto.",
        cmp_note="Pēc noklusējuma: pēdējā izsniegšana un pēdējā atgriešana; ja to nav — divi pēdējie ieraksti ar foto.",
        log_v={'new': 'transportlīdzeklis pievienots · saruna «{t}»', 'due': 'termiņš: {w} līdz {d}', 'due_del': 'termiņš noņemts: {w}'},
        push="🏗 FLOKTRON: jaunums sadaļā «Objekti»", why_del="objekts «{n}»: {m} mēneši pēc galīgā akta",
        log=dict(new="objekts pievienots · brigāde «{t}»", stage="posms: {s} no {d}", war=", garantija {m} mēn.", entry="pase Nr.{e}: ieraksts · {t}", prop="pase Nr.{e}: ieteikums · {t}",
                 conf="pase Nr.{e}: ieteikums apstiprināts", deleted="pase Nr.{e}: dzēsts pavisam — {t}", declined="pase Nr.{e}: ieteikums noraidīts",
                 edited="pase Nr.{e}: labots — {w}{by}", by=" (ieteica {w})", offered="pase Nr.{e}: ieteikts labojums — {w}",
                 off_no="pase Nr.{e}: labojums noraidīts (ieteica {w})", archived="pase Nr.{e}: pārvietots uz arhīvu", unarch="pase Nr.{e}: atgriezts no arhīva",
                 photo="pase Nr.{e}: pievienota fotogrāfija", rm_n="noņemtas fotogrāfijas: {n}", rm_ask="noņemt fotogrāfijas: {n}", purged="sarakste izdzēsta: {n} ziņas (pase paliek)"),
        d=dict(title="Objekti", n="objekti", wait="gaida apstiprinājumu", entries="ieraksti", until="līdz", gone="sarakste izdzēsta", open="Atvērt objektus", add="＋ Pievienot objektu vai transportlīdzekli")),
    "ru": dict(
        sn=dict(num='№{n}', saved_ok='✅ Записано в паспорт · №{n} · {d} · {k} · фото: {f}', saved_prop='✅ Предложено в паспорт · №{n} — ждёт бригадира · {d} · {k} · фото: {f}', saved_warn='⚠ Дошло фото: {n} из {w}. Недостающие добавьте через «✏️ Исправить» — связь могла прерваться.', saved_where='Запись хранится в FLOKTRON, в базе «Объектов» на компьютере фирмы — не в «Фото» телефона и не в «Загрузках». Найти: «🏗 Объекты» → «{s}» → паспорт или поиск в паспорте. У записи своя ссылка — {l}: там её можно исправить и посмотреть, что менялось.', edit='✏️ Исправить', offer='✏️ Предложить правку', arch_btn='🗄 В архив', arch_q='Убрать запись №{n} в архив? Из паспорта и печати она уйдёт, вернуть можно в любой момент.', unarch='↩ Вернуть в паспорт', del_forever='Удалить насовсем', del_forever_q='Удалить запись №{n} насовсем вместе с фото и историей? Вернуть будет нельзя.', m_edited=' · исправлено {d}', m_offer=' · правка ждёт бригадира', m_arch=' · 🗄 в архиве с {d}', arch_h='🗄 Архив паспорта · {n}', arch_note='Сюда убраны тестовые, ошибочные и устаревшие записи. В паспорт и в печать они не попадают; вернуть можно в любой момент. Удалить насовсем — только управляющий.', log_h='🧾 Журнал объекта · {n}', log_note='Кто и когда: записи паспорта (добавил, исправил, в архив, вернул, удалил), этапы, гости. Пишется сам, править нельзя.', log_empty='Пока пусто.', e_h='📌 Запись паспорта №{n} · {s}', e_arch='🗄 В архиве с {d} · убрал {w}. В паспорт и в печать не попадает.', e_edit_h='✏️ Исправить запись', e_offer_h='✏️ Предложить правку', e_rm='Фото в записи — отметьте, что убрать (в «Истории записи» оно останется):', rm='убрать', e_add='Добавить фото или pdf:', e_save='Сохранить правку', e_offer_save='Предложить правку', e_note='Прежний вариант не стирается — он остаётся в «Истории записи», правка пишется в журнал объекта.', e_offer_note='Правку увидит бригадир; запись изменится после его подтверждения. Фото к правке — через бригадира.', done_ok='✅ Исправлено. Прежний вариант сохранён ниже — «История записи».', done_pred='✅ Правка отправлена бригадиру: запись изменится после подтверждения.', done_same='Изменений нет.', done_files='✅ Добавлено фото: {n}.', done_warn='⚠ Дошло новых фото: {n} из {w} — попробуйте добавить ещё раз.', offers_h='✏️ Правки на подтверждение', offer_from='Правка от {w}', offer_ok='✅ Принять правку', offer_no='✕ Отклонить', offer_wait='ждёт бригадира', offer_rm='убрать фото: ', hist_h='🕓 История записи', hist_note='Как запись выглядела до каждой правки.', hist_was='было до правки {d} · исправил {w}', elog_h='🧾 Журнал записи', f_kind='вид работ', f_text='что сделано', f_ref='привязка', f_date='дата', e_archived='запись в архиве — сначала «↩ Вернуть в паспорт»', e_same='ничего не изменилось', e_noedit='нет права исправлять эту запись', e_offer_who='правку подтверждает бригадир или выше', e_nooffer='нет такой правки', e_arch_who='в архив убирает бригадир или выше (автор — свою запись в первые сутки)', e_unarch_who='вернуть может бригадир или выше', e_in_arch='запись уже в архиве', e_not_arch='запись и так в паспорте', e_del_arch='сначала «🗄 В архив»: удалить насовсем можно только из архива', ok_arch='Убрано в архив', ok_unarch='Возвращено в паспорт', ok_offer='Правка принята', ok_offer_no='Правка отклонена', n_offer='🏗 «{n}»: участник предложил правку записи №{e} паспорта — подтвердите («🏗 Объекты»).'),   # 0.99.14 — passport entries: saved, edit, history, archive, journal
        sa=dict(copy='⧉ Копировать', copy_note='⧉ Копия записи №{n}: исправьте, что нужно, и сохраните — будет новая запись. Фото не копируются.', del_q='Удалить запись №{n} насовсем вместе с фото и историей? Вернуть будет нельзя. Если сомневаетесь — «🗄 В архив».', open='Открыть запись №{n}', log_more='показать всё · ещё {n}', s_arch_h='🗄 Убрать в архив объектов', s_arch_note='Тестовый, ошибочный или законченный — уйдёт из списка в «Архив объектов». Ничего не стирается: открыть, исправить и вернуть можно в любой момент. Удалить насовсем — оттуда.', s_arch_go='🗄 В архив', s_arch_q='Убрать «{n}» в архив объектов?', s_in_arch='🗄 В архиве с {d} · убрал {w}. В списке объектов не видно; паспорт, журнал и переписка сохранены, исправлять можно.', s_back='↩ Вернуть в список объектов', s_del_h='Удалить насовсем', s_del_note='Сотрёт паспорт, фото, историю записей, сроки и журнал объекта — вернуть будет нельзя. Вместе с ним удалится и переписка объекта в чате команды — сообщения, фото и файлы.', s_del_note_keep='Сотрёт паспорт, фото, историю записей, сроки и журнал объекта — вернуть будет нельзя. Разговор в чате команды останется и уйдёт по обычному сроку хранения.', s_del_ph='впишите название: {n}', s_del_q='Удалить «{n}» насовсем? Вернуть будет нельзя.', list_h='🗄 Архив объектов · {n}', list_row='в архиве с {d} · в паспорте: {n}', list_note='Открыть, исправить, вернуть в список или удалить насовсем — на странице объекта.', e_who='объект в архив убирает только управляющий', e_in='объект уже в архиве', e_out='объект и так в списке', e_del_who='удалить объект насовсем может только управляющий', e_del_arch='сначала «🗄 В архив»: удалить насовсем можно только из архива', e_name='впишите название объекта точно — так удаление не случится по ошибке', ok_arch='Убрано в архив объектов', ok_back='Возвращено в список', ok_del='Удалено насовсем', l_arch='объект убран в архив', l_back='объект возвращён из архива', why_del='объект №{n} удалён насовсем', why_conv='переписка объекта №{n} — вместе с объектом'),   # 0.99.14 — a site as a whole: the archive of sites, delete for good; copy an entry
        t_new="🏗 Новый объект", t_new_s="люди, разговор и паспорт сразу", t_veh="🚗 Машина", t_veh_s="или техника: выдача, ТО, сроки", w_site="объект", w_veh="машина", q_conv="💬 Разговор", q_conv_s="переписка объекта", q_new="📌 Новая запись", q_new_s="в паспорт: что сделано, фото", q_arch="🗂 Архив переписки", q_arch_s="по месяцам и поиск", q_print="🖨 Печать", q_print_s="паспорт в PDF", q_cmp_s="две записи с фото рядом", ctl_h="⚙️ Управление объектом", ctl_hv="⚙️ Управление машиной",   # 0.99.90: tiles
        title="Объекты", card="🏗 Объекты", card_wait="ждут подтверждения: {n}", card_sub="· паспорт и архив", back="← Дела", chat="💬 Командный чат", sites="← Объекты",
        tags={"sewer": "канализация", "storm": "ливнёвка", "drain": "дренаж", "water": "вода", "heat": "тёплый пол / отопление", "electric": "электрика / кабели",
              "shaft": "шахта / стояк", "gas": "газ", "hatch": "люк / колодец", "found": "фундамент", "seal": "гидроизоляция", "other": "другое"},
        stages={"build": "стройка", "warranty": "сдан · гарантия и сервис", "final": "окончательно закрыт"},
        s_build="Стройка: переписка объекта хранится вся.", s_build_s="стройка",
        s_war="Сдан {d} · гарантия и сервис до {g}: переписка хранится вся, сервисные выезды пишите в разговор объекта.", s_war_s="гарантия до {g}",
        s_gone="Переписка удалена ({m} мес. после окончательного акта). Паспорт остаётся.", s_gone_s="переписка удалена, паспорт остаётся",
        s_fin="Окончательный акт {d} · переписка хранится до {p}, потом удаляется. Паспорт остаётся.", s_fin_s="переписка хранится до {p}",
        in_pass="в паспорте: {n}", none="Объектов пока нет.", new="＋ Завести объект", name="название объекта", team_same="бригада / разговор — как название", add="Завести",
        new_note="Разговор бригады с этим названием в командном чате становится разговором объекта: пока объект живёт, он не удаляется по обычному сроку.",
        foot="Переписка объекта хранится всю стройку, весь гарантийный и сервисный период и ещё {m} мес. после окончательного приёмо-сдаточного акта. Паспорт объекта — пока его не удалит управляющий.",
        print="🖨 Паспорт для печати", passport="📘 Паспорт объекта", spot="📌 Важный узел в паспорт", propose=" (предложить)",
        what="что сделано: «ливнёвка Ø110, глубина 0,8 м, уклон к колодцу К2»", ref="привязка рулеткой: «от правого угла гаража 3,2 м по оси ворот»",
        gps="📍 Взять точку телефона", gps_note="GPS телефона ошибается на 3–10 м — привязка рулеткой и фото с ориентиром важнее.", save="Сохранить в паспорт",
        stage="Этап объекта", war_m="гарантия, мес. (12)", stage_save="Сохранить этап",
        stage_note="«Сдан · гарантия» — дата акта сдачи и срок гарантии по договору. «Окончательно закрыт» — дата окончательного приёмо-сдаточного акта: с неё переписка хранится {m} мес.",
        search_p="поиск в паспорте", all="все", empty="В паспорте пока пусто. Бригадир отмечает важные узлы до того, как их закроют: трубы, кабели, люки, тёплый пол.",
        arch="🗂 Архив переписки", search_a="поиск: люк, труба, ливнёвка…", open_conv="💬 Открыть разговор объекта", arch_all="вся переписка",
        arch_q="поиск «{q}»", search_c="поиск по переписке объекта", nothing="Ничего не найдено.", voice="🎤 голосовое", pin="📌 В паспорт",
        pin_ask="Привязка рулеткой (можно пусто): «от угла дома 3,2 м»", pin_note="«📌 В паспорт» переносит сообщение с фото в паспорт объекта — он хранится и после удаления переписки.",
        photo="фото", proposed="· предложено, ждёт бригадира", ok_btn="✅ В паспорт", no_btn="✕ Не нужно", del_btn="Удалить", del_q="Удалить запись из паспорта?",
        crew=" · бригада «{t}»", map="карта", acc=" · ±{a} м", p_title="Паспорт объекта: {n}", p_print="🖨 Печать → PDF", p_handed=" · сдан {d}", p_final=" · окончательный акт {d}",
        p_n=" · записей: {n} · составлен {d}", p_none="Записей пока нет.", p_foot="Координаты — точка телефона (точность указана); привязка рулеткой — от постоянных ориентиров.",
        ok="Готово", fail="Не получилось", offline="Нет связи — попробуй ещё раз", saving="Сохраняю…", saved="В паспорте ✓", no_geo="Телефон не даёт место", taking="Беру точку…",
        got="Точка есть", geo_no="Место не дали — можно без точки, привязка рулеткой важнее", point="📍 {lat}, {lon} · точность ±{a} м",
        ok_new="Объект заведён", ok_stage="Этап сохранён", ok_save="Сохранено", ok_del="Удалено",
        e_manage="это делает управляющий или руководитель отдела", e_name="название?", e_exists="такой объект уже есть", e_nosite="нет такого объекта", e_stage="этап?", e_date="дата?",
        e_war="гарантия: от 1 до 120 мес.", e_access="нет доступа к объекту",
        g_h="🔧 Гость (автосервис)", g_none="Гостя пока нет.", g_add="Сделать гостем этой машины", g_off="Снять", g_sure="Снять гостя с машины? Её паспорт закроется для него сразу.",
        g_note="Гость входит как все, с защитой входа, и видит только паспорт этой машины: без переписки команды, архива, людей и дел. Что сделал — предлагает записью, подтверждаете вы. Гость — новый человек, заведённый в «👥 Команде» работником без бригады.",
        g_nobody="Выбирать некого: сначала заведите человека в «👥 Команде» на пульте — работник, без бригады.", g_ok="Гость теперь видит эту машину", g_ok_off="Снят",
        g_err={"in_config": "этот человек записан в config.yaml — гость это человек, заведённый в «👥 Команде»", "no_person": "нет такого человека", "not_free": "этот человек уже в бригаде фирмы — гость это новый человек без бригады", "has_reports": "ему подчиняются люди"}, e_text="напиши, что сделано (труба, глубина, куда идёт)", e_kind="выбери вид работ (нет в списке — «другое» и впиши сам)",
        kind_pick="вид работ…", kind_other="другое — впишу сам", kind_own="вид работ своими словами", e_noentry="нет такой записи",
        e_big="файл до {n} МБ", e_many="не больше {n} файлов в записи", e_type="фото (jpg, png) или pdf", e_nomsg="нет такого сообщения в разговоре объекта",
        e_twice="это сообщение уже в паспорте", e_confirm="подтверждает бригадир или выше", e_del="удалить насовсем может только управляющий — уберите запись в архив",
        from_chat="фото из разговора",
        n_prop="🏗 «{n}»: работник предложил запись в паспорт объекта — подтверди («🏗 Объекты»).",
        n_war="🏗 «{n}»: гарантия кончается {d} — пора гарантийный осмотр. После окончательного акта отметь этап «Окончательно закрыт».",
        n_del="🏗 «{n}»: переписка объекта удалится {d} ({m} мес. после окончательного акта). Важное перенеси в паспорт объекта — он останется.",
        obj_site="объект (дом, сети)", obj_veh="машина / техника", plate="госномер / инвентарный номер", model="марка и модель", stages_v={'build': 'в парке', 'final': 'снята с учёта'},
        v_build="В парке: переписка машины хранится вся.", v_build_s="в парке", v_fin="Снята с учёта {d} · переписка хранится до {p}, потом удаляется. Паспорт остаётся.",
        v_gone="Переписка удалена ({m} мес. после снятия с учёта). Паспорт остаётся.", v_stage="Состояние машины", v_stage_save="Сохранить состояние",
        v_stage_note="«Снята с учёта» — дата, когда машина ушла из парка (продана, списана): с неё переписка хранится {m} мес. Паспорт остаётся.", v_passport="📘 Паспорт машины",
        v_spot="📌 Запись в паспорт", v_what="что произошло: «выдана клиенту, 84 210 км, топливо ¾, царапина на задней левой двери»", v_ref="пробег / моточасы, номер счёта (можно пусто)",
        v_empty="В паспорте пока пусто. Записывай выдачу и возврат с фото со всех сторон, ТО и ремонты — кто делал и по какому счёту.", v_ptitle="Паспорт машины: {n}",
        v_pfinal=" · снята с учёта {d}", v_pfoot="Фото хранятся без скрытых полей. Дату записи ставит тот, кто её написал.", due="📅 Сроки документов",
        dues={'inspect': 'техосмотр', 'insur': 'страховка', 'toll': 'дорожный сбор / винетка', 'tacho': 'калибровка тахографа', 'permit': 'лицензия / разрешение', 'service': 'следующее ТО', 'other': 'другое'},
        due_pick="документ…", due_own="название своими словами", due_until="действует до", due_note="заметка: номер полиса, где лежит бумага", due_add="Сохранить срок",
        due_none="Сроков пока нет. Впиши дату, когда документ кончается — управляющему придёт напоминание за 30 и за 7 дней.", due_left="осталось {n} дн.", due_today="кончается сегодня",
        due_late="истёк {n} дн. назад", due_n="сроки: {n}", due_del_q="Убрать срок?", e_due="выбери документ", e_duemax="не больше {n} сроков на одну машину", e_nodue="нет такого срока",
        e_lead="это делает бригадир или выше", n_due="🚗 «{n}»: {w} действует до {d} — осталось {k} дн.", n_due_late="🚗 «{n}»: {w} — срок истёк {d}.",
        n_vdel="🚗 «{n}»: переписка машины удалится {d} ({m} мес. после снятия с учёта). Важное перенеси в паспорт — он останется.", cmp="↔ До и после", cmp_a="до", cmp_b="после",
        cmp_show="Показать", cmp_none="Для сравнения нужны две записи с фото.", cmp_note="По умолчанию: последняя выдача и последний возврат; если их нет — две последние записи с фото.",
        log_v={'new': 'машина заведена · разговор «{t}»', 'due': 'срок: {w} до {d}', 'due_del': 'срок убран: {w}'},
        push="🏗 FLOKTRON: новое в «Объектах»", why_del="объект «{n}»: {m} мес. после окончательного акта",
        log=dict(new="объект заведён · бригада «{t}»", stage="этап: {s} с {d}", war=", гарантия {m} мес.", entry="паспорт №{e}: запись · {t}", prop="паспорт №{e}: предложение · {t}",
                 conf="паспорт №{e}: предложение подтверждено", deleted="паспорт №{e}: удалено насовсем — {t}", declined="паспорт №{e}: предложение отклонено",
                 edited="паспорт №{e}: исправлено — {w}{by}", by=" (предложил {w})", offered="паспорт №{e}: предложена правка — {w}",
                 off_no="паспорт №{e}: правка отклонена (предложил {w})", archived="паспорт №{e}: убрано в архив", unarch="паспорт №{e}: возвращено из архива",
                 photo="паспорт №{e}: добавлено фото", rm_n="убрано фото: {n}", rm_ask="убрать фото: {n}", purged="переписка удалена: {n} сообщ. (паспорт остаётся)"),
        d=dict(title="Объекты", n="объектов", wait="ждут подтверждения", entries="записей", until="до", gone="переписка удалена", open="Открыть объекты", add="＋ Объект или машина")),
}


def tx(cfg):
    return TEXT.get(C.lang_of(cfg)) or TEXT["en"]


# ---------------------------------------------------------------- settings and storage
def scfg(cfg):
    s = C.ccfg(cfg).get("sites") or {}

    def num(k, d, lo, hi):
        try:
            v = int(s.get(k) or d)
        except (TypeError, ValueError):
            v = d
        return v if lo <= v <= hi else d
    m = s.get("map_url")
    m = MAP_URL if m is None else str(m)
    return {"enabled": s.get("enabled") is True, "names": s.get("names") is True, "keep_months": num("keep_months", 12, 1, 120),
            "warranty_months": num("warranty_months", 12, 1, 120), "map_url": m if m.startswith("https://") else "",
            "conv_with_site": s.get("conv_with_site") is not False}


def enabled(cfg):
    return TC.enabled(cfg) and scfg(cfg)["enabled"]


def own_key(text):
    return "u_" + hashlib.sha256(text.encode("utf-8")).hexdigest()[:8]


def is_veh(s):
    return bool(s) and s.get("kind") == "vehicle"


def veh_pack(cfg):
    """The pack whose kinds of work a vehicle takes: the company's own industry when it is rental or logistics, else rental."""
    p = str((C.ccfg(cfg).get("sites") or {}).get("industry") or "")
    return p if p in V_PACKS else "rental"


def kinds(cfg, s=None):
    """The kinds of work offered in the passport form → [(group title, [(key, label), …]), …] in the company language.
    1) channels.sites.kinds — the company's own list: [{group: "Warehouse", items: ["racks", "gate / ramp"]}];
    2) else channels.sites.industry (default construction) → «work_kinds» of templates/industry/<id>.json;
    3) else the kinds before 0.84. «other» is never in the list — the form adds it last, with a field for own words.
    For a vehicle (s) — the list of the rental or logistics pack; the company's own list only when that is its industry."""
    veh = is_veh(s)
    s = C.ccfg(cfg).get("sites") or {}
    if veh and str(s.get("industry") or "") not in V_PACKS:
        return _pack_kinds(cfg, veh_pack(cfg))
    out = []
    own = s.get("kinds")
    if isinstance(own, list):
        for g in own[:OWN_GROUPS]:
            if not isinstance(g, dict) or not isinstance(g.get("items"), list):
                continue
            items = [_one(x, OWN_LEN) for x in g["items"][:OWN_ITEMS] if isinstance(x, (str, int, float))]
            items = [(own_key(x), x) for x in items if x]
            if items:
                out.append((_one(g.get("group"), 40), items))
    return out or _pack_kinds(cfg, veh_pack(cfg) if veh else None)


def _pack_kinds(cfg, pack=None):
    s, lang, t, out = C.ccfg(cfg).get("sites") or {}, C.lang_of(cfg), tx(cfg), []
    pack = pack or str(s.get("industry") or "construction")
    if re.match(r"^[a-z_]{1,30}$", pack):
        try:
            with open(os.path.join(PACKS, pack + ".json"), encoding="utf-8") as f:
                wk = json.load(f).get("work_kinds") or []
            for g in wk:
                items = [(str(x["id"]), str(x.get(lang) or x["en"])) for x in g["items"] if re.match(r"^[a-z_]{1,20}$", str(x.get("id") or "")) and x["id"] != "other"]
                if items:
                    out.append((str((g.get("group") or {}).get(lang) or (g.get("group") or {}).get("en") or ""), items))
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            out = []
    return out or [("", [(k, t["tags"][k]) for k in TAGS if k != "other"])]


def kind_labels(cfg, s=None):
    """key → label: the kinds before 0.84, the industry list, the company's own list, «other» last — an entry keeps its
    label when the company later switches to its own list. A key found nowhere reads as «other». For a vehicle (s) the
    labels of its own list win («electric» reads «electrics», not «electrics / cables»)."""
    t = tx(cfg)
    d = {k: t["tags"][k] for k in TAGS if k != "other"}
    for _, items in _pack_kinds(cfg) + kinds(cfg) + (kinds(cfg, s) if is_veh(s) else []):
        d.update(items)
    d["other"] = t["tags"]["other"]
    return d


def kind_of(cfg, e, labels=None):
    """The label of an entry's kind of work; for «other» — the words the person typed."""
    if e.get("tag") == "other" and (e.get("tag_txt") or "").strip():
        return e["tag_txt"].strip()
    labels = labels or kind_labels(cfg)
    return labels.get(e.get("tag")) or labels["other"]


def kind_select(cfg, s=None, sel="", sel_txt=""):
    """sel / sel_txt (0.99.14) — the edit form opens with what is written."""
    t = tx(cfg)
    on = lambda k: " selected" if k == sel else ""   # noqa: E731
    return (f'<select name="tag" id="kind"><option value=""{"" if sel else " selected"} disabled>{escape(t["kind_pick"])}</option>'
            + "".join((f'<optgroup label="{escape(g, True)}">' if g else "") + "".join(f'<option value="{escape(k, True)}"{on(k)}>{escape(v)}</option>' for k, v in items)
                      + ("</optgroup>" if g else "") for g, items in kinds(cfg, s))
            + f'<option value="other"{on("other")}>{escape(t["kind_other"])}</option></select>'
            f'<input name="tag_txt" id="kindt" maxlength="{OWN_LEN}" value="{escape(sel_txt or "", True)}" placeholder="{escape(t["kind_own"], True)}"{"" if sel == "other" else " hidden"}>')


def home(cfg):
    """The folder with the base and the files. Default ~/.floktron/sites — outside any synced cloud folder."""
    d = os.path.expanduser(str((C.ccfg(cfg).get("sites") or {}).get("dir") or ""))
    return d if d and os.path.isabs(d) else os.path.join(os.path.expanduser("~"), ".floktron", "sites")


def files_dir(cfg):
    return os.path.join(home(cfg), "files")


def _db(cfg):
    d = home(cfg)
    os.makedirs(d, mode=0o700, exist_ok=True)
    path = os.path.join(d, "sites.db")
    new = not os.path.exists(path)
    con = sqlite3.connect(path, timeout=10, isolation_level=None)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA secure_delete=ON")
    con.executescript("""
CREATE TABLE IF NOT EXISTS site(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, team TEXT UNIQUE, stage TEXT, handed TEXT, war_m INTEGER,
                                final TEXT, created REAL, by TEXT, purged REAL);
CREATE TABLE IF NOT EXISTS entry(id INTEGER PRIMARY KEY AUTOINCREMENT, site INTEGER, date TEXT, tag TEXT, text TEXT, ref TEXT, lat REAL, lon REAL, acc REAL,
                                 by_pid TEXT, by_role TEXT, by_team TEXT, state TEXT, ts REAL, src_msg INTEGER, ok_by TEXT);
CREATE TABLE IF NOT EXISTS efile(fid TEXT PRIMARY KEY, entry INTEGER, name TEXT, mime TEXT, size INTEGER);
CREATE TABLE IF NOT EXISTS slog(ts REAL, site INTEGER, by TEXT, what TEXT);
CREATE TABLE IF NOT EXISTS sent(k TEXT PRIMARY KEY, ts REAL);
CREATE TABLE IF NOT EXISTS due(id INTEGER PRIMARY KEY AUTOINCREMENT, site INTEGER, what TEXT, what_txt TEXT, date TEXT, note TEXT, by TEXT, ts REAL);
""")
    cols = [r[1] for r in con.execute("PRAGMA table_info(site)")]
    for c in ("kind", "plate", "model"):                           # 0.85 — a vehicle / a machine as a kind of site
        if c not in cols:
            con.execute(f"ALTER TABLE site ADD COLUMN {c} TEXT")   # nosec B608 — the three fixed names above
    for c, typ in (("arch", "REAL"), ("arch_by", "TEXT")):         # 0.99.14 — a site in the archive of sites
        if c not in cols:
            con.execute(f"ALTER TABLE site ADD COLUMN {c} {typ}")  # nosec B608 — the two fixed names above
    if "tag_txt" not in [r[1] for r in con.execute("PRAGMA table_info(entry)")]:
        con.execute("ALTER TABLE entry ADD COLUMN tag_txt TEXT")   # 0.84 — «other» in the person's own words
    ecols = [r[1] for r in con.execute("PRAGMA table_info(entry)")]
    for c, typ in (("arch", "REAL"), ("arch_by", "TEXT"), ("upd", "REAL")):   # 0.99.14 — the passport archive, the last edit
        if c not in ecols:
            con.execute(f"ALTER TABLE entry ADD COLUMN {c} {typ}")        # nosec B608 — the three fixed names above
    if "gone" not in [r[1] for r in con.execute("PRAGMA table_info(efile)")]:
        con.execute("ALTER TABLE efile ADD COLUMN gone REAL")             # 0.99.14 — a photo removed by an edit: the file stays for the history
    if "entry" not in [r[1] for r in con.execute("PRAGMA table_info(slog)")]:
        con.execute("ALTER TABLE slog ADD COLUMN entry INTEGER")          # 0.99.14 — the journal line of a passport entry
    con.execute("CREATE TABLE IF NOT EXISTS ever(id INTEGER PRIMARY KEY AUTOINCREMENT, entry INTEGER, kind TEXT, ts REAL, by TEXT, data TEXT, state TEXT)")
    if new:
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
    return at_rest.attach(con, at_rest.SITES)               # 1.1.8: record texts on disk only in the encrypted form


def _q(cfg, sql, args=(), one=False):
    with _L:
        con = _db(cfg)
        try:
            cur = con.execute(sql, args)
            if sql.lstrip().upper().startswith("SELECT"):
                r = [dict(x) for x in cur.fetchall()]
                return (r[0] if r else None) if one else r
            return cur.lastrowid
        finally:
            con.close()


def _once(cfg, k):
    with _L:
        con = _db(cfg)
        try:
            if con.execute("SELECT 1 FROM sent WHERE k=?", (k,)).fetchone():
                return False
            con.execute("INSERT INTO sent VALUES(?,?)", (k, time.time()))
            return True
        finally:
            con.close()


def _log(cfg, sid, by, what, eid=None):
    _q(cfg, "INSERT INTO slog(ts,site,by,what,entry) VALUES(?,?,?,?,?)", (time.time(), sid, by, str(what)[:300], eid))


def _one(s, n):
    return re.sub(r"\s+", " ", str(s or "")).strip()[:n]


def _int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return 0


def _notify(cfg, pid, text):
    """One short line in the person's own channel and a push with one fixed line."""
    u = C.people(cfg).get(pid)
    if not u:
        return
    p = C.paths(cfg)
    C._append(p["feed"], {"id": secrets.token_hex(5), "ts": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"), "person": pid, "text": text[:500], "buttons": []})
    if u["channel"] == "email" and u["email"]:
        C._append(p["queue"], {"person": pid, "text": text[:500], "buttons": []})
    out = cfg.get("_outbox")
    if u["channel"] == "telegram" and u["manager"] and not out:
        def go():
            import task_notice
            task_notice._telegram(cfg, text, [])
        threading.Thread(target=go, daemon=True).start()
    if not u["push"]:
        return
    if out:
        C.push(cfg, u, "", out, text=tx(cfg)["push"])
    else:
        threading.Thread(target=C.push, args=(cfg, u, "", None, "", tx(cfg)["push"]), daemon=True).start()


# ---------------------------------------------------------------- sites, stages, rights
def cid_of(team):
    return "t-" + TC._h("team|" + team)


def _add_months(d, n):
    y, m = divmod(d.month - 1 + n, 12)
    y += d.year
    m += 1
    return datetime.date(y, m, min(d.day, calendar.monthrange(y, m)[1]))


def dates(cfg, s):
    """The key dates of a site: the end of the warranty, the day its conversation is deleted (the final act + keep_months)."""
    war = _add_months(datetime.date.fromisoformat(s["handed"]), int(s["war_m"] or scfg(cfg)["warranty_months"])) if s.get("handed") else None
    gone = _add_months(datetime.date.fromisoformat(s["final"]), scfg(cfg)["keep_months"]) if s.get("final") else None
    return war, gone


def sites(cfg, archived=False):
    """The sites of the list; archived=True — the archive of sites (0.99.14)."""
    return _q(cfg, "SELECT * FROM site WHERE arch IS " + ("NOT NULL" if archived else "NULL") + " ORDER BY stage='final', name")   # nosec B608 — a fixed choice


def site(cfg, sid):
    return _q(cfg, "SELECT * FROM site WHERE id=?", (_int(sid),), one=True)


def can_view(cfg, pid, s, P=None):
    P = P if P is not None else TC.people(cfg)
    if pid not in P or not s:
        return False
    if TC.is_guest(P[pid]):                                   # 0.87: a guest (a workshop) — only the vehicles named for them
        return is_veh(s) and s["id"] in P[pid]["guest"]
    cv = TC.conv(cfg, cid_of(s["team"])) or {"kind": "team", "team": s["team"], "a": "", "b": ""}
    return TC.can_see(cfg, pid, cv, P)


def can_conv(cfg, pid, s, P=None):
    """0.87: the conversation of the site (its archive, «from the conversation») — never for a guest."""
    P = P if P is not None else TC.people(cfg)
    return can_view(cfg, pid, s, P) and not TC.is_guest(P[pid])


def guests(cfg, s, P=None):
    P = P if P is not None else TC.people(cfg)
    return sorted((i for i, u in P.items() if TC.is_guest(u) and s["id"] in u["guest"]), key=lambda i: P[i]["name"].lower())


def guest_set(cfg, pid, sid, who, on):
    """0.87: the manager or a head of department makes a person a guest of one vehicle, or takes them off. → error or ''."""
    import team
    t, s = tx(cfg), site(cfg, sid)
    if not s or not is_veh(s) or not can_manage(cfg, pid) or not can_view(cfg, pid, s):
        return t["e_access"]
    err = team.guest_set(cfg, who, s["id"], on)
    return t["g_err"].get(err, t["fail"]) if err else ""


def guest_block(cfg, pid, s, P=None):
    import team
    t = tx(cfg)
    P = P if P is not None else TC.people(cfg)
    G = guests(cfg, s, P)
    rows = "".join(f'<div class="l2"><b>{escape(P[i]["name"])}</b> <button class="sm np" data-op="{_op({"op": "guest_del", "sid": s["id"], "who": i})}" data-sure="{escape(t["g_sure"], True)}">{t["g_off"]}</button></div>' for i in G)
    cand = sorted(((i, str(u.get("name") or i)) for i, u in team.load(cfg).items()
                   if i not in G and (isinstance(u.get("guest"), list) or (not u.get("team") and (u.get("role") or "worker") == "worker"))), key=lambda x: x[1].lower())
    add = (f'<div class="fm" id="gf"><select name="who">' + "".join(f'<option value="{escape(i, True)}">{escape(n)}</option>' for i, n in cand) + '</select>'   # the whole name: «Tester» alone is not recognised
           f'<button class="sm" data-op="{_op({"op": "guest_add", "sid": s["id"]})}" data-form="gf">{t["g_add"]}</button></div>') if cand else f'<div class="muted">{t["g_nobody"]}</div>'
    return (f'<details class="np"><summary>{t["g_h"]} · {len(G)}</summary><div class="card">' + (rows or f'<div class="muted">{t["g_none"]}</div>') + add
            + f'<div class="muted">{t["g_note"]}</div></div></details>')


def can_write(cfg, pid, s, P=None):
    """The passport is written by a crew leader, a head of department, the manager; a worker proposes."""
    P = P if P is not None else TC.people(cfg)
    return can_view(cfg, pid, s, P) and P[pid]["role"] in ("boss", "head", "lead")


def can_manage(cfg, pid, P=None):
    P = P if P is not None else TC.people(cfg)
    return (P.get(pid) or {}).get("role") in ("boss", "head")


def create(cfg, pid, name, team, kind="", plate="", model=""):
    """A new site; kind="vehicle" — a vehicle or a machine with its plate (or inventory number) and model."""
    t = tx(cfg)
    if not can_manage(cfg, pid):
        return None, t["e_manage"]
    name = _one(name, 80)
    team = _one(team, 60) or name[:60]
    if len(name) < 2:
        return None, t["e_name"]
    if _q(cfg, "SELECT 1 FROM site WHERE team=?", (team,), one=True):
        return None, t["e_exists"]
    veh = kind == "vehicle"
    sid = _q(cfg, "INSERT INTO site(name,team,stage,war_m,created,by,kind,plate,model) VALUES(?,?,?,?,?,?,?,?,?)",
             (name, team, "build", scfg(cfg)["warranty_months"], time.time(), pid, "vehicle" if veh else None, _one(plate, 20) if veh else None, _one(model, 60) if veh else None))
    _log(cfg, sid, pid, (t["log_v"] if veh else t["log"])["new"].format(t=team))
    return sid, ""


def set_stage(cfg, pid, sid, stage, date, war_m=None):
    t, s = tx(cfg), site(cfg, sid)
    if not s:
        return t["e_nosite"]
    if not can_manage(cfg, pid):
        return t["e_manage"]
    veh = is_veh(s)
    if stage not in (V_STAGES if veh else STAGES):
        return t["e_stage"]
    date = str(date or datetime.date.today().isoformat())
    try:
        datetime.date.fromisoformat(date)
    except ValueError:
        return t["e_date"]
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", date):
        return t["e_date"]
    m = None
    if stage == "build":
        _q(cfg, "UPDATE site SET stage='build', handed=NULL, final=NULL WHERE id=?", (s["id"],))
    elif stage == "warranty":
        try:
            m = int(war_m or s["war_m"] or scfg(cfg)["warranty_months"])
        except (TypeError, ValueError):
            return t["e_war"]
        if not 1 <= m <= 120:
            return t["e_war"]
        _q(cfg, "UPDATE site SET stage='warranty', handed=?, war_m=?, final=NULL WHERE id=?", (date, m, s["id"]))
    else:
        if not s["handed"] and not veh:
            _q(cfg, "UPDATE site SET handed=? WHERE id=?", (date, s["id"]))
        _q(cfg, "UPDATE site SET stage='final', final=? WHERE id=?", (date, s["id"]))
    _log(cfg, s["id"], pid, t["log"]["stage"].format(s=stage_name(cfg, s, stage), d=date) + (t["log"]["war"].format(m=m) if m else ""))
    return ""


def stage_name(cfg, s, stage=None):
    t = tx(cfg)
    return (t["stages_v"] if is_veh(s) else t["stages"]).get(stage or s["stage"]) or t["stages"][stage or s["stage"]]


def ico(s):
    return "🚗" if is_veh(s) else "🏗"


def title_of(s):
    """The name of a site; for a vehicle — with its plate and model."""
    return " · ".join(x for x in (s["name"], s.get("plate") if is_veh(s) else "", s.get("model") if is_veh(s) else "") if x)


def keep_convs(cfg, today=None):
    """The conversations of the team chat that are NOT deleted by age now: sites that are being built or under warranty, and
    closed ones until keep_months after the final act have passed. Called by team_chat.purge."""
    today = today or datetime.date.today()
    out = set()
    for s in _q(cfg, "SELECT * FROM site WHERE purged IS NULL"):
        gone = dates(cfg, s)[1]
        if gone is None or today < gone:
            out.add(cid_of(s["team"]))
    return out


def purge_due(cfg, today=None):
    """The conversation of a site whose keep_months after the final act have passed is deleted as a whole. The passport stays."""
    today = today or datetime.date.today()
    t, n = tx(cfg), 0
    for s in _q(cfg, "SELECT * FROM site WHERE stage='final' AND purged IS NULL"):
        gone = dates(cfg, s)[1]
        if not gone or today < gone:
            continue
        cid = cid_of(s["team"])
        with TC._L:
            con = TC._db(cfg)
            try:
                k = TC._drop(cfg, con, [x[0] for x in con.execute("SELECT id FROM msg WHERE conv=?", (cid,)).fetchall()])
                if k:
                    con.execute("INSERT INTO dellog VALUES(?,?,?,?,?)", (time.time(), "FLOKTRON", cid, k, t["why_del"].format(n=s["name"], m=scfg(cfg)["keep_months"])[:120]))
            finally:
                con.close()
        _q(cfg, "UPDATE site SET purged=? WHERE id=?", (time.time(), s["id"]))
        _log(cfg, s["id"], "FLOKTRON", t["log"]["purged"].format(n=k))
        n += k
    return n


def boss_id(cfg):
    return next((i for i, u in TC.people(cfg).items() if u["role"] == "boss"), None)


def _dm(d):
    if isinstance(d, str):
        return f"{d[8:10]}.{d[5:7]}.{d[:4]}" if d else "—"
    return d.strftime("%d.%m.%Y") if d else "—"


def tick(cfg, now=None, force=False):
    """The warranty notice and the deletion notice (30 days before), then the deletion. At most once in 10 minutes."""
    k = home(cfg)
    if not force and time.time() - _TICK.get(k, 0) < 600:
        return
    _TICK[k] = time.time()
    today, t = (now or datetime.datetime.now()).date(), tx(cfg)
    try:
        b = boss_id(cfg)
        for s in _q(cfg, "SELECT * FROM site WHERE purged IS NULL"):
            war, gone = dates(cfg, s)
            if s["arch"]:                                       # 0.99.14: a site in the archive — no reminders
                continue
            if b and s["stage"] == "warranty" and war and (war - today).days <= 30 and _once(cfg, f"war|{s['id']}|{war}"):
                _notify(cfg, b, t["n_war"].format(n=s["name"], d=_dm(war)))
            if b and gone and (gone - today).days <= 30 and _once(cfg, f"gone|{s['id']}|{gone}"):
                _notify(cfg, b, t["n_vdel" if is_veh(s) else "n_del"].format(n=s["name"], d=_dm(gone), m=scfg(cfg)["keep_months"]))
            if b and is_veh(s) and s["stage"] != "final":
                due_tick(cfg, s, b, today)
        purge_due(cfg, today)
    except (sqlite3.Error, OSError, ValueError) as e:
        print(f"sites: tick — {str(e)[:80]}", file=sys.stderr)


# ---------------------------------------------------------------- the deadlines of a vehicle's documents (0.85)
def dues(cfg, sid):
    return _q(cfg, "SELECT * FROM due WHERE site=? ORDER BY date, id", (_int(sid),))


def due_name(cfg, d):
    t = tx(cfg)
    if d.get("what") == "other" and (d.get("what_txt") or "").strip():
        return d["what_txt"].strip()
    return t["dues"].get(d.get("what")) or t["dues"]["other"]


def due_days(d, today=None):
    return (datetime.date.fromisoformat(d["date"]) - (today or datetime.date.today())).days


def due_state(cfg, d, today=None):
    """→ (css class, words): late — expired, soon — 30 days or less, ok."""
    t, k = tx(cfg), due_days(d, today)
    if k < 0:
        return "late", t["due_late"].format(n=-k)
    return ("soon" if k <= 30 else "ok"), (t["due_today"] if k == 0 else t["due_left"].format(n=k))


def due_set(cfg, pid, sid, what, date, note="", what_txt=""):
    """The date a document of the vehicle ends. One line per document (a new date replaces the old one); «other» — by its name."""
    t, s = tx(cfg), site(cfg, sid)
    if not s or not is_veh(s) or not can_view(cfg, pid, s):
        return t["e_access"]
    if not can_write(cfg, pid, s):
        return t["e_lead"]
    if what not in DUES:
        return t["e_due"]
    what_txt = _one(what_txt, OWN_LEN) if what == "other" else ""
    if what == "other" and not what_txt:
        return t["e_due"]
    date = str(date or "")
    try:
        datetime.date.fromisoformat(date)
    except ValueError:
        return t["e_date"]
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", date):
        return t["e_date"]
    old = _q(cfg, "SELECT id FROM due WHERE site=? AND what=? AND COALESCE(what_txt,'')=?", (s["id"], what, what_txt), one=True)
    if old:
        _q(cfg, "DELETE FROM due WHERE id=?", (old["id"],))
    elif len(dues(cfg, s["id"])) >= DUE_MAX:
        return t["e_duemax"].format(n=DUE_MAX)
    _q(cfg, "INSERT INTO due(site,what,what_txt,date,note,by,ts) VALUES(?,?,?,?,?,?,?)", (s["id"], what, what_txt or None, date, _one(note, 200), pid, time.time()))
    _log(cfg, s["id"], pid, t["log_v"]["due"].format(w=what_txt or t["dues"][what], d=date))
    return ""


def due_del(cfg, pid, did):
    t = tx(cfg)
    d = _q(cfg, "SELECT * FROM due WHERE id=?", (_int(did),), one=True)
    s = site(cfg, d["site"]) if d else None
    if not d or not s or not can_view(cfg, pid, s):
        return t["e_nodue"]
    if not can_write(cfg, pid, s):
        return t["e_lead"]
    _q(cfg, "DELETE FROM due WHERE id=?", (d["id"],))
    _log(cfg, s["id"], pid, t["log_v"]["due_del"].format(w=due_name(cfg, d)))
    return ""


def due_tick(cfg, s, boss, today):
    """One line to the manager 30 days before, 7 days before and after the date has passed — once each for a date."""
    t = tx(cfg)
    for d in dues(cfg, s["id"]):
        try:
            k = due_days(d, today)
        except ValueError:
            continue
        step = "late" if k < 0 else ("7" if k <= 7 else ("30" if k <= 30 else ""))
        if step and _once(cfg, f"due|{d['id']}|{d['date']}|{step}"):
            w = due_name(cfg, d)
            _notify(cfg, boss, t["n_due_late"].format(n=s["name"], w=w, d=_dm(d["date"])) if k < 0 else t["n_due"].format(n=s["name"], w=w, d=_dm(d["date"]), k=k))


# ---------------------------------------------------------------- the passport
def _sniff(data):
    m = TC.sniff(data)
    return m if m in ("image/jpeg", "image/png", "application/pdf") else ""


def _save_file(cfg, eid, data, name):
    mime = _sniff(data)
    if not mime:
        return tx(cfg)["e_type"]
    if mime == "image/jpeg":
        data = TC.strip_jpeg(data)
    elif mime == "image/png":
        data = TC.strip_png(data)
    fid = secrets.token_hex(16)
    os.makedirs(files_dir(cfg), mode=0o700, exist_ok=True)
    at_rest.write_new(os.path.join(files_dir(cfg), fid), data)     # 1.1.8: encrypted on disk
    _q(cfg, "INSERT INTO efile(fid,entry,name,mime,size) VALUES(?,?,?,?,?)", (fid, eid, re.sub(r"[^\w.\- ]", "_", str(name or "photo"))[:60], mime, len(data)))
    return ""


def add_entry(cfg, pid, sid, d, src_msg=None):
    """An entry of the passport → (id, '') or (None, the reason). d: tag, text, ref, lat, lon, acc, date."""
    t, P, s = tx(cfg), TC.people(cfg), site(cfg, sid)
    if not s or not can_view(cfg, pid, s, P):
        return None, t["e_access"]
    u = P[pid]
    if d.get("tag") == "":
        return None, t["e_kind"]
    labels = kind_labels(cfg, s)
    tag = d.get("tag") if d.get("tag") in labels else "other"
    tag_txt = _one(d.get("tag_txt"), OWN_LEN) if tag == "other" else ""
    text = re.sub(r"[ \t]+", " ", str(d.get("text") or "")).strip()[:1500]
    ref = _one(d.get("ref"), 300)
    if len(text) < 3 and not src_msg:
        return None, t["e_text"]
    lat = lon = acc = None
    if d.get("lat") not in (None, "") and d.get("lon") not in (None, ""):
        try:
            lat, lon = round(float(d["lat"]), 6), round(float(d["lon"]), 6)
            acc = round(float(d.get("acc") or 0), 1) or None
            if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                lat = lon = acc = None
        except (TypeError, ValueError):
            lat = lon = acc = None
    date = str(d.get("date") or "")
    try:
        datetime.date.fromisoformat(date)
    except ValueError:
        date = datetime.date.today().isoformat()
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", date):
        date = datetime.date.today().isoformat()
    st = "ok" if can_write(cfg, pid, s, P) else "prop"
    eid = _q(cfg, "INSERT INTO entry(site,date,tag,text,ref,lat,lon,acc,by_pid,by_role,by_team,state,ts,src_msg,tag_txt) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
             (s["id"], date, tag, text, ref, lat, lon, acc, pid, u["role"], u["team"], st, time.time(), src_msg, tag_txt or None))
    _log(cfg, s["id"], pid, t["log"]["entry" if st == "ok" else "prop"].format(e=eid, t=tag_txt or labels[tag]), eid)
    if st == "prop":
        up = u.get("reports_to")
        if up and up in P:
            _notify(cfg, up, t["n_prop"].format(n=s["name"]))
    return eid, ""


def _entry(cfg, eid):
    return _q(cfg, "SELECT * FROM entry WHERE id=?", (_int(eid),), one=True)


def add_file(cfg, pid, eid, data, name):
    t, e = tx(cfg), _entry(cfg, eid)
    if not e:
        return t["e_noentry"]
    s = site(cfg, e["site"])
    # 0.99.14: who writes to the passport adds photos; the author — to their own proposal or right after writing (10 minutes)
    if not s or not can_view(cfg, pid, s) or not (can_write(cfg, pid, s) or (e["by_pid"] == pid and (e["state"] == "prop" or time.time() - (e["ts"] or 0) < 600))):
        return t["e_access"]
    if e["arch"]:
        return t["sn"]["e_archived"]
    if not data or len(data) > MAX_MB * 1048576:
        return t["e_big"].format(n=MAX_MB)
    if len(efiles(cfg, e["id"])) >= MAX_FILES:
        return t["e_many"].format(n=MAX_FILES)
    err = _save_file(cfg, e["id"], data, name)
    if not err and time.time() - (e["ts"] or 0) > 600:
        _log(cfg, e["site"], pid, t["log"]["photo"].format(e=e["id"]), e["id"])
    return err


def pin(cfg, pid, sid, mid, tag, ref):
    """📌 A message from the site's conversation (its text and its photos / pdf) → an entry of the passport."""
    t, s = tx(cfg), site(cfg, sid)
    if not s or not can_conv(cfg, pid, s):
        return None, t["e_access"]
    cid, mid = cid_of(s["team"]), _int(mid)
    with TC._L:
        con = TC._db(cfg)
        try:
            m = con.execute("SELECT id, uid, ts, text, kind FROM msg WHERE id=? AND conv=?", (mid, cid)).fetchone()
            att = [dict(a) for a in con.execute("SELECT fid, name, mime FROM att WHERE msg=?", (mid,))] if m else []
        finally:
            con.close()
    if not m or m["kind"] in ("e2e", "sys"):
        return None, t["e_nomsg"]
    if _q(cfg, "SELECT 1 FROM entry WHERE site=? AND src_msg=?", (s["id"], mid), one=True):
        return None, t["e_twice"]
    eid, err = add_entry(cfg, pid, sid, {"tag": tag, "text": m["text"] or t["from_chat"], "ref": ref,
                                         "date": datetime.date.fromtimestamp(m["ts"]).isoformat()}, src_msg=mid)
    if not eid:
        return None, err
    for a in att[:MAX_FILES]:
        fp = os.path.join(TC.files_dir(cfg), a["fid"])
        if a["mime"].startswith("audio/") or not TC.FID_RX.match(a["fid"]) or not os.path.isfile(fp):
            continue
        data = at_rest.read_file(fp)                      # 1.1.8: the chat's file is encrypted on disk
        if data is not None:
            _save_file(cfg, eid, data, a["name"])
    return eid, ""


def delete_entry(cfg, pid, eid, force=False):
    t, e = tx(cfg), _entry(cfg, eid)
    if not e:
        return t["e_noentry"]
    s = site(cfg, e["site"])
    if not can_view(cfg, pid, s):
        return t["e_del"]
    if not force and (TC.people(cfg).get(pid) or {}).get("role") != "boss":   # 0.99.14: for good — only the manager (from the passport or the archive)
        return t["e_del"]
    for f in _q(cfg, "SELECT fid FROM efile WHERE entry=?", (e["id"],)):
        try:
            os.remove(os.path.join(files_dir(cfg), f["fid"]))
        except OSError:
            pass
    _q(cfg, "DELETE FROM efile WHERE entry=?", (e["id"],))
    _q(cfg, "DELETE FROM ever WHERE entry=?", (e["id"],))
    _q(cfg, "DELETE FROM entry WHERE id=?", (e["id"],))
    _log(cfg, e["site"], pid, t["log"]["declined" if force else "deleted"].format(e=e["id"], t=kind_of(cfg, e, kind_labels(cfg, s))), e["id"])
    return ""


def confirm(cfg, pid, eid, ok):
    t, e = tx(cfg), _entry(cfg, eid)
    if not e:
        return t["e_noentry"]
    if not can_write(cfg, pid, site(cfg, e["site"])):
        return t["e_confirm"]
    if ok:
        _q(cfg, "UPDATE entry SET state='ok', ok_by=? WHERE id=?", (pid, e["id"]))
        _log(cfg, e["site"], pid, t["log"]["conf"].format(e=e["id"]), e["id"])
        return ""
    return delete_entry(cfg, pid, eid, force=True)


# ---------------------------------------------------------------- 0.99.14: edits, the history, proposed changes, the archive
def efiles(cfg, eid):
    return _q(cfg, "SELECT * FROM efile WHERE entry=? AND gone IS NULL ORDER BY rowid", (_int(eid),))


def offers(cfg, eid):
    return _q(cfg, "SELECT * FROM ever WHERE entry=? AND kind='prop' AND state='prop' ORDER BY ts", (_int(eid),))


def _dt(ts):
    return datetime.datetime.fromtimestamp(ts).strftime("%d.%m.%Y %H:%M") if ts else "—"


def _who(cfg, pid):
    return TC.first_name(C.person(cfg, pid), pid) if pid and pid != "FLOKTRON" else "FLOKTRON"


def can_edit(cfg, pid, e, s, P=None):
    """Changes at once: who writes to the passport (a crew leader and above); the author — their own unconfirmed proposal."""
    if not e or not s or not can_view(cfg, pid, s, P):
        return False
    return can_write(cfg, pid, s, P) or (e["by_pid"] == pid and e["state"] == "prop")


def can_offer(cfg, pid, e, s, P=None):
    """Proposes a change: a person of the site (never a guest) who cannot change it at once."""
    return bool(e and s) and can_conv(cfg, pid, s, P) and not can_edit(cfg, pid, e, s, P)


def _snap(cfg, e):
    return {"tag": e["tag"], "tag_txt": e["tag_txt"] or "", "text": e["text"] or "", "ref": e["ref"] or "", "date": e["date"] or "",
            "files": [{"fid": f["fid"], "name": f["name"], "mime": f["mime"]} for f in efiles(cfg, e["id"])]}


def _new_vals(cfg, s, d, e):
    labels = kind_labels(cfg, s)
    tag = d.get("tag") if d.get("tag") in labels else e["tag"]

    def g(k, old):
        v = d.get(k)
        return str(old or "") if v is None else str(v)
    date = str(d.get("date") or "")
    try:
        datetime.date.fromisoformat(date)
    except ValueError:
        date = e["date"]
    return {"tag": tag, "tag_txt": _one(g("tag_txt", e["tag_txt"]), OWN_LEN) if tag == "other" else "",
            "text": re.sub(r"[ \t]+", " ", g("text", e["text"])).strip()[:1500], "ref": _one(g("ref", e["ref"]), 300),
            "date": date if re.match(r"^\d{4}-\d{2}-\d{2}$", date) else e["date"]}


def _diff(cfg, e, new):
    t, out = tx(cfg)["sn"], []
    if new["tag"] != e["tag"] or (new.get("tag_txt") or "") != (e["tag_txt"] or ""):
        out.append(t["f_kind"])
    for k, n in (("text", "f_text"), ("ref", "f_ref"), ("date", "f_date")):
        if (new.get(k) or "") != (e[k] or ""):
            out.append(t[n])
    return out


def _apply(cfg, pid, e, new, rm, by=""):
    """A change: the previous version goes to «ever» (kind 'old'), the entry is updated, removed photos are marked «gone»."""
    t = tx(cfg)
    ch, rmv = _diff(cfg, e, new), [f for f in efiles(cfg, e["id"]) if f["fid"] in rm]
    if not ch and not rmv:
        return []
    _q(cfg, "INSERT INTO ever(entry,kind,ts,by,data,state) VALUES(?,?,?,?,?,?)", (e["id"], "old", time.time(), pid, json.dumps(_snap(cfg, e), ensure_ascii=False), ""))
    _q(cfg, "UPDATE entry SET tag=?, tag_txt=?, text=?, ref=?, date=?, upd=? WHERE id=?",
       (new["tag"], new["tag_txt"] or None, new["text"], new["ref"], new["date"], time.time(), e["id"]))
    for f in rmv:
        _q(cfg, "UPDATE efile SET gone=? WHERE fid=?", (time.time(), f["fid"]))
    what = ch + ([t["log"]["rm_n"].format(n=len(rmv))] if rmv else [])
    _log(cfg, e["site"], pid, t["log"]["edited"].format(e=e["id"], w=", ".join(what), by=t["log"]["by"].format(w=_who(cfg, by)) if by else ""), e["id"])
    return what


def edit_entry(cfg, pid, eid, d):
    """«✏️ Edit» → ('ok' | 'same' | 'prop', '') or (None, the reason). A person who cannot change it at once proposes the change."""
    t, e = tx(cfg), _entry(cfg, eid)
    s = site(cfg, e["site"]) if e else None
    if not e or not s or not can_view(cfg, pid, s):
        return None, t["e_noentry"]
    if e["arch"]:
        return None, t["sn"]["e_archived"]
    new = _new_vals(cfg, s, d, e)
    if len(new["text"]) < 3:
        return None, t["e_text"]
    rm = [str(x) for x in (d.get("rm") or []) if TC.FID_RX.match(str(x))][:MAX_FILES]
    if can_edit(cfg, pid, e, s):
        return ("ok" if _apply(cfg, pid, e, new, rm) else "same"), ""
    if not can_offer(cfg, pid, e, s):
        return None, t["sn"]["e_noedit"]
    ch, rm = _diff(cfg, e, new), [f["fid"] for f in efiles(cfg, e["id"]) if f["fid"] in rm]
    if not ch and not rm:
        return None, t["sn"]["e_same"]
    _q(cfg, "INSERT INTO ever(entry,kind,ts,by,data,state) VALUES(?,?,?,?,?,?)", (e["id"], "prop", time.time(), pid, json.dumps(dict(new, rm=rm), ensure_ascii=False), "prop"))
    _log(cfg, s["id"], pid, t["log"]["offered"].format(e=e["id"], w=", ".join(ch + ([t["log"]["rm_ask"].format(n=len(rm))] if rm else []))), e["id"])
    up = (TC.people(cfg).get(pid) or {}).get("reports_to")
    if up and up in TC.people(cfg):
        _notify(cfg, up, t["sn"]["n_offer"].format(n=s["name"], e=e["id"]))
    return "prop", ""


def offer_ok(cfg, pid, vid, ok):
    """A proposed change: accept (the entry changes, the previous version goes to the history) or decline."""
    t = tx(cfg)
    v = _q(cfg, "SELECT * FROM ever WHERE id=? AND kind='prop' AND state='prop'", (_int(vid),), one=True)
    if not v:
        return t["sn"]["e_nooffer"]
    e = _entry(cfg, v["entry"])
    s = site(cfg, e["site"]) if e else None
    if not s or not can_write(cfg, pid, s):
        return t["sn"]["e_offer_who"]
    if ok:
        if e["arch"]:
            return t["sn"]["e_archived"]
        d = json.loads(v["data"] or "{}")
        _apply(cfg, pid, e, {k: str(d.get(k) or "") for k in ("tag", "tag_txt", "text", "ref", "date")}, d.get("rm") or [], v["by"])
    else:
        _log(cfg, s["id"], pid, t["log"]["off_no"].format(e=e["id"], w=_who(cfg, v["by"])), e["id"])
    _q(cfg, "UPDATE ever SET state=? WHERE id=?", ("ok" if ok else "no", v["id"]))
    return ""


def arch_set(cfg, pid, eid, on):
    """«🗄 To the archive» / «↩ Back»: the entry leaves the passport and the print, nothing is erased. A crew leader and above;
    the author — their own entry in the first 24 hours (to the archive only)."""
    t, e = tx(cfg), _entry(cfg, eid)
    s = site(cfg, e["site"]) if e else None
    if not e or not s or not can_view(cfg, pid, s):
        return t["e_noentry"]
    own = on and e["by_pid"] == pid and time.time() - (e["ts"] or 0) < 86400
    if not (can_write(cfg, pid, s) or own):
        return t["sn"]["e_arch_who" if on else "e_unarch_who"]
    if on == bool(e["arch"]):
        return t["sn"]["e_in_arch" if on else "e_not_arch"]
    _q(cfg, "UPDATE entry SET arch=?, arch_by=? WHERE id=?", (time.time() if on else None, pid if on else None, e["id"]))
    _log(cfg, s["id"], pid, t["log"]["archived" if on else "unarch"].format(e=e["id"]), e["id"])
    return ""


def site_arch(cfg, pid, sid, on):
    """0.99.14: a site as a whole to the archive of sites / back — only the manager. Nothing is erased: the passport, the journal and the conversation stay."""
    a, s = tx(cfg)["sa"], site(cfg, sid)
    if not s:
        return tx(cfg)["e_nosite"]
    if (TC.people(cfg).get(pid) or {}).get("role") != "boss":
        return a["e_who"]
    if on == bool(s["arch"]):
        return a["e_in" if on else "e_out"]
    _q(cfg, "UPDATE site SET arch=?, arch_by=? WHERE id=?", (time.time() if on else None, pid if on else None, s["id"]))
    _log(cfg, s["id"], pid, a["l_arch" if on else "l_back"])
    return ""


def _norm(x):
    return re.sub(r"\s+", " ", str(x or "")).strip().lower()


def site_delete(cfg, pid, sid, name):
    """0.99.14: delete a site for good — only the manager, only from the archive, with the name typed. The passport, the photos, the history
    of the entries, the deadlines and the journal of the site are erased. 0.99.40: the conversation of the site goes with it — its messages,
    photos and files are erased too (sites.conv_with_site: false = the conversation stays and goes by the usual keeping time of the chat).
    A line without the content stays in the deletion trace."""
    a, s = tx(cfg)["sa"], site(cfg, sid)
    if not s:
        return tx(cfg)["e_nosite"]
    if (TC.people(cfg).get(pid) or {}).get("role") != "boss":
        return a["e_del_who"]
    if not s["arch"]:
        return a["e_del_arch"]
    if _norm(name) != _norm(s["name"]):
        return a["e_name"]
    E = [r["id"] for r in _q(cfg, "SELECT id FROM entry WHERE site=?", (s["id"],))]
    for eid in E:
        for f in _q(cfg, "SELECT fid FROM efile WHERE entry=?", (eid,)):
            try:
                os.remove(os.path.join(files_dir(cfg), f["fid"]))
            except OSError:
                pass
        _q(cfg, "DELETE FROM efile WHERE entry=?", (eid,))
        _q(cfg, "DELETE FROM ever WHERE entry=?", (eid,))
    for sql in ("DELETE FROM entry WHERE site=?", "DELETE FROM due WHERE site=?", "DELETE FROM slog WHERE site=?", "DELETE FROM site WHERE id=?"):
        _q(cfg, sql, (s["id"],))
    cid = cid_of(s["team"])
    with TC._L:                                              # the trace: who and when, never the name or the text
        con = TC._db(cfg)
        try:
            con.execute("INSERT INTO dellog VALUES(?,?,?,?,?)", (time.time(), pid, cid, len(E), a["why_del"].format(n=s["id"])[:120]))
            if scfg(cfg)["conv_with_site"]:                  # 0.99.40: the conversation of the site goes with the site
                k = TC._drop(cfg, con, [x[0] for x in con.execute("SELECT id FROM msg WHERE conv=?", (cid,)).fetchall()])
                if k:
                    con.execute("INSERT INTO dellog VALUES(?,?,?,?,?)", (time.time(), pid, cid, k, a["why_conv"].format(n=s["id"])[:120]))
        finally:
            con.close()
    return ""


def _grouped(cfg, E, pid, s, P, new=""):
    """0.99.14: the passport in short rows; without a filter and with more than 5 entries — by kind of work, the newest first."""
    row = lambda e: entry_html(cfg, e, pid, s, P, hl=str(e["id"]) == str(new), compact=True)  # noqa: E731
    if len(E) <= 5:
        return "".join(row(e) for e in E)
    labels, by = kind_labels(cfg, s), {}
    for e in E:
        by.setdefault(kind_of(cfg, e, labels), []).append(e)
    return "".join(f'<div class="gh">{escape(k)} · {len(v)}</div>' + "".join(row(e) for e in v) for k, v in by.items())


def journal(cfg, sid, eid=None):
    """The journal of a site (or of one entry), newest first."""
    sql, a = "SELECT * FROM slog WHERE site=?", [_int(sid)]
    if eid is not None:
        sql += " AND entry=?"
        a.append(_int(eid))
    return _q(cfg, sql + " ORDER BY ts DESC LIMIT 300", a)


def entries(cfg, sid, q="", tag="", proposals=True, archived=False):
    sql, a = "SELECT * FROM entry WHERE site=?", [_int(sid)]
    sql += " AND arch IS NOT NULL" if archived else " AND arch IS NULL"   # 0.99.14: the passport archive is apart
    labels = kind_labels(cfg, site(cfg, sid))
    if tag in labels:
        sql += " AND tag=?"
        a.append(tag)
    if not proposals:
        sql += " AND state='ok'"
    rows = _q(cfg, sql + " ORDER BY date DESC, id DESC", a)
    if q:
        ql = q.lower()
        rows = [r for r in rows if ql in (r["text"] + " " + (r["ref"] or "") + " " + kind_of(cfg, r, labels)).lower()]
    for r in rows:
        r["files"] = efiles(cfg, r["id"])
        r["offers"] = len(offers(cfg, r["id"]))
    return rows


def entry_file(cfg, pid, fid):
    if not TC.FID_RX.match(str(fid or "")):
        return None
    f = _q(cfg, "SELECT f.*, e.site FROM efile f JOIN entry e ON e.id=f.entry WHERE f.fid=?", (fid,), one=True)
    if not f or not can_view(cfg, pid, site(cfg, f["site"])):
        return None
    fp = os.path.join(files_dir(cfg), f["fid"])     # the name comes from the base, never from the request: the request only chooses a row
    return (fp, f["mime"]) if os.path.isfile(fp) else None


# ---------------------------------------------------------------- the archive of the conversation
def months(cfg, pid, s):
    if not can_conv(cfg, pid, s):
        return []
    with TC._L:
        con = TC._db(cfg)
        try:
            rows = con.execute("SELECT strftime('%Y-%m', ts, 'unixepoch', 'localtime') AS m, COUNT(*) AS n FROM msg WHERE conv=? AND kind!='sys' GROUP BY m ORDER BY m DESC", (cid_of(s["team"]),)).fetchall()
        finally:
            con.close()
    return [(r["m"], r["n"]) for r in rows]


def archive(cfg, pid, s, month="", q=""):
    """The messages of the site's conversation of a month or by a search: [{id, t, who, role, text, sys, att}] — only for a
    person who sees the conversation. Sealed private messages are never here: a site's conversation is a work one."""
    P = TC.people(cfg)
    if not can_conv(cfg, pid, s, P):
        return []
    sql, a = "SELECT id, uid, ts, text, kind FROM msg WHERE conv=? AND kind!='e2e'", [cid_of(s["team"])]
    if re.match(r"^\d{4}-\d{2}$", month or ""):
        sql += " AND strftime('%Y-%m', ts, 'unixepoch', 'localtime')=?"
        a.append(month)
    with TC._L:
        con = TC._db(cfg)
        try:
            rows = [dict(r) for r in con.execute(sql + " ORDER BY id", a)]
            if q:
                ql = q.lower()
                rows = [r for r in rows if ql in (r["text"] or "").lower()]
            rows = rows[-400:]
            att = {}
            if rows:
                marks = TC._ins(len(rows))
                for x in con.execute(f"SELECT fid, msg, name, mime FROM att WHERE msg IN ({marks})", [r["id"] for r in rows]):   # nosec B608 — only «?» marks
                    att.setdefault(x["msg"], []).append(dict(x))
        finally:
            con.close()
    return [{"id": r["id"], "t": datetime.datetime.fromtimestamp(r["ts"]).strftime("%d.%m.%Y %H:%M"), "who": TC.first_name(P.get(r["uid"]) or C.people(cfg).get(r["uid"]), r["uid"]),
             "role": TC.role_label(cfg, P[r["uid"]]) if r["uid"] in P else "", "text": r["text"] or "", "sys": r["kind"] == "sys", "att": att.get(r["id"], [])} for r in rows]


# ---------------------------------------------------------------- the pages
CSS = """.lk{color:var(--acc);text-decoration:none;font-weight:600}.st{display:inline-block;border-radius:999px;padding:2px 10px;font-size:13px;font-weight:700;background:#dbeafe;color:#1e40af}
.st.warranty{background:#fef3c7;color:#92400e}.st.final{background:#e5e7eb;color:#374151}.fm input,.fm select,.fm textarea{font-family:inherit;font-size:16px;padding:8px;border:1px solid var(--line);border-radius:8px;background:var(--card);color:var(--ink);width:100%;margin-top:6px;box-sizing:border-box}
.fm textarea{min-height:70px}.two{display:flex;gap:8px}.two>*{flex:1}.sm{font-size:13px;padding:6px 10px;border-radius:8px;border:1px solid var(--line);background:var(--card);color:var(--ink);margin:4px 4px 0 0}
.je{border-left:4px solid var(--acc)}.je.prop{border-left-color:#e0b422}.je img{max-width:100%;max-height:260px;border-radius:8px;margin:6px 6px 0 0}.tg{display:inline-block;border-radius:6px;background:#ede9fe;color:#5b21b6;font-size:12px;font-weight:700;padding:0 7px}
.am{border-top:1px solid var(--line);padding:6px 0}.am .w{font-size:12px;font-weight:700;color:var(--acc)}.am img{max-width:100%;max-height:220px;border-radius:8px;display:block;margin-top:4px}.am .x{white-space:pre-wrap}
.chips a{display:inline-block;margin:3px 4px 0 0;padding:4px 10px;border:1px solid var(--line);border-radius:999px;text-decoration:none;color:var(--ink);font-size:14px}.chips a.on{background:var(--ink);color:#fff}
.nav{display:flex;gap:10px;flex-wrap:wrap}
.du{display:flex;gap:8px;align-items:baseline;flex-wrap:wrap;border-top:1px solid var(--line);padding:6px 0}.du:first-child{border-top:0}.du .k{font-weight:700;border-radius:6px;padding:0 7px;font-size:13px;background:#dcfce7;color:#166534}
.du .k.soon{background:#fef3c7;color:#92400e}.du .k.late{background:#fee2e2;color:#991b1b}.cmp{display:flex;gap:8px;align-items:flex-start}.cmp>div{flex:1;min-width:0}.cmp img{max-width:100%;border-radius:8px;margin-top:6px;display:block}
.je.hl{outline:3px solid #8B5CF6;outline-offset:2px}.je.arch{border-left-color:#717171;opacity:.85}.card.ok{border-left:4px solid #4A9928}.warn{color:var(--wrn,#b45309)}a.sm{display:inline-block;text-decoration:none}
.lg{font-size:13px;border-top:1px solid var(--line);padding:4px 0}.lg:first-child{border-top:0}.rmw{display:flex;flex-wrap:wrap;gap:8px;margin-top:6px}.rmp{display:flex;flex-direction:column;gap:4px;font-size:13px;max-width:140px}.rmp img{max-width:140px;max-height:110px;border-radius:8px}.rmp input{width:auto;margin:0}
.cj{padding-top:8px;padding-bottom:8px}.cj>summary{cursor:pointer;list-style:none}.cj>summary::-webkit-details-marker{display:none}.gh{margin:14px 0 2px;font-size:13px;font-weight:700;color:var(--mut);text-transform:uppercase}.okc{color:var(--ok);font-weight:600}
.og{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:9px;margin:10px 0 14px}.ot{display:block;border:2px solid var(--line);background:var(--card);border-radius:12px;padding:11px 12px;text-decoration:none;color:var(--ink);cursor:pointer;list-style:none}
.ot b{display:block;font-size:16px}.ot span{font-size:13px;color:var(--mut)}.ot:hover{border-color:#4A9928}summary.ot::-webkit-details-marker{display:none}summary.ot{margin:0}.oeq{align-items:stretch}.oeq .ot{min-height:96px;box-sizing:border-box}.oeq>details:not([open])>summary.ot{height:100%}.oeq>details[open]{grid-column:1/-1}.ok2{font-size:12px;color:var(--mut);text-transform:uppercase;letter-spacing:.04em}.on2{font-size:18px;font-weight:600;margin:3px 0 5px}
.ob2 .oh{border-left:5px solid #1A365D;border-radius:14px}.ob2 details:not(.cj):not(.card)>summary{display:block;list-style:none;border:2px solid var(--line);background:var(--card);border-radius:12px;padding:11px 12px;margin:0 0 9px;color:var(--ink);font-weight:600;font-size:16px;cursor:pointer}
.ob2 details:not(.cj):not(.card)>summary::-webkit-details-marker{display:none}.ob2 details:not(.cj):not(.card)[open]>summary{border-color:#4A9928}.ob2 h2{margin-top:24px}.ob2 [id]{scroll-margin-top:130px}
@media print{header,.np,#msg{display:none!important}body{background:#fff;color:#000}.card{break-inside:avoid;border-color:#ccc}}"""

JS = """(function(){var K=%s,T=%s;document.querySelectorAll('[data-open]').forEach(function(a){a.addEventListener('click',function(){var d=document.getElementById(a.getAttribute('data-open'));if(d&&d.tagName==='DETAILS')d.open=true})});function post(d){return fetch('/m/site/api',{method:'POST',headers:{'Content-Type':'application/json','X-Floktron-Key':K},body:JSON.stringify(d)}).then(function(r){return r.json()})}
var mt=0;function msg(s){var m=document.getElementById('msg');m.textContent=s;m.style.display='flex';clearTimeout(mt);mt=setTimeout(function(){m.style.display='none'},3000)}
function form(f){var d={};f.querySelectorAll('[name]').forEach(function(i){if(i.type!=='file')d[i.name]=i.value});return d}
document.querySelectorAll('[data-op]').forEach(function(b){b.onclick=function(){var d=JSON.parse(b.getAttribute('data-op'));function go(){
if(b.hasAttribute('data-form'))Object.assign(d,form(document.getElementById(b.getAttribute('data-form'))));if(b.hasAttribute('data-sure')&&!confirm(b.getAttribute('data-sure')))return;
post(d).then(function(r){if(r.ok){msg(r.msg||T.ok);setTimeout(function(){if(r.go)location.href=r.go;else location.reload()},600)}else msg(r.err||T.fail)}).catch(function(){msg(T.offline)})}
if(b.hasAttribute('data-ask'))fkAsk(b.getAttribute('data-ask'),'',function(v){d.why=v;go()});else go()}});
var gp=document.getElementById('gps');if(gp)gp.onclick=function(){if(!navigator.geolocation){msg(T.no_geo);return}msg(T.taking);navigator.geolocation.getCurrentPosition(function(p){var f=document.getElementById('jf');
f.querySelector('[name=lat]').value=p.coords.latitude.toFixed(6);f.querySelector('[name=lon]').value=p.coords.longitude.toFixed(6);f.querySelector('[name=acc]').value=Math.round(p.coords.accuracy);
document.getElementById('gpt').textContent=T.point.replace('{lat}',p.coords.latitude.toFixed(6)).replace('{lon}',p.coords.longitude.toFixed(6)).replace('{a}',Math.round(p.coords.accuracy));msg(T.got)},function(){msg(T.geo_no)},{enableHighAccuracy:true,timeout:20000,maximumAge:0})};
function shrink(fi){return new Promise(function(ok){if(!/^image\\//.test(fi.type)){ok(fi);return}var img=new Image();img.onerror=function(){ok(fi)};img.onload=function(){var k=Math.min(1,2000/Math.max(img.width,img.height)),cv=document.createElement('canvas');cv.width=img.width*k;cv.height=img.height*k;cv.getContext('2d').drawImage(img,0,0,cv.width,cv.height);cv.toBlob(function(b){ok(b||fi)},'image/jpeg',.85)};img.src=URL.createObjectURL(fi)})}
var jf=document.getElementById('jf');if(jf)jf.onsubmit=function(e){e.preventDefault();var d=form(jf);d.op='add';d.sid=+jf.getAttribute('data-sid');msg(T.saving);
post(d).then(function(r){if(!r.ok){msg(r.err||T.fail);return}var fs=Array.prototype.slice.call(jf.querySelector('input[type=file]').files||[]).slice(0,10);
up(r.id,fs).then(function(){location.href='/m/site/o?id='+d.sid+'&new='+r.id+'&want='+fs.length+'#saved'})}).catch(function(){msg(T.offline)})};
function up(id,fs){var n=0,ch=Promise.resolve();fs.forEach(function(fi){ch=ch.then(function(){return shrink(fi)}).then(function(b){return fetch('/m/site/up?e='+id+'&n='+encodeURIComponent(fi.name||'photo'),{method:'POST',headers:{'X-Floktron-Key':K,'Content-Type':'application/octet-stream'},body:b})}).then(function(x){if(x.ok)n++}).catch(function(){})});return ch.then(function(){return n})}
var ef=document.getElementById('ef');if(ef)ef.onsubmit=function(e){e.preventDefault();var d=form(ef);d.op='edit';d.id=+ef.getAttribute('data-id');d.rm=Array.prototype.map.call(ef.querySelectorAll('.rmf:checked'),function(x){return x.value});msg(T.saving);
post(d).then(function(r){if(!r.ok){msg(r.err||T.fail);return}var fi=ef.querySelector('input[type=file]'),fs=Array.prototype.slice.call((fi&&fi.files)||[]).slice(0,10);
up(d.id,fs).then(function(n){location.href=r.go+(fs.length?'&want='+fs.length+'&got='+n:'')+'#saved'})}).catch(function(){msg(T.offline)})};
var ks=document.getElementById('kind'),kt=document.getElementById('kindt');if(ks&&kt)ks.onchange=function(){var o=ks.value==='other';kt.hidden=!o;if(o)kt.focus();else kt.value=''};
var nk=document.getElementById('nk'),nv=document.getElementById('nv');if(nk&&nv)nk.onchange=function(){nv.hidden=nk.value!=='vehicle'};
var dk=document.getElementById('duek'),dt=document.getElementById('duet');if(dk&&dt)dk.onchange=function(){var o=dk.value==='other';dt.hidden=!o;if(o)dt.focus();else dt.value=''};
var pr=document.getElementById('prt');if(pr)pr.onclick=function(){window.print()}})();"""


def _op(d):
    return escape(json.dumps(d, ensure_ascii=False), True)


def _map(cfg, lat, lon):
    u = scfg(cfg)["map_url"]
    try:
        return u.format(lat=f"{lat:.6f}", lon=f"{lon:.6f}") if u else ""
    except (KeyError, IndexError, ValueError):
        return ""


def entry_html(cfg, e, pid, s, P, printing=False, hl=False, compact=False):
    t = tx(cfg)
    n = t["sn"]
    fs = "".join((f'<a href="/m/site/f/{f["fid"]}"><img src="/m/site/f/{f["fid"]}" alt="{t["photo"]}"></a>' if f["mime"].startswith("image/")
                  else f'<a class="lk" href="/m/site/f/{f["fid"]}">📄 {escape(f["name"])}</a> ') for f in e["files"])
    pt = ""
    if e["lat"] is not None:
        link = _map(cfg, e["lat"], e["lon"])
        pt = (f'<div>📍 {e["lat"]:.6f}, {e["lon"]:.6f}' + (t["acc"].format(a=f'{e["acc"]:g}') if e["acc"] else "")
              + (f' · <a class="lk np" href="{escape(link, True)}" rel="noopener noreferrer" target="_blank">{t["map"]}</a>' if link and not printing else "") + '</div>')
    who = TC.tx(cfg)["roles"].get(e["by_role"], "") + (escape(t["crew"].format(t=e["by_team"])) if e["by_team"] else "")
    if scfg(cfg)["names"]:
        bu = C.people(cfg).get(e["by_pid"]) or {}
        who = escape((C.full_name(bu) if C.sees_book(C.person(cfg, pid)) else bu.get("name")) or "") + " · " + who   # 1.1.5: both names only to the manager/accountant
    act = ""
    if not printing:
        if e["state"] == "prop" and can_write(cfg, pid, s, P) and not e["arch"]:
            act += (f'<button class="sm np" data-op="{_op({"op": "confirm", "id": e["id"], "ok": 1})}">{t["ok_btn"]}</button>'
                    f'<button class="sm np" data-op="{_op({"op": "confirm", "id": e["id"], "ok": 0})}">{t["no_btn"]}</button>')
        if e["arch"]:                                      # 0.99.14: in the archive — back, or (the manager) delete for good
            if can_write(cfg, pid, s, P):
                act += f'<button class="sm np" data-op="{_op({"op": "arch", "id": e["id"], "on": 0})}">{n["unarch"]}</button>'
            if (P.get(pid) or {}).get("role") == "boss":
                act += (f'<button class="sm np" data-op="{_op({"op": "del", "id": e["id"]})}" data-sure="{escape(n["del_forever_q"].format(n=e["id"]), True)}">'
                        f'{n["del_forever"]}</button>')
        else:
            if can_edit(cfg, pid, e, s, P):
                act += f'<a class="sm np" href="/m/site/e?id={e["id"]}&edit=1">{n["edit"]}</a>'
            elif can_offer(cfg, pid, e, s, P):
                act += f'<a class="sm np" href="/m/site/e?id={e["id"]}&edit=1">{n["offer"]}</a>'
            if can_write(cfg, pid, s, P) or (e["by_pid"] == pid and time.time() - e["ts"] < 86400):
                act += (f'<button class="sm np" data-op="{_op({"op": "arch", "id": e["id"], "on": 1})}" data-sure="{escape(n["arch_q"].format(n=e["id"]), True)}">'
                        f'{n["arch_btn"]}</button>')
            a = t["sa"]                                   # 0.99.14: the manager deletes for good at once; anyone who sees the passport copies
            if (P.get(pid) or {}).get("role") == "boss":
                act += (f'<button class="sm np" data-op="{_op({"op": "del", "id": e["id"]})}" data-sure="{escape(a["del_q"].format(n=e["id"]), True)}">'
                        f'{n["del_forever"]}</button>')
            act += f'<a class="sm np" href="/m/site/o?id={s["id"]}&copy={e["id"]}#jf">{a["copy"]}</a>'
    num = n["num"].format(n=e["id"])
    num = num if printing else f'<a class="lk" href="/m/site/e?id={e["id"]}">{num}</a>'
    marks = ((t["proposed"] if e["state"] == "prop" else "") + (n["m_edited"].format(d=_dt(e["upd"])) if e["upd"] else "")
             + (n["m_offer"] if e.get("offers") and not printing else "") + (n["m_arch"].format(d=_dt(e["arch"])) if e["arch"] else ""))
    cls = "card je" + (" prop" if e["state"] == "prop" else "") + (" arch" if e["arch"] else "") + (" hl" if hl else "")
    tg = f'<span class="tg">{escape(kind_of(cfg, e, kind_labels(cfg, s)))}</span>'
    mk = f' <span class="muted">{escape(marks)}</span>' if marks else ""
    body = (f'<div style="white-space:pre-wrap;margin-top:4px">{escape(e["text"])}</div>' + (f'<div>📏 {escape(e["ref"])}</div>' if e["ref"] else "") + pt + fs
            + f'<div class="muted">{who}</div>{act}')
    if compact and not printing:                           # 0.99.14: a short row — a tap opens it
        first = (e["text"] or "").strip().split("\n")[0]
        k = len(e["files"])
        return (f'<details class="{cls} cj" id="e{e["id"]}"{" open" if hl else ""}><summary>{tg} {n["num"].format(n=e["id"])} · <b>{_dm(e["date"])}</b> · '
                f'{escape(first[:70] + ("…" if len(first) > 70 else ""))}' + (f' · 📷 {k}' if k else "") + mk + '</summary>'
                f'<div style="margin-top:4px"><a class="lk" href="/m/site/e?id={e["id"]}">{t["sa"]["open"].format(n=e["id"])}</a></div>{body}</details>')
    return f'<div class="{cls}" id="e{e["id"]}">{tg} {num} · <b>{_dm(e["date"])}</b>{mk}{body}</div>'


def saved_html(cfg, s, new, want):
    """0.99.14: after «Save to the passport» — what is written, how many photos arrived and where it is kept."""
    n = tx(cfg)["sn"]
    e = _entry(cfg, new) if str(new).isdigit() else None
    if not e or e["site"] != s["id"] or e["arch"]:
        return ""
    k, w = len(efiles(cfg, e["id"])), int(want) if str(want).isdigit() else 0
    head = n["saved_ok" if e["state"] == "ok" else "saved_prop"].format(n=e["id"], d=_dm(e["date"]), k=kind_of(cfg, e, kind_labels(cfg, s)), f=k)
    link = f'<a class="lk" href="/m/site/e?id={e["id"]}">{n["num"].format(n=e["id"])}</a>'
    return (f'<div class="card ok" id="saved"><b>{escape(head)}</b>' + (f'<div class="warn">{escape(n["saved_warn"].format(n=k, w=w))}</div>' if w > k else "")
            + f'<div class="muted">{escape(n["saved_where"]).replace("{s}", escape(title_of(s))).replace("{l}", link)}</div></div>')


def _journal_html(cfg, R):
    return "".join(f'<div class="lg"><span class="muted">{_dt(r["ts"])}</span> · <b>{escape(_who(cfg, r["by"]))}</b> · {escape(r["what"])}</div>' for r in R)


def _arch_block(cfg, pid, s, P):
    A = entries(cfg, s["id"], archived=True)
    if not A:
        return ""
    n = tx(cfg)["sn"]
    return (f'<details class="np"><summary>{n["arch_h"].format(n=len(A))}</summary><div class="muted">{n["arch_note"]}</div>'
            + "".join(entry_html(cfg, e, pid, s, P, compact=True) for e in A) + '</details>')


def _journal_block(cfg, pid, s, P):
    if not can_conv(cfg, pid, s, P):
        return ""
    n, R = tx(cfg)["sn"], journal(cfg, s["id"])
    h = _journal_html(cfg, R[:10]) + (f'<details><summary class="muted">{tx(cfg)["sa"]["log_more"].format(n=len(R) - 10)}</summary>{_journal_html(cfg, R[10:])}</details>'
                                      if len(R) > 10 else "")                       # 0.99.14: the last 10, the rest folded
    return (f'<details class="np"><summary>{n["log_h"].format(n=len(R))}</summary><div class="card">' + (h or f'<span class="muted">{n["log_empty"]}</span>')
            + f'</div><div class="muted">{n["log_note"]}</div></details>')


def _ver_html(cfg, s, v):
    t = tx(cfg)
    d = json.loads(v["data"] or "{}")
    ph = "".join((f'<a href="/m/site/f/{f["fid"]}"><img src="/m/site/f/{f["fid"]}" alt="{t["photo"]}"></a>' if str(f.get("mime") or "").startswith("image/")
                  else f'<a class="lk" href="/m/site/f/{f["fid"]}">📄 {escape(str(f.get("name") or ""))}</a> ') for f in d.get("files") or [] if TC.FID_RX.match(str(f.get("fid") or "")))
    return (f'<div class="card je arch"><div class="muted">{escape(t["sn"]["hist_was"].format(d=_dt(v["ts"]), w=_who(cfg, v["by"])))}</div>'
            f'<span class="tg">{escape(kind_of(cfg, d, kind_labels(cfg, s)))}</span> <b>{_dm(d.get("date") or "")}</b>'
            f'<div style="white-space:pre-wrap;margin-top:4px">{escape(str(d.get("text") or ""))}</div>' + (f'<div>📏 {escape(str(d["ref"]))}</div>' if d.get("ref") else "") + ph + '</div>')


def page_entry(cfg, u, s, e, done="", want="", got="", edit=False):
    """0.99.14: one passport entry by its own link — edit or propose a change, the changes waiting, the history, its journal."""
    t, pid, P = tx(cfg), u["id"], TC.people(cfg)
    n = t["sn"]
    e = dict(e)
    e["files"], OF = efiles(cfg, e["id"]), offers(cfg, e["id"])
    e["offers"] = len(OF)
    me, veh = can_edit(cfg, pid, e, s, P), is_veh(s)
    w, g = (int(x) if str(x).isdigit() else 0 for x in (want, got))
    msg = {"ok": n["done_ok"], "prop": n["done_pred"], "same": n["done_files"].format(n=g) if g else n["done_same"]}.get(done, "")
    top = (f'<div class="card ok" id="saved"><b>{escape(msg)}</b>' + (f'<div class="warn">{escape(n["done_warn"].format(n=g, w=w))}</div>' if w > g else "") + '</div>') if msg else ""
    ar = (f'<div class="card" style="border-left:4px solid #717171">{escape(n["e_arch"].format(d=_dt(e["arch"]), w=_who(cfg, e["arch_by"])))}</div>' if e["arch"] else "")
    form = ""
    if not e["arch"] and (me or can_offer(cfg, pid, e, s, P)):
        ph = "".join((f'<label class="rmp"><img src="/m/site/f/{f["fid"]}" alt="{t["photo"]}">' if f["mime"].startswith("image/") else f'<label class="rmp"><span>📄 {escape(f["name"])}</span>')
                     + f'<span><input type="checkbox" class="rmf" value="{f["fid"]}"> {n["rm"]}</span></label>' for f in e["files"])
        form = (f'<details class="np"{" open" if edit else ""}><summary>{n["e_edit_h" if me else "e_offer_h"]}</summary>'
                f'<form class="card fm" id="ef" data-id="{e["id"]}">' + kind_select(cfg, s, e["tag"], e["tag_txt"] or "")
                + f'<textarea name="text" maxlength="1500">{escape(e["text"] or "")}</textarea>'
                f'<input name="ref" maxlength="300" value="{escape(e["ref"] or "", True)}" placeholder="{escape(t["v_ref" if veh else "ref"], True)}">'
                f'<input name="date" type="date" value="{escape(e["date"] or "", True)}">'
                + (f'<div class="muted" style="margin-top:6px">{n["e_rm"]}</div><div class="rmw">{ph}</div>' if ph else "")
                + (f'<div class="muted" style="margin-top:6px">{n["e_add"]}</div><input type="file" accept="image/*,application/pdf" multiple>' if me else "")
                + f'<div class="row"><button class="b y" type="submit">{n["e_save" if me else "e_offer_save"]}</button></div>'
                + f'<div class="muted">{n["e_note" if me else "e_offer_note"]}</div></form></details>')
    offs = ""
    for v in OF:
        if not (can_write(cfg, pid, s, P) or v["by"] == pid):
            continue
        d = json.loads(v["data"] or "{}")
        nv = {k: str(d.get(k) or "") for k in ("tag", "tag_txt", "text", "ref", "date")}
        lines = ""
        for f in _diff(cfg, e, nv):
            val = (kind_of(cfg, nv, kind_labels(cfg, s)) if f == n["f_kind"] else _dm(nv["date"]) if f == n["f_date"] else nv["text"] if f == n["f_text"] else nv["ref"])
            lines += f'<div><span class="muted">{escape(f)} → </span><span style="white-space:pre-wrap">{escape(val or "—")}</span></div>'
        if d.get("rm"):
            lines += f'<div><span class="muted">{n["offer_rm"]}</span>{len(d["rm"])}</div>'
        btn = (f'<button class="sm np" data-op="{_op({"op": "offer", "id": v["id"], "ok": 1})}">{n["offer_ok"]}</button>'
               f'<button class="sm np" data-op="{_op({"op": "offer", "id": v["id"], "ok": 0})}">{n["offer_no"]}</button>'
               if can_write(cfg, pid, s, P) else f'<div class="muted">{n["offer_wait"]}</div>')
        offs += f'<div class="card je prop"><b>{escape(n["offer_from"].format(w=_who(cfg, v["by"])))}</b> <span class="muted">{_dt(v["ts"])}</span>{lines}{btn}</div>'
    offs = (f'<h2>{n["offers_h"]}</h2>' + offs) if offs else ""
    H = _q(cfg, "SELECT * FROM ever WHERE entry=? AND kind='old' ORDER BY ts DESC", (e["id"],))
    hist = (f'<h2>{n["hist_h"]}</h2><div class="muted">{n["hist_note"]}</div>' + "".join(_ver_html(cfg, s, v) for v in H)) if H else ""
    lg = ""
    if can_conv(cfg, pid, s, P):
        lg = f'<h2>{n["elog_h"]}</h2><div class="card">' + (_journal_html(cfg, journal(cfg, s["id"], e["id"])) or f'<span class="muted">{n["log_empty"]}</span>') + '</div>'
    return (f'<div class="nav np"><a class="lk" href="/m/site/o?id={s["id"]}">← {escape(title_of(s))}</a></div>' + top
            + f'<h2>{escape(n["e_h"].format(n=e["id"], s=title_of(s)))}</h2>' + ar + entry_html(cfg, e, pid, s, P) + form + offs + hist + lg)

def stage_info(cfg, s, short=False):
    t, (war, gone), m = tx(cfg), dates(cfg, s), scfg(cfg)["keep_months"]
    if is_veh(s):
        if s["stage"] != "final":
            return t["v_build_s"] if short else t["v_build"]
        if s["purged"]:
            return t["s_gone_s"] if short else t["v_gone"].format(m=m)
        return t["s_fin_s"].format(p=_dm(gone)) if short else t["v_fin"].format(d=_dm(s["final"]), p=_dm(gone))
    if s["stage"] == "build":
        return t["s_build_s"] if short else t["s_build"]
    if s["stage"] == "warranty":
        return t["s_war_s"].format(g=_dm(war)) if short else t["s_war"].format(d=_dm(s["handed"]), g=_dm(war))
    if s["purged"]:
        return t["s_gone_s"] if short else t["s_gone"].format(m=m)
    return t["s_fin_s"].format(p=_dm(gone)) if short else t["s_fin"].format(d=_dm(s["final"]), p=_dm(gone))


def page_list(cfg, u, add=False):
    t, pid, P = tx(cfg), u["id"], TC.people(cfg)
    all_ = sites(cfg)
    mine = [s for s in all_ if can_view(cfg, pid, s, P)]
    rows = "".join(
        f'<a class="card" href="/m/site/o?id={s["id"]}" style="display:block;text-decoration:none;color:var(--ink);margin:0;border-radius:14px">'
        f'<div class="ok2">{ico(s)} {t["w_veh" if is_veh(s) else "w_site"]} · <span class="st {s["stage"]}">{stage_name(cfg, s)}</span></div>'
        f'<div class="on2">{escape(title_of(s))}</div><div class="muted">{escape(stage_info(cfg, s, True))} · {t["in_pass"].format(n=len(entries(cfg, s["id"])))}'
        + (f' · {t["due_n"].format(n=len(dues(cfg, s["id"])))}' if is_veh(s) else "") + '</div></a>'
        for s in mine)
    new = ""
    if can_manage(cfg, pid, P):
        teams = sorted({t for x in P.values() for t in TC.teams_of(x)} - {r["team"] for r in _q(cfg, "SELECT team FROM site")})
        new = (f'<details class="np" id="add"{" open" if add else ""}><summary>{t["new"]}</summary><div class="card fm" id="nf">'
               f'<select name="kind" id="nk"><option value="">{t["obj_site"]}</option><option value="vehicle">{t["obj_veh"]}</option></select>'
               f'<input name="name" maxlength="80" placeholder="{escape(t["name"], True)}">'
               f'<div class="two" id="nv" hidden><input name="plate" maxlength="20" placeholder="{escape(t["plate"], True)}"><input name="model" maxlength="60" placeholder="{escape(t["model"], True)}"></div>'
               f'<select name="team"><option value="">{t["team_same"]}</option>' + "".join(f'<option>{escape(x)}</option>' for x in teams) + '</select>'
               f'<button class="sm" data-op="{_op({"op": "create"})}" data-form="nf">{t["add"]}</button><div class="muted">{t["new_note"]}</div></div></details>')
        import team as TM
        if u.get("manager") and TM.phone_on(cfg):          # 0.99.90: a site is made as a node in «Team» — people, conversation and passport at once
            new = ('<div class="og np oeq" style="grid-template-columns:1fr 1fr">'
                   f'<a class="ot" href="/m/team?new=site"><b>{t["t_new"]}</b><span>{t["t_new_s"]}</span></a>'
                   f'<details id="add"{" open" if add else ""}><summary class="ot"><b>{t["t_veh"]}</b><span>{t["t_veh_s"]}</span></summary>'
                   f'<div class="card fm" id="nf" style="margin-top:9px"><input type="hidden" name="kind" value="vehicle"><input name="name" maxlength="80" placeholder="{escape(t["name"], True)}">'
                   f'<input name="plate" maxlength="20" placeholder="{escape(t["plate"], True)}"><input name="model" maxlength="60" placeholder="{escape(t["model"], True)}">'
                   f'<button class="sm" data-op="{_op({"op": "create"})}" data-form="nf">{t["add"]}</button></div></details></div>')
    ar = ""
    if (P.get(pid) or {}).get("role") == "boss":                # 0.99.14: the archive of sites — at the bottom, folded
        a, A = t["sa"], sites(cfg, archived=True)
        if A:
            ar = (f'<details class="np" style="margin-top:10px"><summary>{a["list_h"].format(n=len(A))}</summary>' + "".join(
                f'<a class="card" href="/m/site/o?id={x["id"]}" style="display:block;text-decoration:none;color:var(--ink);opacity:.8"><b>{ico(x)} {escape(title_of(x))}</b>'
                f'<div class="muted">{a["list_row"].format(d=_dt(x["arch"]), n=len(entries(cfg, x["id"])))}</div></a>' for x in A)
                + f'<div class="muted">{a["list_note"]}</div></details>')
    return (f'<div class="nav np">' + ("" if TC.is_guest(P[pid]) else f'<a class="lk" href="/m">{t["back"]}</a>') + f'<a class="lk" href="/m/chat">{t["chat"]}</a></div><h2>{t["card"]}</h2>'
            + new + (f'<div class="og" style="grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:12px">{rows}</div>' if rows else f'<div class="card muted">{t["none"]}</div>') + ar + f'<div class="muted" style="margin-top:10px">{t["foot"].format(m=scfg(cfg)["keep_months"])}</div>')


def page_site(cfg, u, s, q="", tag="", new="", want="", copy=""):
    t, pid, P = tx(cfg), u["id"], TC.people(cfg)
    today = datetime.date.today().isoformat()
    E, every = entries(cfg, s["id"], q, tag), entries(cfg, s["id"])
    base = f'/m/site/o?id={s["id"]}'
    veh = is_veh(s)
    labels = kind_labels(cfg, s)
    used = {e["tag"] if e["tag"] in labels else "other" for e in every}
    chips = (f'<div class="chips np"><a href="{base}" class="{"" if tag else "on"}">{t["all"]}</a>'
             + "".join(f'<a href="{base}&tag={k}" class="{"on" if tag == k else ""}">{escape(v)}</a>' for k, v in labels.items() if k in used) + '</div>')
    a = t["sa"]
    cp = _entry(cfg, copy) if str(copy or "").isdigit() else None             # 0.99.14: «⧉ Copy» — the form filled with the entry
    cp = cp if cp and cp["site"] == s["id"] else None
    form = (f'<details class="np" id="pnew"{" open" if cp else ""}><summary>{t["v_spot" if veh else "spot"]}{"" if can_write(cfg, pid, s, P) else t["propose"]}</summary>'
            f'<form class="card fm" id="jf" data-sid="{s["id"]}">'
            + (f'<div class="okc">{escape(a["copy_note"].format(n=cp["id"]))}</div>' if cp else "")
            + (kind_select(cfg, s, cp["tag"], cp["tag_txt"] or "") if cp else kind_select(cfg, s)) +
            f'<textarea name="text" maxlength="1500" placeholder="{escape(t["v_what" if veh else "what"], True)}">{escape(cp["text"] or "") if cp else ""}</textarea>'
            f'<input name="ref" maxlength="300" value="{escape((cp["ref"] or "") if cp else "", True)}" placeholder="{escape(t["v_ref" if veh else "ref"], True)}">'
            + (f'<input name="date" type="date" value="{today}">' if veh else
               '<input type="hidden" name="lat"><input type="hidden" name="lon"><input type="hidden" name="acc">'
               f'<div class="two"><button type="button" class="sm" id="gps">{t["gps"]}</button><input name="date" type="date" value="{today}"></div>'
               f'<div class="muted" id="gpt">{t["gps_note"]}</div>')
            + '<input type="file" accept="image/*,application/pdf" multiple>'
            f'<div class="row"><button class="b y" type="submit">{t["save"]}</button></div></form></details>')
    stage = ""
    if can_manage(cfg, pid, P):
        stage = (f'<details class="np"><summary>{t["v_stage" if veh else "stage"]}</summary><div class="card fm" id="sf"><select name="stage">'
                 + "".join(f'<option value="{k}"{" selected" if s["stage"] == k else ""}>{stage_name(cfg, s, k)}</option>' for k in (V_STAGES if veh else STAGES)) + '</select>'
                 + (f'<input name="date" type="date" value="{today}">' if veh else
                    f'<div class="two"><input name="date" type="date" value="{today}"><input name="war" inputmode="numeric" maxlength="3" placeholder="{escape(t["war_m"], True)}"></div>')
                 + f'<button class="sm" data-op="{_op({"op": "stage", "sid": s["id"]})}" data-form="sf">{t["v_stage_save" if veh else "stage_save"]}</button>'
                 f'<div class="muted">{t["v_stage_note" if veh else "stage_note"].format(m=scfg(cfg)["keep_months"])}</div></div></details>')
    due = due_block(cfg, pid, s, P) if veh else ""
    boss, sa = (P.get(pid) or {}).get("role") == "boss", ""                  # 0.99.14: a site as a whole
    if s["arch"]:
        sa = (f'<div class="card" style="border-left:4px solid #717171">{escape(a["s_in_arch"].format(d=_dt(s["arch"]), w=_who(cfg, s["arch_by"])))}'
              + (f'<div><button class="sm np" data-op="{_op({"op": "sarch", "sid": s["id"], "on": 0})}">{a["s_back"]}</button></div>'
                 f'<details class="np"><summary>{a["s_del_h"]}</summary><div class="card fm" id="sdf"><div class="muted">{a["s_del_note" if scfg(cfg)["conv_with_site"] else "s_del_note_keep"]}</div>'
                 f'<input name="name" maxlength="80" autocomplete="off" placeholder="{escape(a["s_del_ph"].format(n=s["name"]), True)}">'
                 f'<button class="sm" data-op="{_op({"op": "sdel", "sid": s["id"]})}" data-form="sdf" data-sure="{escape(a["s_del_q"].format(n=s["name"]), True)}">{t["sn"]["del_forever"]}</button>'
                 '</div></details>' if boss else "") + '</div>')
    elif boss:
        sa = (f'<details class="np"><summary>{a["s_arch_h"]}</summary><div class="card"><div class="muted">{a["s_arch_note"]}</div>'
              f'<button class="sm" data-op="{_op({"op": "sarch", "sid": s["id"], "on": 1})}" data-sure="{escape(a["s_arch_q"].format(n=s["name"]), True)}">{a["s_arch_go"]}</button></div></details>')
    arch = ""
    if veh and can_manage(cfg, pid, P):
        due += guest_block(cfg, pid, s, P)
    if not s["purged"] and can_conv(cfg, pid, s, P):
        arch = (f'<h2 class="np">{t["arch"]}</h2><div class="card np"><form method="get" action="/m/site/a" class="fm"><input type="hidden" name="id" value="{s["id"]}">'
                f'<input name="q" maxlength="80" placeholder="{escape(t["search_a"], True)}"></form><div class="chips">'
                + "".join(f'<a href="/m/site/a?id={s["id"]}&m={m}">{m[5:7]}.{m[:4]} · {n}</a>' for m, n in months(cfg, pid, s)) + '</div>'
                + (f'<div style="margin-top:6px"><a class="lk" href="/m/chat/c?id={cid_of(s["team"])}">{t["open_conv"]}</a></div>' if TC.conv(cfg, cid_of(s["team"])) else "") + '</div>')
    tl = lambda href, k, sub, x="": f'<a class="ot" href="{href}"{x}><b>{k}</b><span>{sub}</span></a>'   # 0.99.90: the page in tiles
    conv = not s["purged"] and can_conv(cfg, pid, s, P) and TC.conv(cfg, cid_of(s["team"]))
    tiles = ('<div class="og np">' + (tl(f'/m/chat/c?id={cid_of(s["team"])}', t["q_conv"], t["q_conv_s"]) if conv else "")
             + tl("#pnew", t["q_new"], t["q_new_s"], ' data-open="pnew"') + (tl("#arh", t["q_arch"], t["q_arch_s"]) if arch else "")
             + tl(f'/m/site/p?id={s["id"]}', t["q_print"], t["q_print_s"]) + (tl(f'/m/site/cmp?id={s["id"]}', t["cmp"], t["q_cmp_s"]) if veh else "") + '</div>')
    head = (f'<div class="card oh"><div class="ok2">{ico(s)} {t["w_veh" if veh else "w_site"]} · <span class="st {s["stage"]}">{stage_name(cfg, s)}</span></div>'
            f'<div class="on2" style="font-size:22px">{escape(title_of(s))}</div><div class="muted">{escape(stage_info(cfg, s))}</div></div>')
    ctl = stage + ("" if s["arch"] else sa)
    return ('<div class="ob2">' + f'<div class="nav np"><a class="lk" href="/m/site">{t["sites"]}</a></div>' + head + (sa if s["arch"] else "") + tiles + due
            + ping_block(cfg, u, s, P)
            + f'<h2>{t["v_passport" if veh else "passport"]}</h2>' + form
            + f'<form method="get" action="/m/site/o" class="fm np"><input type="hidden" name="id" value="{s["id"]}"><input name="q" maxlength="80" value="{escape(q, True)}" placeholder="{escape(t["search_p"], True)}"></form>'
            + chips + saved_html(cfg, s, new, want)
            + ((_grouped(cfg, E, pid, s, P, new) if not tag else "".join(entry_html(cfg, e, pid, s, P, hl=str(e["id"]) == str(new), compact=True) for e in E))
               or f'<div class="card muted">{t["nothing"] if (q or tag) else t["v_empty" if veh else "empty"]}</div>')
            + _arch_block(cfg, pid, s, P) + arch.replace('<h2 class="np">', '<h2 class="np" id="arh">', 1)
            + (f'<h2 class="np">{t["ctl_hv" if veh else "ctl_h"]}</h2>' + ctl if ctl else "") + _journal_block(cfg, pid, s, P) + '</div>')


def site_people(cfg, s, P=None):
    """0.99.57: the people of a site — who sees its conversation: [(channels id, first name, role)]; not a guest."""
    P = P if P is not None else TC.people(cfg)
    cv = TC.conv(cfg, cid_of(s["team"])) or {"kind": "team", "team": s["team"], "a": "", "b": ""}
    out = [(i, TC.first_name(x, i), TC.role_label(cfg, x)) for i, x in P.items() if not TC.is_guest(x) and TC.can_see(cfg, i, cv, P)]
    rk = {r: n for n, r in enumerate(TC.ROLES)}
    return sorted(out, key=lambda z: (rk.get((P.get(z[0]) or {}).get("role"), 9), z[1].lower()))


def ping_block(cfg, u, s, P=None, card=True, search=None):
    """0.99.57: «📍 People of the site» for the person who may ask for a place (place_page) — "" otherwise; never breaks the page."""
    try:
        import place_page as PP
        P = P if P is not None else TC.people(cfg)
        if TC.is_guest(P.get(u["id"])) or not PP.can_request(cfg, u):
            return ""
        return PP.ping_html(cfg, u, s, site_people(cfg, s, P), card=card, search=search)
    except Exception as e:  # noqa: BLE001
        print(f"sites: people of a site — {str(e)[:80]}", file=sys.stderr)
        return ""


def due_block(cfg, pid, s, P=None, printing=False):
    """«📅 Document deadlines» of a vehicle: the list with the days left and, for a crew leader or above, the form."""
    t, D = tx(cfg), dues(cfg, s["id"])
    w = not printing and can_write(cfg, pid, s, P)
    rows = ""
    for d in D:
        try:
            cls, words = due_state(cfg, d)
        except ValueError:
            continue
        rows += (f'<div class="du"><b>{escape(due_name(cfg, d))}</b> <span>{t["due_until"]} {_dm(d["date"])}</span> <span class="k {cls}">{escape(words)}</span>'
                 + (f'<span class="muted">{escape(d["note"])}</span>' if d["note"] else "")
                 + (f'<button class="sm np" data-op="{_op({"op": "due_del", "id": d["id"]})}" data-sure="{escape(t["due_del_q"], True)}">{t["del_btn"]}</button>' if w else "") + '</div>')
    form = ""
    if w:
        form = (f'<div class="fm np" id="df"><select name="what" id="duek"><option value="" selected disabled>{escape(t["due_pick"])}</option>'
                + "".join(f'<option value="{k}">{escape(t["dues"][k])}</option>' for k in DUES) + '</select>'
                f'<input name="what_txt" id="duet" maxlength="{OWN_LEN}" placeholder="{escape(t["due_own"], True)}" hidden>'
                f'<div class="two"><input name="date" type="date" title="{escape(t["due_until"], True)}"><input name="note" maxlength="200" placeholder="{escape(t["due_note"], True)}"></div>'
                f'<button class="sm" data-op="{_op({"op": "due", "sid": s["id"]})}" data-form="df">{t["due_add"]}</button></div>')
    if printing and not rows:
        return ""
    return f'<h2>{t["due"]}</h2><div class="card">' + (rows or f'<div class="muted">{t["due_none"]}</div>') + form + '</div>'


def cmp_pair(cfg, s, a=None, b=None):
    """The two entries shown side by side → (before, after, all entries with photos, newest first). By default the latest
    handover («out») and the latest return («back»); without them — the two latest entries with photos."""
    E = [e for e in entries(cfg, s["id"], proposals=False) if any(f["mime"].startswith("image/") for f in e["files"])]
    by = {e["id"]: e for e in E}
    A, B = by.get(_int(a)), by.get(_int(b))
    if not A and not B:
        A = next((e for e in E if e["tag"] == "out"), None)
        B = next((e for e in E if e["tag"] == "back"), None)
        if not (A and B):
            A, B = (E[1], E[0]) if len(E) > 1 else (None, None)
    return A, B, E


def page_cmp(cfg, u, s, a=None, b=None):
    t = tx(cfg)
    A, B, E = cmp_pair(cfg, s, a, b)
    labels = kind_labels(cfg, s)
    head = f'<div class="nav np"><a class="lk" href="/m/site/o?id={s["id"]}">← {escape(title_of(s))}</a></div><h2>{t["cmp"]}</h2>'
    if len(E) < 2:
        return head + f'<div class="card muted">{t["cmp_none"]}</div>'

    def sel(name, cur):
        return (f'<select name="{name}">' + "".join(
            f'<option value="{e["id"]}"{" selected" if cur and cur["id"] == e["id"] else ""}>{_dm(e["date"])} · {escape(kind_of(cfg, e, labels))} · {escape(e["text"][:40])}</option>' for e in E) + '</select>')

    def col(title, e):
        if not e:
            return f'<div><b>{title}</b></div>'
        return (f'<div><b>{title}</b> · {_dm(e["date"])}<div><span class="tg">{escape(kind_of(cfg, e, labels))}</span></div>'
                f'<div style="white-space:pre-wrap">{escape(e["text"])}</div>' + (f'<div class="muted">{escape(e["ref"])}</div>' if e["ref"] else "")
                + "".join(f'<a href="/m/site/f/{f["fid"]}"><img src="/m/site/f/{f["fid"]}" alt="{t["photo"]}"></a>' for f in e["files"] if f["mime"].startswith("image/")) + '</div>')
    return (head + f'<form method="get" action="/m/site/cmp" class="card fm np"><input type="hidden" name="id" value="{s["id"]}"><div class="two">' + sel("a", A) + sel("b", B)
            + f'</div><button class="sm" type="submit">{t["cmp_show"]}</button><div class="muted">{t["cmp_note"]}</div></form>'
            f'<div class="card cmp">' + col(t["cmp_a"], A) + col(t["cmp_b"], B) + '</div>')


def page_arch(cfg, u, s, month="", q=""):
    t, pid = tx(cfg), u["id"]
    rows = ""
    for m in archive(cfg, pid, s, month, q):
        if m["sys"]:
            rows += f'<div class="am muted">{escape(m["t"])} · {escape(m["text"])}</div>'
            continue
        im = "".join((f'<a href="/m/chat/f/{a["fid"]}"><img src="/m/chat/f/{a["fid"]}" alt="{t["photo"]}"></a>' if a["mime"].startswith("image/")
                      else (f'<span class="muted">{t["voice"]}</span>' if a["mime"].startswith("audio/") else f'<a class="lk" href="/m/chat/f/{a["fid"]}">📄 {escape(a["name"])}</a>'))
                     for a in m["att"])
        rows += (f'<div class="am"><span class="w">{escape(m["who"])} · {escape(m["role"])}</span> <span class="muted">{escape(m["t"])}</span><div class="x">{escape(m["text"])}</div>{im}'
                 f'<button class="sm" data-op="{_op({"op": "pin", "sid": s["id"], "mid": m["id"]})}" data-ask="{escape(t["pin_ask"], True)}">{t["pin"]}</button></div>')
    month = month if re.match(r"^\d{4}-\d{2}$", month or "") else ""
    title = f"{month[5:7]}.{month[:4]}" if month else (escape(t["arch_q"].format(q=q)) if q else t["arch_all"])
    return (f'<div class="nav"><a class="lk" href="/m/site/o?id={s["id"]}">← {escape(s["name"])}</a></div><h2>{t["arch"]} · {title}</h2>'
            f'<form method="get" action="/m/site/a" class="fm"><input type="hidden" name="id" value="{s["id"]}"><input name="q" maxlength="80" value="{escape(q, True)}" placeholder="{escape(t["search_c"], True)}"></form>'
            f'<div class="card">{rows or "<span class=muted>" + t["nothing"] + "</span>"}</div><div class="muted">{t["pin_note"]}</div>')


def page_print(cfg, u, s):
    t, pid, P = tx(cfg), u["id"], TC.people(cfg)
    E = entries(cfg, s["id"], proposals=False)
    by = {}
    veh = is_veh(s)
    labels = kind_labels(cfg, s)
    order = list(labels)
    for e in sorted(E, key=lambda x: (order.index(x["tag"]) if x["tag"] in labels else len(order), kind_of(cfg, x, labels).lower(), x["date"])):
        by.setdefault(kind_of(cfg, e, labels), []).append(e)
    body = "".join(f'<h2>{escape(k)} · {len(v)}</h2>' + "".join(entry_html(cfg, e, pid, s, P, printing=True) for e in v) for k, v in by.items())
    return (f'<div class="nav np"><a class="lk" href="/m/site/o?id={s["id"]}">← {escape(s["name"])}</a><button class="sm" id="prt">{t["p_print"]}</button></div>'
            f'<h1 style="font-size:22px;margin:12px 0 4px">{escape(t["v_ptitle" if veh else "p_title"].format(n=title_of(s)))}</h1><div class="muted">{stage_name(cfg, s)}'
            + (t["p_handed"].format(d=_dm(s["handed"])) if s["handed"] and not veh else "") + (t["v_pfinal" if veh else "p_final"].format(d=_dm(s["final"])) if s["final"] else "")
            + t["p_n"].format(n=len(E), d=_dm(datetime.date.today())) + '</div>' + (due_block(cfg, pid, s, P, printing=True) if veh else "")
            + (body or f'<div class="card muted">{t["p_none"]}</div>') + f'<div class="muted" style="margin-top:12px">{t["v_pfoot" if veh else "p_foot"]}</div>')


def _send_page(h, cfg, u, shell, inner):
    t = tx(cfg)
    nonce = secrets.token_urlsafe(12)
    keys = ("ok", "fail", "offline", "saving", "saved", "no_geo", "taking", "got", "geo_no", "point")
    js = ask_field.JS + JS % (TC._js(u["key"]), TC._js({k: t[k] for k in keys}))
    if 'class="pgo' in inner:                       # 0.99.57: «📍 People of the site»
        import place_page as PP
        js += PP.PING_JS + "fkPing(document,'/m/place/ask',{'X-Floktron-Key':" + TC._js(u["key"]) + "},function(){setTimeout(function(){location.reload()},2500)});"
        inner = PP.PING_CSS + inner
    csp = f"default-src 'none'; script-src 'nonce-{nonce}'; style-src 'unsafe-inline'; img-src 'self' blob:; connect-src 'self'; base-uri 'none'; form-action 'self'"
    return h._send(200, shell(cfg, t["title"], inner + f'<script nonce="{nonce}">{js}</script>', f"<style>{CSS}</style>"), extra={"Content-Security-Policy": csp})


def handle(h, cfg, u, method, path, pk, shell, tunnel):
    """The paths /m/site… — called by scripts/channels_web.py after the private key, the guard and the sign-in check."""
    def J(code, d):
        return h._send(code, json.dumps(d, ensure_ascii=False), "application/json")
    t, pid = tx(cfg), u["id"]
    if pid not in TC.people(cfg):
        return h._send(404, "not found", "text/plain")
    if tunnel and not pk.enabled(pid):                        # from outside — only with sign-in protection, as the team chat
        if method == "GET" and path in ("/m/site", "/m/site/o", "/m/site/a", "/m/site/p", "/m/site/cmp", "/m/site/e"):
            return h._send(200, TC.lock_page(cfg, shell))
        return TC.locked(h, method)
    tick(cfg)
    q = {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlsplit(h.path).query).items()}

    def S():
        s = site(cfg, q.get("id"))
        return s if s and can_view(cfg, pid, s) else None
    if method == "GET":
        if path == "/m/site":
            return _send_page(h, cfg, u, shell, page_list(cfg, u, q.get("add") == "1"))
        if path == "/m/site/e":                             # 0.99.14: the own link of a passport entry
            e = _entry(cfg, q.get("id"))
            s = site(cfg, e["site"]) if e else None
            if not s or not can_view(cfg, pid, s):
                return h._send(404, "not found", "text/plain")
            return _send_page(h, cfg, u, shell, page_entry(cfg, u, s, e, _one(q.get("done"), 5), _one(q.get("want"), 3), _one(q.get("got"), 3), q.get("edit") == "1"))
        if path in ("/m/site/o", "/m/site/a", "/m/site/p", "/m/site/cmp"):
            s = S()
            if not s or (path == "/m/site/cmp" and not is_veh(s)) or (path == "/m/site/a" and not can_conv(cfg, pid, s)):
                return h._send(404, "not found", "text/plain")
            if path == "/m/site/cmp":
                return _send_page(h, cfg, u, shell, page_cmp(cfg, u, s, q.get("a"), q.get("b")))
            find = _one(q.get("q"), 80)
            if path == "/m/site/o":
                return _send_page(h, cfg, u, shell, page_site(cfg, u, s, find, q.get("tag") or "", _one(q.get("new"), 12), _one(q.get("want"), 3), _one(q.get("copy"), 12)))
            if path == "/m/site/a":
                return _send_page(h, cfg, u, shell, page_arch(cfg, u, s, q.get("m") or "", find))
            return _send_page(h, cfg, u, shell, page_print(cfg, u, s))
        m = re.match(r"^/m/site/f/([0-9a-f]{32})$", path)
        if m:
            r = entry_file(cfg, pid, m.group(1))
            if not r:
                return h._send(404, "not found", "text/plain")
            data = at_rest.read_file(r[0])
            if data is None:
                return h._send(404, "not found", "text/plain")
            return h._send(200, data, r[1], {"Content-Disposition": "inline", "Content-Security-Policy": "default-src 'none'; img-src 'self'; sandbox"})
        return h._send(404, "not found", "text/plain")
    if method != "POST" or not h.headers.get("X-Floktron-Key") or not TC._origin_ok(h):
        return h._send(403, "forbidden", "text/plain")
    if path == "/m/site/up":
        try:
            n = int(h.headers.get("Content-Length") or 0)
        except ValueError:
            n = -1
        if n <= 0 or n > MAX_MB * 1048576:
            return J(413, {"ok": False, "err": t["e_big"].format(n=MAX_MB)})
        err = add_file(cfg, pid, q.get("e"), h.rfile.read(n), q.get("n") or "photo")
        return J(200 if not err else 400, {"ok": not err, "err": err})
    if path != "/m/site/api":
        return h._send(404, "not found", "text/plain")
    try:
        d = json.loads(h._body(20000) or "{}")
    except ValueError:
        d = None
    if not isinstance(d, dict):
        return J(400, {"ok": False, "err": t["fail"]})
    op, err, msg, go, rid = d.get("op"), t["fail"], "", "", None
    if op == "create":
        rid, err = create(cfg, pid, d.get("name"), d.get("team"), d.get("kind") or "", d.get("plate") or "", d.get("model") or "")
        msg, go = t["ok_new"], (f"/m/site/o?id={rid}" if rid else "")
    elif op == "stage":
        err, msg = set_stage(cfg, pid, d.get("sid"), d.get("stage"), d.get("date"), d.get("war") or None), t["ok_stage"]
    elif op == "add":
        rid, err = add_entry(cfg, pid, d.get("sid"), d)
        msg = t["ok_save"]
    elif op == "pin":
        rid, err = pin(cfg, pid, d.get("sid"), d.get("mid"), d.get("tag") or "other", d.get("why") or "")
        msg = t["saved"]
    elif op == "confirm":
        err, msg = confirm(cfg, pid, d.get("id"), bool(d.get("ok"))), t["ok"]
    elif op == "del":
        e = _entry(cfg, d.get("id"))
        err, msg = delete_entry(cfg, pid, d.get("id")), t["ok_del"]
        go = f"/m/site/o?id={e['site']}" if e and not err else ""      # 0.99.14: from the page of the entry — to the site
    elif op == "edit":                                     # 0.99.14
        res, err = edit_entry(cfg, pid, d.get("id"), d)
        msg, rid = t["ok_save"], _int(d.get("id"))
        go = f"/m/site/e?id={rid}&done={res}" if not err else ""
    elif op == "arch":
        err, msg = arch_set(cfg, pid, d.get("id"), bool(d.get("on"))), t["sn"]["ok_arch" if d.get("on") else "ok_unarch"]
    elif op == "sarch":                                    # 0.99.14: a site as a whole
        err, msg = site_arch(cfg, pid, d.get("sid"), bool(d.get("on"))), t["sa"]["ok_arch" if d.get("on") else "ok_back"]
    elif op == "sdel":
        err, msg = site_delete(cfg, pid, d.get("sid"), d.get("name")), t["sa"]["ok_del"]
        go = "/m/site" if not err else ""
    elif op == "offer":
        err, msg = offer_ok(cfg, pid, d.get("id"), bool(d.get("ok"))), t["sn"]["ok_offer" if d.get("ok") else "ok_offer_no"]
    elif op == "due":
        err, msg = due_set(cfg, pid, d.get("sid"), d.get("what"), d.get("date"), d.get("note") or "", d.get("what_txt") or ""), t["ok_save"]
    elif op == "due_del":
        err, msg = due_del(cfg, pid, d.get("id")), t["ok_del"]
    elif op in ("guest_add", "guest_del"):                    # 0.87: a guest of one vehicle (a workshop)
        err, msg = guest_set(cfg, pid, d.get("sid"), d.get("who"), op == "guest_add"), t["g_ok" if op == "guest_add" else "g_ok_off"]
    return J(200 if not err else 400, {"ok": not err, "err": err, "msg": msg, "go": go, "id": rid})


def card(cfg, u):
    """The card «🏗 Sites · N» at the top of the tasks page."""
    if not enabled(cfg):
        return ""
    t, pid, P = tx(cfg), u["id"], TC.people(cfg)
    if pid not in P:
        return ""
    mine = [s for s in sites(cfg) if can_view(cfg, pid, s, P)]
    if not mine and not can_manage(cfg, pid, P):
        return ""
    wait = sum((e["state"] == "prop") + (e["offers"] or 0) for s in mine if can_write(cfg, pid, s, P) for e in entries(cfg, s["id"]))
    return (f'<a class="card" href="/m/site" style="display:block;text-decoration:none;color:var(--ink);font-weight:600">{t["card"]} · {len(mine)}'
            + (f' · <span style="color:var(--wrn,#b45309)">{t["card_wait"].format(n=wait)}</span>' if wait else f' <span class="muted">{t["card_sub"]}</span>') + ' →</a>')


def dash(cfg):
    """For the dashboard on the office computer: the names of the sites, stages and counters — never the text of an entry."""
    if not enabled(cfg):
        return None
    all_ = sites(cfg)
    if not all_:
        return None
    t, rows = tx(cfg), []
    for s in all_:
        war, gone = dates(cfg, s)
        E = entries(cfg, s["id"])
        rows.append({"name": title_of(s), "stage": stage_name(cfg, s), "n": sum(e["state"] == "ok" for e in E), "wait": sum(e["state"] == "prop" for e in E),
                     "until": _dm(war) if s["stage"] == "warranty" and war else (_dm(gone) if gone else ""), "purged": bool(s["purged"])})
    return {"n": len(all_), "wait": sum(r["wait"] for r in rows), "rows": rows, "port": int(C.ccfg(cfg)["web"]["port"]), "L": t["d"]}


def main(argv=None):
    cfg = C.load_cfg()
    print(f"FLOKTRON · sites · {'on' if enabled(cfg) else 'off (channels.sites.enabled, channels.chat.enabled)'} · data: {home(cfg)}")
    for s in sites(cfg):
        war, gone = dates(cfg, s)
        print(f"  {s['id']}: {title_of(s)} · {(TEXT['en']['stages_v'] if is_veh(s) else TEXT['en']['stages'])[s['stage']]} · crew «{s['team']}» · warranty until {war or '—'} · conversation until {gone or '—'}")
    if "tick" in (argv if argv is not None else sys.argv[1:]):
        tick(cfg, force=True)
        print("tick: done")
    return 0


if __name__ == "__main__":
    sys.exit(main())

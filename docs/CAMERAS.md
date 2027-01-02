# Site cameras — is the camera online, the latest frame, a link to open it

The dashboard shows the cameras of your sites next to tasks and work time: gate, yard, warehouse, shop. For each
camera you see whether it is online, the latest frame and when it was taken. A camera that went quiet appears under
**Needs your attention**.

**What it is for:** security and the state of a site (is the yard quiet at night, is the gate closed, did the
delivery arrive). **What it is not for:** watching how people work. See *The rules* below.

## How it works

| Step | What happens |
|---|---|
| 1 | You list your cameras in `config.yaml → cameras` |
| 2 | `python3 scripts/cameras.py snap` takes **one frame** from every camera (your scheduler or `run.py` calls it every `every_minutes`, 15 by default) |
| 3 | The frame is saved as `data/cameras/<id>.jpg` and **overwritten** next time. There is no archive and no recording |
| 4 | The dashboard shows the frame, «online» / «no fresh frame», and a button to open the camera's own page or app |

Keep the cameras in their own network if you can: many send their password without encryption inside the local
network. A guest Wi-Fi or a VLAN without internet that only the FLOKTRON computer may reach ([SECURITY_CHECKUP](SECURITY_CHECKUP.md)).

The video stays in your cameras and your recorder (NVR, the maker's cloud). FLOKTRON does not replace the recorder,
does not stream video and sends nothing anywhere.

## Which cameras work

| Address in the config | Typical cameras | Needs |
|---|---|---|
| `snapshot: "http://192.168.1.20/snapshot.jpg"` | most IP cameras and recorders; the ONVIF snapshot address. With a password: `http://user:pass@192.168.1.20/snapshot.jpg` | nothing |
| `snapshot: "rtsp://user:pass@192.168.1.21:554/stream2"` | any IP camera or recorder with an RTSP stream — most makes on the market have one | `ffmpeg` installed (`brew install ffmpeg`, `winget install ffmpeg`, `apt install ffmpeg`). One frame is taken, then the connection closes |
| `url: "https://…"` | a page or app to open the camera live | — |

Use the **second (small) stream** of a camera for snapshots: it is lighter. Passwords stay in your config;
FLOKTRON never prints them (`user:***@`). Keep the cameras inside your network: do not open RTSP to the internet.
If the password has signs such as `@ : / # ? %`, write them in code: `@` is `%40`, `:` is `%3A`, `/` is `%2F`, `#` is `%23`, `?` is `%3F`, `%` is `%25`.

**http:// does not encrypt.** Inside your own network or a VPN FLOKTRON signs in to the camera with the password; to a
camera on the open internet it does not send a password over `http://`, only over `https://`. Give FLOKTRON a separate
camera user that may only view.

```yaml
cameras:
  enabled: true
  every_minutes: 15
  items:
    - {id: gate, name: "Gate", place: "Site Park 12", snapshot: "http://192.168.1.20/snapshot.jpg", url: "https://…your camera app…"}
    - {id: yard, name: "Yard", place: "Site Park 12", snapshot: "rtsp://user:pass@192.168.1.21:554/stream2"}
```

Check: `python3 scripts/cameras.py check` — it tries every camera once and says in plain words what is wrong
(wrong password, no answer, not a picture at this address, ffmpeg missing); `--id gate` checks one camera. Then
`python3 scripts/cameras.py list` and rebuild the dashboard.

**ONVIF** here means one thing: the snapshot address that ONVIF cameras and recorders give out. FLOKTRON does not
search the network for cameras and does not speak the ONVIF protocol — you copy the address from the camera's or the
recorder's settings (your AI assistant can help find the path for your model).

## A camera on another site

FLOKTRON reads a camera from the computer it runs on, so that computer must reach the camera's address. A camera in
the same office or the same network — nothing to do. A camera on a building site or in another town sits behind
that site's router, and there are three sound ways:

| Way | When |
|---|---|
| The **recorder or the maker's cloud** gives a snapshot or page address you may open from the office | most often the simplest; ask whoever installed the cameras |
| A **VPN between the sites** (many routers have one built in) | you already have, or want, one network for the company |
| **Only a link**: leave `snapshot` out and give `url` — the dashboard shows a button that opens the camera's own app | when nothing else is set up; no frame, no «online» mark |

Do **not** open the camera's port to the internet («port forwarding»): cameras found that way are taken over within
days. If none of the three ways is at hand, the link-only way works today and the rest is a job for your network
person.

## Examples with public city webcams

To show how the block looks before your own cameras are connected, a camera can be marked `demo: true`. It is a
**link only**: FLOKTRON never fetches, copies or embeds it, and the dashboard marks it **example** with the source:

```yaml
    - {id: demo1, name: "Camera 1 · Vanšu bridge", place: "Riga · example", demo: true,
       url: "https://balticlivecam.com/cameras/latvia/riga/vansu-bridge/", source: "Baltic Live Cam (balticlivecam.com)"}
```

Public webcams belong to their owners. Linking to their page is fine; showing their picture or video inside your
own page needs the owner's permission (check their terms). Never present a public webcam as a customer's site.

## The rules (EU; check with your lawyer)

- Cameras for **security of property and safety** on a site, in a warehouse or a shop are normal and lawful when
  people are informed: a sign «video surveillance» and full information (who, why, how long it is kept, their rights)
  — GDPR Art. 5, 6, 13.
- **Not allowed:** constant watching of how a particular person works; cameras in rest rooms, changing rooms,
  toilets (EDPB Guidelines 3/2019 on video devices; in Latvia — the Data State Inspectorate guidance and the Labour Law).
- Systematic monitoring of employees → a DPIA (GDPR Art. 35). Keep recordings only as long as needed (your recorder's
  setting; you and your lawyer decide).
- No face recognition: faces are special category data (GDPR Art. 9). FLOKTRON does not analyse frames at all.
- Work time is counted with buttons ([WORKTIME](WORKTIME.md)), **never** with cameras.

Responsibility for the purpose and for informing people stays with the employer (you).

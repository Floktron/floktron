# -*- coding: utf-8 -*-
"""0.82 «Troubleshooting from the phone»: a manager's screenshot is saved on the computer (telegram.debug_shots) and the
manager restarts the desk with /desk after «Yes» (telegram.desk_restart_ok). All names and chats are TEST · FICTIONAL."""
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tests"))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from test_bot_security import make, msg, press  # noqa: E402
import desk  # noqa: E402

PHOTO = {"photo": [{"file_id": "small", "file_size": 10}, {"file_id": "big", "file_size": 900}], "caption": "the field stays tall"}
ON = {"debug_shots": {"enabled": True}, "team_chat_ids": [777]}


def shots(tmp_path, **cfg):
    b, api = make(tmp_path, **{**ON, **cfg})
    api.got = []

    api.blobs = {}

    def download(file_id, dest):
        api.got.append(file_id)
        with open(dest, "wb") as f:
            f.write(api.blobs.get(file_id, b"\xff\xd8\xff\xd9IMG"))
        return dest
    api.download = download
    return b, api, tmp_path / "debug_shots"


# ---------------------------------------------------------------- screenshots
def test_manager_photo_is_saved_with_caption(tmp_path):
    b, api, d = shots(tmp_path)
    b.handle(msg(999, **PHOTO))
    b.handle(msg(999, **PHOTO))                              # an album: two pictures in the same second
    files = sorted(f for f in os.listdir(d) if f.endswith(".jpg"))
    assert len(files) == 2 and api.got == ["big", "big"]     # the largest size, no overwrite
    rows = [json.loads(x) for x in (d / "shots.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [r["file"] for r in rows] == files and rows[0]["caption"] == "the field stays tall"
    assert "Screenshot saved" in api.to(999)[-1]["text"] and files[1] in api.to(999)[-1]["text"]
    if os.name != "nt":
        assert oct(os.stat(d / files[0]).st_mode)[-3:] == "600"


def test_nobody_else_is_saved(tmp_path):
    b, api, d = shots(tmp_path)
    b.handle(msg(777, **PHOTO))                              # a team member
    b.handle(msg(555, **PHOTO))                              # a stranger
    assert not api.got and not os.path.exists(d)
    assert not api.to(555)


def test_off_by_default(tmp_path):
    b, api, d = shots(tmp_path, debug_shots={})
    b.handle(msg(999, **PHOTO))
    assert not api.got and not os.path.exists(d)


PNG = b"\x89PNG\r\n\x1a\n" + b"\x00\x00\x00\x0dIHDR" + b"\x00" * 13 + b"CRC0" + b"\x00\x00\x00\x00IEND" + b"CRC0"


def test_image_file_name_is_never_used_as_a_path(tmp_path):
    b, api, d = shots(tmp_path, debug_shots={"enabled": True, "max_px": 0})
    api.blobs["doc"] = PNG
    b.handle(msg(999, document={"file_id": "doc", "mime_type": "image/png", "file_name": "../../x.PNG", "file_size": 5}))
    names = [f for f in os.listdir(d) if f != "shots.jsonl"]
    assert len(names) == 1 and names[0].endswith("_1.png") and not os.path.exists(tmp_path / "x.PNG")
    api.blobs["odd"] = b"MZ\x90\x00 TEST not a picture"
    b.handle(msg(999, document={"file_id": "odd", "mime_type": "image/x-unknown", "file_name": "a.exe", "file_size": 5}))
    assert not any(f.endswith((".img", ".exe")) for f in os.listdir(d))   # 0.89.1: not a plain picture — not kept
    assert "not a picture" in api.to(999)[-1]["text"]


def test_a_page_or_a_drawing_of_text_called_a_picture_never_reaches_a_converter(tmp_path, monkeypatch):
    """1.1.8: SVG / HTML can ask another computer for a file when something opens them. The type the sender declared and
    the name do not matter: the first bytes are not a picture → the file is removed before anything opens it."""
    b, api, d = shots(tmp_path)
    opened = []
    monkeypatch.setattr(type(b), "shot_shrink", staticmethod(lambda src, dst, px: opened.append(src) or False))
    api.blobs["svg"] = b'<svg xmlns="http://www.w3.org/2000/svg"><image href="https://tracker.fictional.example/p.gif"/></svg>'
    api.blobs["html"] = b'<!DOCTYPE html><img src="https://tracker.fictional.example/p.gif">'
    for fid, mime, name in (("svg", "image/svg+xml", "plan.svg"), ("svg", "image/png", "plan.png"), ("html", "image/jpeg", "photo.jpg")):
        b.handle(msg(999, document={"file_id": fid, "mime_type": mime, "file_name": name, "file_size": 90}))
        assert "not a picture" in api.to(999)[-1]["text"]
    assert not opened and [f for f in os.listdir(d) if f != "shots.jsonl"] == []
    for head, yes in ((b"GIF89a", True), (b"RIFF\x00\x00\x00\x00WEBPVP8 ", True), (b"\x00\x00\x00\x18ftypheic", True),
                      (b"<?xml version", False), (b"#EXTM3U\n", False), (b"", False)):
        assert sys.modules[type(b).__module__].looks_like("picture", head) is yes


def test_not_a_picture_and_too_big_are_not_saved(tmp_path):
    b, api, d = shots(tmp_path)
    b.handle(msg(999, document={"file_id": "pdf", "mime_type": "application/pdf", "file_size": 5}))
    b.handle(msg(999, document={"file_id": "huge", "mime_type": "image/png", "file_size": 30_000_000}))
    assert not api.got
    assert "too big" in api.to(999)[-1]["text"]


def test_old_pictures_go_and_other_files_stay(tmp_path):
    b, api, d = shots(tmp_path, debug_shots={"enabled": True, "keep_days": 30})
    os.makedirs(d)
    (d / "2026-01-01_000000_1.jpg").write_text("x")
    (d / "notes.txt").write_text("mine")
    (d / "shots.jsonl").write_text('{"at": "2026-01-01 00:00:00", "file": "2026-01-01_000000_1.jpg", "caption": ""}\n', encoding="utf-8")
    b.handle(msg(999, **PHOTO))
    assert not os.path.exists(d / "2026-01-01_000000_1.jpg") and os.path.exists(d / "notes.txt")
    assert "2026-01-01" not in (d / "shots.jsonl").read_text(encoding="utf-8")


def test_text_in_a_caption_is_only_kept(tmp_path):
    b, api, d = shots(tmp_path, restart_ok=True, desk_restart_ok=True)
    b.handle(msg(999, photo=PHOTO["photo"], caption="/restart /desk /backup"))
    assert not getattr(b, "_restart_req", False) and not os.path.exists(tmp_path / "desk_restart.request")
    assert len(api.to(999)) == 1 and "Screenshot saved" in api.to(999)[0]["text"]


# ---------------------------------------------------------------- /desk
def desk_bot(tmp_path, **cfg):
    b, api = make(tmp_path, team_chat_ids=[777], **cfg)
    b.later = lambda method, **p: api.sent.append((method, p))
    return b, api, tmp_path / "desk_restart.request"


def test_desk_command_alone_does_nothing(tmp_path):
    b, api, f = desk_bot(tmp_path, desk_restart_ok=True)
    b.handle(msg(999, "/desk"))
    kb = api.to(999)[-1]["reply_markup"]["inline_keyboard"][0]
    assert [k["callback_data"] for k in kb] == ["dk:y", "dk:n"] and not os.path.exists(f)
    b.handle(press(999, "dk:n"))
    assert not os.path.exists(f) and "Cancelled" in api.sent[-1][1]["text"]


def test_desk_yes_leaves_one_request_and_reports(tmp_path):
    b, api, f = desk_bot(tmp_path, desk_restart_ok=True)
    b.handle(press(999, "dk:y"))
    assert os.path.exists(f)
    b.desk_restart_tick()
    assert os.path.exists(f)                                 # the desk has not taken it yet — the bot waits
    os.remove(f)                                             # the desk took it
    b.desk_restart_tick()
    assert "took the request" in api.to(999)[-1]["text"] and b._desk_req is None


def test_desk_not_running_request_is_withdrawn(tmp_path):
    b, api, f = desk_bot(tmp_path, desk_restart_ok=True)
    b.handle(press(999, "dk:y"))
    b._desk_req = (999, time.time() - b.DESK_WAIT - 1, str(f))
    b.desk_restart_tick()
    assert not os.path.exists(f) and "did not take" in api.to(999)[-1]["text"]


def test_desk_only_the_manager(tmp_path):
    b, api, f = desk_bot(tmp_path, desk_restart_ok=True)
    for chat in (777, 555):
        b.handle(msg(chat, "/desk"))
        b.handle(press(chat, "dk:y"))                        # a forged press without the question
    b.handle(press(999, "dk:y", frm=555))                    # someone else's press in the manager's chat
    assert not os.path.exists(f)
    assert not any("Restart the desk" in str(p.get("text")) for p in api.to(777) + api.to(555))


def test_desk_off_by_default(tmp_path):
    b, api, f = desk_bot(tmp_path)
    b.handle(msg(999, "/desk"))
    b.handle(press(999, "dk:y"))
    assert not os.path.exists(f) and "off" in api.to(999)[0]["text"]


def test_desk_side_takes_a_fresh_request_once(tmp_path):
    f = tmp_path / "desk_restart.request"
    assert desk.take_restart_request(str(f)) is False        # nothing asked
    f.write_text("x")
    assert desk.take_restart_request(str(f)) is True and not os.path.exists(f)
    assert desk.take_restart_request(str(f)) is False        # one request — one restart
    f.write_text("x")
    old = time.time() - desk.RESTART_MAX_AGE - 5
    os.utime(f, (old, old))
    assert desk.take_restart_request(str(f)) is False and not os.path.exists(f)   # a stale request is dropped
    assert desk.paths(str(tmp_path))["desk_restart"] == str(f)

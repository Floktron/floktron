# -*- coding: utf-8 -*-
"""0.89.1 «Keep the least»: a troubleshooting screenshot loses its EXIF / location, a picture sent «as a file» becomes a
small JPEG, pictures live 30 days and the folder stays under max_mb. All names and chats are TEST · FICTIONAL."""
import io
import json
import os
import sys
import types

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tests"))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from test_phone_debug import shots  # noqa: E402
from test_bot_security import msg  # noqa: E402
import telegram_bot as TB  # noqa: E402


def seg(marker, body):
    return bytes([0xFF, marker]) + (len(body) + 2).to_bytes(2, "big") + body


JPEG_GPS = (b"\xff\xd8" + seg(0xE0, b"JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00")
            + seg(0xE1, b"Exif\x00\x00GPS 56.9496N 24.1052E TEST")
            + seg(0xFE, b"a comment") + b"\xff\xda\x00\x08pixels\xff\xd9")
PNG_TEXT = (b"\x89PNG\r\n\x1a\n" + b"\x00\x00\x00\x0dIHDR" + b"\x00" * 13 + b"CRC0"
            + b"\x00\x00\x00\x08tEXtLocation" + b"CRC0" + b"\x00\x00\x00\x00IEND" + b"CRC0")
PHOTO = {"photo": [{"file_id": "p", "file_size": 900}], "caption": "TEST"}


def doc(fid, mime="image/jpeg", name="IMG_0001.JPG"):
    return {"document": {"file_id": fid, "mime_type": mime, "file_name": name, "file_size": 100}}


def saved(d):
    return sorted(f for f in os.listdir(d) if TB.SHOT_RE.match(f))


def test_photo_loses_exif_location_and_comment(tmp_path):
    b, api, d = shots(tmp_path)
    api.blobs["p"] = JPEG_GPS
    b.handle(msg(999, **PHOTO))
    data = (d / saved(d)[0]).read_bytes()
    assert b"GPS" not in data and b"Exif" not in data and b"a comment" not in data
    assert data.startswith(b"\xff\xd8") and b"JFIF" in data and data.endswith(b"pixels\xff\xd9")


def test_png_file_loses_text_chunks_when_not_shrunk(tmp_path):
    b, api, d = shots(tmp_path, debug_shots={"enabled": True, "max_px": 0})
    api.blobs["f"] = PNG_TEXT
    b.handle(msg(999, **doc("f", "image/png", "screen.png")))
    files = saved(d)
    assert len(files) == 1 and files[0].endswith(".png")
    assert b"Location" not in (d / files[0]).read_bytes()


def test_file_becomes_a_small_jpeg_without_metadata(tmp_path):
    Image = pytest.importorskip("PIL.Image")
    buf = io.BytesIO()
    im = Image.new("RGB", (3000, 2000), (26, 54, 93))
    exif = Image.Exif()
    exif[0x010F] = "TEST camera"                             # Make
    im.save(buf, "JPEG", quality=95, exif=exif.tobytes())
    b, api, d = shots(tmp_path)
    api.blobs["f"] = buf.getvalue()
    b.handle(msg(999, **doc("f")))
    files = saved(d)
    assert len(files) == 1 and files[0].endswith(".jpg")
    data = (d / files[0]).read_bytes()
    assert b"Exif" not in data and b"TEST camera" not in data
    with Image.open(d / files[0]) as out:
        assert max(out.size) == 1600
    rows = [json.loads(x) for x in (d / "shots.jsonl").read_text(encoding="utf-8").splitlines()]
    assert rows[-1]["file"] == files[0]
    assert not [f for f in os.listdir(d) if f.endswith(".part")]


def test_png_file_is_shrunk_to_jpeg(tmp_path):
    Image = pytest.importorskip("PIL.Image")
    buf = io.BytesIO()
    Image.new("RGBA", (1170, 2532), (255, 255, 255, 255)).save(buf, "PNG")   # an iPhone screenshot size
    b, api, d = shots(tmp_path)
    api.blobs["f"] = buf.getvalue()
    b.handle(msg(999, **doc("f", "image/png", "Screenshot.PNG")))
    files = saved(d)
    assert len(files) == 1 and files[0].endswith(".jpg") and not [f for f in os.listdir(d) if f.endswith(".png")]


def test_heic_without_a_converter_is_not_kept(tmp_path, monkeypatch):
    monkeypatch.setattr(TB.Bot, "shot_shrink", staticmethod(lambda src, dst, px: False))
    b, api, d = shots(tmp_path)
    api.blobs["h"] = b"\x00\x00\x00\x18ftypheic" + b"\x00" * 40
    b.handle(msg(999, **doc("h", "image/heic", "IMG_0002.HEIC")))
    assert saved(d) == [] and not os.path.exists(d / "shots.jsonl")
    assert "as a photo" in api.to(999)[-1]["text"]


def test_on_a_mac_without_pillow_sips_makes_the_copy(tmp_path, monkeypatch):
    calls = []

    def run(cmd, **kw):
        calls.append(cmd)
        with open(cmd[-1], "wb") as f:
            f.write(JPEG_GPS)
        return types.SimpleNamespace(returncode=0)
    monkeypatch.setitem(sys.modules, "PIL", None)             # Pillow is not installed
    monkeypatch.setattr(TB.sys, "platform", "darwin")
    monkeypatch.setattr("shutil.which", lambda name: "/usr/bin/" + name)
    monkeypatch.setattr(TB.subprocess, "run", run)
    b, api, d = shots(tmp_path)
    api.blobs["h"] = b"\x00\x00\x00\x18ftypheic" + b"\x00" * 40
    b.handle(msg(999, **doc("h", "image/heic", "IMG_0003.HEIC")))
    assert calls and calls[0][:3] == ["sips", "-Z", "1600"] and "jpeg" in calls[0]
    files = saved(d)
    assert len(files) == 1 and files[0].endswith(".jpg") and b"GPS" not in (d / files[0]).read_bytes()
    assert not [f for f in os.listdir(d) if f.endswith(".heic")]


def test_folder_cap_removes_the_oldest_first(tmp_path):
    b, api, d = shots(tmp_path, debug_shots={"enabled": True, "max_mb": 0.001})   # about 1 KB
    os.makedirs(d)
    today = __import__("datetime").date.today().isoformat()
    for i, fn in enumerate((f"{today}_000001_1.jpg", f"{today}_000002_1.jpg")):
        (d / fn).write_bytes(b"x" * 1500)
    (d / "notes.txt").write_bytes(b"y" * 5000)                # not the bot's — never counted, never removed
    (d / "shots.jsonl").write_text(f'{{"at": "{today} 00:00:01", "file": "{today}_000001_1.jpg", "caption": ""}}\n'
                                   f'{{"at": "{today} 00:00:02", "file": "{today}_000002_1.jpg", "caption": ""}}\n',
                                   encoding="utf-8")
    api.blobs["p"] = JPEG_GPS
    b.handle(msg(999, **PHOTO))
    left = saved(d)
    assert f"{today}_000001_1.jpg" not in left and len(left) == 1 and (d / "notes.txt").exists()
    idx = (d / "shots.jsonl").read_text(encoding="utf-8")
    assert "000001_1" not in idx and "000002_1" not in idx and left[0] in idx


def test_pictures_live_30_days_by_default(tmp_path):
    import datetime
    b, api, d = shots(tmp_path)
    os.makedirs(d)
    old = (datetime.date.today() - datetime.timedelta(days=40)).isoformat()
    (d / f"{old}_000000_1.jpg").write_bytes(b"x")
    b.handle(msg(999, **PHOTO))
    assert not (d / f"{old}_000000_1.jpg").exists()

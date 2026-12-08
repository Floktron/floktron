"""0.99.81 — a short video for troubleshooting (telegram.debug_shots.video). TEST · FICTIONAL."""
import json
import os
import struct
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tests"))

from test_bot_security import msg  # noqa: E402
from test_phone_debug import shots  # noqa: E402


def box(kind, body=b""):
    return struct.pack(">I", 8 + len(body)) + kind + body


PLACE = b"+56.9496+024.1052/"                      # fictional «where it was filmed» note a phone writes
MP4 = (box(b"ftyp", b"isom\x00\x00\x02\x00isomiso2")
       + box(b"moov", box(b"mvhd", b"\x00" * 20)
             + box(b"trak", box(b"tkhd", b"\x00" * 12) + box(b"udta", box(b"name", b"TEST phone")))
             + box(b"udta", box(b"\xa9xyz", PLACE)) + box(b"meta", b"\x00" * 4 + box(b"keys", b"location")))
       + box(b"mdat", b"FRAMES udta meta " * 20))
VIDEO = {"video": {"file_id": "v", "file_size": len(MP4), "mime_type": "video/mp4", "duration": 7}}


def files(d):
    return sorted(f for f in os.listdir(d) if f != "shots.jsonl")


def test_video_is_off_until_switched_on(tmp_path):
    b, api, d = shots(tmp_path)
    api.blobs["v"] = MP4
    b.handle(msg(999, **VIDEO))
    assert not os.path.isdir(d) or not files(d)


def test_manager_video_is_kept_without_the_phone_notes(tmp_path):
    b, api, d = shots(tmp_path, debug_shots={"enabled": True, "video": True})
    api.blobs["v"] = MP4
    b.handle(msg(999, caption="the call drops", **VIDEO))
    (name,) = files(d)
    assert name.endswith(".mp4") and "Video saved" in api.to(999)[-1]["text"]
    data = open(os.path.join(d, name), "rb").read()
    assert len(data) == len(MP4) and PLACE not in data and b"TEST phone" not in data
    moov = data[:data.index(b"mdat")]
    assert b"udta" not in moov and b"meta" not in moov and moov.count(b"free") == 3
    assert data[data.index(b"mdat"):] == MP4[MP4.index(b"mdat"):]          # the frames are untouched
    row = json.loads(open(os.path.join(d, "shots.jsonl"), encoding="utf-8").read().splitlines()[-1])
    assert row["file"] == name and row["caption"] == "the call drops"
    if os.name != "nt":                                                    # Windows keeps no such rights
        assert oct(os.stat(os.path.join(d, name)).st_mode & 0o777) == "0o600"


def test_video_as_a_file_is_not_fetched(tmp_path):
    b, api, d = shots(tmp_path, debug_shots={"enabled": True, "video": True})
    api.blobs["f"] = MP4
    b.handle(msg(999, document={"file_id": "f", "mime_type": "video/mp4", "file_name": "IMG_0007.MOV", "file_size": len(MP4)}))
    assert "as a video" in api.to(999)[-1]["text"]
    assert not os.path.isdir(d) or not files(d)


def test_too_big_and_not_a_video(tmp_path):
    b, api, d = shots(tmp_path, debug_shots={"enabled": True, "video": True})
    b.handle(msg(999, video={"file_id": "big", "file_size": 20_000_001, "mime_type": "video/mp4"}))
    assert "too big" in api.to(999)[-1]["text"]
    api.blobs["x"] = b"MZ\x90\x00 not a video at all"
    b.handle(msg(999, video={"file_id": "x", "file_size": 25, "mime_type": "video/mp4"}))
    assert "not saved" in api.to(999)[-1]["text"] and not files(d)


def test_videos_count_in_the_folder_cap_and_the_30_days(tmp_path):
    b, api, d = shots(tmp_path, debug_shots={"enabled": True, "video": True, "max_mb": 0.001})
    os.makedirs(d, exist_ok=True)
    for old in ("2020-01-01_101010_1.mp4", "2099-01-01_101010_1.mp4"):
        open(os.path.join(d, old), "wb").write(b"\x00" * 900)
    api.blobs["v"] = MP4
    b.handle(msg(999, **VIDEO))
    left = files(d)
    assert "2020-01-01_101010_1.mp4" not in left and len(left) <= 2


def test_stranger_video_is_never_saved(tmp_path):
    b, api, d = shots(tmp_path, debug_shots={"enabled": True, "video": True})
    api.blobs["v"] = MP4
    b.handle(msg(555, **VIDEO))
    assert not os.path.isdir(d) or not files(d)

# -*- coding: utf-8 -*-
"""An audio file sent «as a file» (Voice Memos .m4a, .mp3) is taken like a voice message; the manager's own voice goes to
«Notes» when telegram.voice.notes_dir is set. All names and chats are TEST · FICTIONAL."""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tests"))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from test_bot_security import make, msg  # noqa: E402

import voice  # noqa: E402

M4A = {"file_id": "m1", "file_name": "New Recording 12.m4a", "mime_type": "audio/x-m4a", "file_size": 400_000}
MP3 = {"file_id": "m2", "file_name": "idea.mp3", "mime_type": "audio/mpeg", "file_size": 300_000}
PDF = {"file_id": "p1", "file_name": "plan.pdf", "mime_type": "application/pdf", "file_size": 3000}


def setup(tmp_path, monkeypatch, text="Купить плёнку для объекта, позвонить поставщику.", **vc):
    got = {}

    def fake_stt(path, **k):
        got["path"] = path
        return text
    monkeypatch.setattr(voice, "stt", fake_stt)
    b, api = make(tmp_path, voice={"enabled": True, "users": {}, **vc})
    api.download = lambda fid, dest: open(dest, "wb").write(b"OggS") and dest
    return b, api, got


def notes_of(folder):
    p = os.path.join(folder, "notes.json")
    return json.load(open(p, encoding="utf-8"))["notes"] if os.path.exists(p) else []


def test_audio_document_is_voice(tmp_path, monkeypatch):
    b, api, got = setup(tmp_path, monkeypatch)
    assert b.voice_media({"document": M4A}) is M4A
    assert b.voice_media({"document": MP3}) is MP3
    assert not b.voice_media({"document": PDF})
    assert b.audio_ext({"document": MP3}, MP3) == ".mp3"
    assert b.audio_ext({"voice": {"mime_type": "audio/mp4"}}, {"mime_type": "audio/mp4"}) == ".m4a"
    assert b.audio_ext({"voice": {"file_id": "v"}}, {"file_id": "v"}) == ".oga"


def test_manager_audio_file_goes_to_notes(tmp_path, monkeypatch):
    nd = str(tmp_path / "Zametki")
    b, api, got = setup(tmp_path, monkeypatch, notes_dir=nd)
    b.handle(msg(999, "", document=M4A))
    ns = notes_of(nd)
    assert len(ns) == 1 and "плёнку" in ns[0]["x"] and ns[0]["tags"] == ["voice"]
    assert ns[0]["t"].startswith("🎙 ") and "New Recording 12.m4a" in ns[0]["t"]
    assert got["path"].endswith(".m4a")
    assert "Notes" in api.to(999)[-1]["text"]


def test_manager_voice_without_notes_dir_stays_report(tmp_path, monkeypatch):
    b, api, got = setup(tmp_path, monkeypatch)
    b.handle(msg(999, "", voice={"file_id": "v", "duration": 5}))
    assert "Report saved" in api.to(999)[-1]["text"]
    assert not os.path.exists(tmp_path / "Zametki")


def test_team_member_audio_file_stays_report(tmp_path, monkeypatch):
    nd = str(tmp_path / "Zametki")
    b, api, got = setup(tmp_path, monkeypatch, notes_dir=nd, users={"4242": "Anna (TEST)"})
    b.handle(msg(4242, "", document=MP3))
    assert not notes_of(nd)                                       # only the manager's own voice goes to «Notes»
    assert "Report saved" in api.to(4242)[-1]["text"]


def test_stranger_audio_file_ignored(tmp_path, monkeypatch):
    nd = str(tmp_path / "Zametki")
    b, api, got = setup(tmp_path, monkeypatch, notes_dir=nd)
    b.handle(msg(555, "", document=M4A))
    assert not api.to(555) and not notes_of(nd) and "path" not in got


def test_too_big_audio_file(tmp_path, monkeypatch):
    nd = str(tmp_path / "Zametki")
    b, api, got = setup(tmp_path, monkeypatch, notes_dir=nd)
    b.handle(msg(999, "", document=dict(M4A, file_size=30 * 1024 * 1024)))
    assert "20 MB" in api.to(999)[-1]["text"] and "path" not in got


def test_manager_longer_limit_with_notes(tmp_path, monkeypatch):
    nd = str(tmp_path / "Zametki")
    b, api, got = setup(tmp_path, monkeypatch, notes_dir=nd)
    b.handle(msg(999, "", audio={"file_id": "a", "duration": 900, "mime_type": "audio/mpeg"}))   # 15 min: fine for notes
    assert len(notes_of(nd)) == 1
    b.handle(msg(999, "", audio={"file_id": "a", "duration": 1500}))                            # 25 min: too long
    assert "Max 20 min" in api.to(999)[-1]["text"]


def test_empty_transcript_no_note(tmp_path, monkeypatch):
    nd = str(tmp_path / "Zametki")
    b, api, got = setup(tmp_path, monkeypatch, text="", notes_dir=nd)
    b.handle(msg(999, "", document=M4A))
    assert not notes_of(nd)


def test_a_text_file_called_audio_never_reaches_the_speech_program(tmp_path, monkeypatch):
    """1.1.8: a playlist or a page named .m4a can make a media program ask another computer for a file. By the first bytes
    it is not a recording → removed before the speech program opens it."""
    b, api, got = setup(tmp_path, monkeypatch)
    api.download = lambda fid, dest: open(dest, "wb").write(b"#EXTM3U\nhttps://tracker.fictional.example/a.ts\n") and dest
    b.handle(msg(999, document=M4A))
    assert "path" not in got and "not an audio recording" in api.to(999)[-1]["text"]
    vdir = os.path.join(os.path.dirname(b.store.state_path), "voice")
    assert not os.path.isdir(vdir) or os.listdir(vdir) == []
    L = sys.modules[type(b).__module__].looks_like
    for head, yes in ((b"OggS", True), (b"ID3\x04", True), (b"\xff\xfb\x90\x00", True), (b"\x00\x00\x00\x1cftypM4A ", True), (b"fLaC", True),
                      (b"RIFF\x00\x00\x00\x00WAVE", True), (b"<svg", False), (b"<!DOCTYPE html>", False), (b"\xff\xd8\xff\xe0", False), (b"", False)):
        assert L("audio", head) is yes

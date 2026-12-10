"""0.81.2 — a voice message on a phone whose built-in recorder gives an empty file (seen on iPhone SE, iOS 15)."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
import team_chat as TC  # noqa: E402

WAV = b"RIFF" + (36 + 8).to_bytes(4, "little") + b"WAVEfmt " + b"\x10\x00\x00\x00\x01\x00\x01\x00\x11\x2b\x00\x00\x22\x56\x00\x00\x02\x00\x10\x00" + b"data\x08\x00\x00\x00" + b"\x01\x00" * 4


def test_wav_is_a_voice_message():
    assert TC.sniff(WAV) == "audio/wav" and TC.MIMES["audio/wav"] == ".wav"
    assert TC.sniff(b"RIFF\x00\x00\x00\x00AVI LIST" + b"\x00" * 20) == ""          # a film in the same container is not
    assert TC.sniff(b"RIFF\x00\x00\x00\x00WEBPVP8 " + b"\x00" * 20) == ""          # nor a picture


def test_page_has_three_ways_to_record():
    js = TC.CONV_JS
    assert "function WavRec(" in js and "function recCan()" in js and "'ft-rec'" in js
    assert "rec.start(1000)" in js and "rec.requestData()" in js                    # sound is collected in pieces and asked for before the stop
    assert "T.rec_retry" in js and "T.rec_dead" in js and "T.mic_busy" in js and "T.mic_none" in js
    stop = js[js.index("function recStop("):js.index("function recOff(")]
    assert "getTracks" not in stop                                                  # the microphone is released after the recording is assembled, not before
    assert "a[8]===0x57&&a[9]===0x41" in js and "b.slice(0,12)" in js               # the phone recognises its own WAV before encrypting it


def test_texts_in_three_languages():
    src = open(TC.__file__, encoding="utf-8").read()
    for key in ("mic_none=", "mic_busy=", "rec_nostart=", "rec_retry=", "rec_dead="):
        assert src.count(key) == 3, key
    assert "allow it for FLOKTRON in the settings" not in src                       # a web app has no line of its own in the phone settings
    assert src.count("Safari") >= 3


def test_field_shrinks_back_after_send():
    js = TC.CONV_JS                                                                 # the field grows while a long text is typed and returns to one line once it is sent
    assert js.count("tx.value='';tx.style.height='';") == 4 and js.count("tx.value='';") == 4   # the 4th: a private message kept for a person who has not opened the app yet


def test_recording_plays_on_every_phone():
    """0.89.6: an Android phone recorded Opus, which an iPhone with iOS 15 cannot play — AAC first, otherwise the page's own WAV."""
    js = TC.CONV_JS
    rm = js[js.index("function rmime("):js.index("function rtick(")]
    assert "audio/mp4;codecs=mp4a.40.2" in rm and "opus" not in rm and "webm" not in rm and "ogg" not in rm
    assert "Chrome|CriOS|FxiOS|Firefox|Android|SamsungBrowser" in rm                # plain audio/mp4 means AAC only in Safari
    assert "(!mt&&!pl)" in js[js.index("function recStart("):js.index("function recStop(")]   # no AAC → the page records WAV itself
    assert TC.MIMES["audio/webm"] == ".webm" and TC.MIMES["audio/ogg"] == ".ogg"    # recordings made before still open


def test_double_press_starts_one_recording():
    """0.92.3: two presses while the microphone was switching on started two recorders — both wrote into one file."""
    js = TC.CONV_JS
    rs = js[js.index("function recStart("):js.index("function recStop(")]
    assert rs.index("if(rec||recStart.b)return;recStart.b=1;") < rs.index("getUserMedia")   # the second press starts nothing
    assert rs.count("recStart.b=0") == 2                                                   # freed on success and on refusal
    assert "var r1=rec;" in rs and "if(rec===r1&&e.data&&e.data.size)rch.push(e.data)" in rs  # a stray recorder adds nothing

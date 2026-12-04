# -*- coding: utf-8 -*-
"""0.99.11: updates.channel — stable (default) tells only of stable releases, latest of every one; a security fix that
concerns this copy comes at once on both. TEST · FICTIONAL release notes, no network."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import update_check as U  # noqa: E402


def rel(v, body=""):
    return {"tag_name": "v" + v, "name": "FLOKTRON " + v + " — TEST", "body": body or "- TEST point"}


RELS = [rel("1.0.3"), rel("1.0.2", "Channel: stable\n- TEST stable point"), rel("1.0.1"), rel("1.0.0", "Channel: stable")]


def test_channel_setting():
    assert U.channel_of({}) == "stable" and U.channel_of({"channel": "LATEST"}) == "latest" and U.channel_of({"channel": "x"}) == "stable"


def test_stable_shows_only_stable_releases():
    news = U.newer_releases(RELS, "1.0.0")
    assert [n["version"] for n in news] == ["1.0.3", "1.0.2", "1.0.1"]
    st = U.for_channel(news, RELS, "stable", None)
    assert [n["version"] for n in st] == ["1.0.2"] and U.target(st, "stable") == "1.0.2"
    assert U.for_channel(news, RELS, "latest", None) == news and U.target(news, "latest") == "1.0.3"


def test_on_the_newest_stable_nothing_to_tell():
    news = U.newer_releases(RELS, "1.0.2")
    assert U.for_channel(news, RELS, "stable", None) == []


def test_security_fix_comes_at_once():
    rels = [rel("1.0.3", "Security: important — TEST hole; affects 1.0.0–1.0.2")] + RELS[1:]
    news = U.newer_releases(rels, "1.0.2")
    sec = U.sec_status(news, "1.0.2")
    assert sec and [n["version"] for n in U.for_channel(news, rels, "stable", sec)] == ["1.0.3"]


def test_no_stable_release_yet_works_like_latest():
    rels = [rel("1.0.3"), rel("1.0.2")]
    news = U.newer_releases(rels, "1.0.0")
    assert U.for_channel(news, rels, "stable", None) == news and U.target(news, "stable") == "1.0.3"

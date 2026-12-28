# -*- coding: utf-8 -*-
"""A page, a feed and a Word file from outside are read in one pass (scripts/safe_html.py). TEST · FICTIONAL — no network."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))


def test_a_page_a_feed_and_a_word_file_are_read_in_one_pass(tmp_path):
    import time
    import zipfile
    import meeting_notes
    import supply_watch
    assert supply_watch.page_text("<h1>A</h1><script x>var a='<b>';</script>&amp; 5 <svg></svg>EUR") == "A & 5 EUR"
    feed = "<rss><item><title><![CDATA[One &amp; two]]></title><link>https://a.test</link></item><item><title>B</title></item><item><title>C"
    assert supply_watch.parse_rss(feed) == [("One & two", "https://a.test", ""), ("B", "", "")]
    p = tmp_path / "a.docx"

    def docx(xml):
        with zipfile.ZipFile(p, "w", 8) as z:
            z.writestr("word/document.xml", xml)
        return meeting_notes._docx_text(p)
    assert docx('<w:p w:a="1"><w:r><w:t xml:space="preserve">Hello </w:t><w:tab/><w:t>you &amp; me</w:t></w:r></w:p><w:p><w:t>2</w:t></w:p>') == "Hello you & me\n2"
    t = time.time()
    for n in (20000, 200000):
        for one in ("<script>", "<svg ", "<", "<style></"):
            supply_watch.page_text(one * n)
        for one in ("<item>", "<item></item", "<item><title>"):
            supply_watch.parse_rss(one * n)
        supply_watch.parse_rss("<item>" + "<title>" * n + "</item>")
        for one in ("<w:p ", "<w:p>", "<w:p><w:t>"):
            docx(one * n)
        docx("<w:p>" + "<w:t " * n + "</w:p>")
    assert time.time() - t < 20

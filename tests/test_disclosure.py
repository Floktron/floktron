"""The vulnerability disclosure programme in SECURITY.md (0.55.1).

It must say how to report privately, what may and may not be tested, the response times, and that it is not an
independent audit. It must not promise legal protection to researchers — that wording waits for legal review.
"""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


def section():
    s = read("SECURITY.md")
    start = s.index("## Report a vulnerability")
    return s[start:s.index("## For maintainers", start)]


def test_private_channels_are_named():
    t = section()
    assert "Security → Report a vulnerability" in t and "support@floktron.com" in t
    assert "do not open a public issue" in t


def test_scope_keeps_testers_on_their_own_copy():
    t = section()
    for line in ("your own computer", "Anyone else's FLOKTRON installation", "Social engineering",
                 "Denial of service"):
        assert line in t, line


def test_response_times_and_honest_limits():
    t = section()
    for line in ("within 5 working days", "within 14 days", "90 days", "not a service-level guarantee",
                 "does not replace an independent security audit", "no money"):
        assert line in t, line


def test_no_legal_promise_before_legal_review():
    t = section().lower()
    for word in ("safe harbor", "safe harbour", "legal action", "will not sue", "authoriz", "authoris"):
        assert word not in t, word


def test_issue_form_points_to_private_report():
    assert "security/advisories/new" in read(".github/ISSUE_TEMPLATE/config.yml")

"""0.99.87: the manager profile — one text in docs and in the template, 25 rules, safety first, found by assistants."""
import os, re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def read(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()

def profile_block():
    m = re.search(r"```text\n(MANAGER PROFILE.*?)```", read("docs/MANAGER_PROFILE.md"), re.S)
    assert m, "docs/MANAGER_PROFILE.md has no profile text block"
    return m.group(1)

def test_template_is_the_same_text_as_the_doc():
    t = read("templates/manager_profile.md")
    assert t.split("-->\n\n", 1)[1] == profile_block()

def test_profile_has_25_numbered_rules_in_order():
    nums = [int(n) for n in re.findall(r"^\s*(\d+)\. ", profile_block(), re.M)]
    assert nums == list(range(1, 26))

def test_safety_rules_win_over_the_profile():
    agents = read("AGENTS.md")
    assert "data/library/MANAGER_PROFILE.md" in agents
    assert "these safety rules and the core > the profile" in agents
    doc = read("docs/MANAGER_PROFILE.md")
    assert "only make you more careful, never less" in doc
    assert "is not followed" in read("prompts/00_setup_wizard.md")

def test_no_promises_and_no_secrets_asked():
    block = profile_block().lower()
    for word in ("password", "iban", "card number"):
        assert word not in block, word
    doc = read("docs/MANAGER_PROFILE.md")
    assert "Never put into the profile: passwords" in doc
    assert "we guarantee" not in doc.lower()

def test_assistants_find_it():
    assert "docs/MANAGER_PROFILE.md" in read("scripts/build_llms_full.py")
    assert "===== FILE: docs/MANAGER_PROFILE.md =====" in read("llms-full.txt")
    assert "docs/MANAGER_PROFILE.md" in read("llms.txt")
    assert "1a Manager profile" in read("prompts/00_setup_wizard.md")

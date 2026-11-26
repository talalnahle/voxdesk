import importlib.util
from pathlib import Path

SPEC = importlib.util.spec_from_file_location(
    "scan_secrets", Path(__file__).resolve().parents[1] / "scripts" / "scan_secrets.py")


def load():
    m = importlib.util.module_from_spec(SPEC)
    SPEC.loader.exec_module(m)
    return m


def test_finds_key_phone_and_blocked_word(tmp_path):
    scan = load()
    (tmp_path / "a.py").write_text('KEY = "sk_' + "a1" * 15 + '"\n', encoding="utf-8")
    (tmp_path / "b.md").write_text("call me on +" + "46701234567\n", encoding="utf-8")
    (tmp_path / "c.txt").write_text("hello Zorblax\n", encoding="utf-8")
    hits = scan.scan([tmp_path / "a.py", tmp_path / "b.md", tmp_path / "c.txt"], blocklist=["zorblax"])
    kinds = sorted(h[2] for h in hits)
    assert kinds == ["API key", "blocked word", "phone number"]


def test_placeholders_are_fine(tmp_path):
    scan = load()
    (tmp_path / "ok.md").write_text("Use +46 70 174 06 50 or sk_… as examples. +15550100\n", encoding="utf-8")
    assert scan.scan([tmp_path / "ok.md"], blocklist=[]) == []

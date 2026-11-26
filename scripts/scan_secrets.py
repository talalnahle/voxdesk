"""Fail if anything private is about to be published: API keys, real phone numbers, or words
from scan_blocklist.txt (your own name, numbers, contacts; that file is git-ignored).

    python scripts/scan_secrets.py            # scans the files git would publish
"""
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PATTERNS = [
    ("API key", re.compile(r"\bsk_[A-Za-z0-9]{20,}")),
    ("API key", re.compile(r"\bxi-api-key\s*[:=]\s*['\"][A-Za-z0-9_]{16,}")),
    ("phone number", re.compile(r"\+\d{9,15}\b")),
    ("e-mail", re.compile(r"[A-Za-z0-9._%+-]+@(?!users\.noreply\.github\.com|anthropic\.com)"
                          r"[A-Za-z0-9.-]+\.(com|se|net|org|lb)\b")),
]


def tracked_files():
    out = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard"],
                         cwd=ROOT, capture_output=True, text=True).stdout
    return [ROOT / f for f in out.splitlines() if f]


def scan(files, blocklist):
    hits = []
    words = [w.strip().lower() for w in blocklist if w.strip()]
    for f in files:
        try:
            text = Path(f).read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for n, line in enumerate(text.splitlines(), 1):
            for kind, rx in PATTERNS:
                if rx.search(line):
                    hits.append((str(f), n, kind))
            low = line.lower()
            for w in words:
                if w in low:
                    hits.append((str(f), n, "blocked word"))
    return hits


def main():
    bl = ROOT / "scan_blocklist.txt"
    blocklist = bl.read_text(encoding="utf-8").splitlines() if bl.exists() else []
    files = [f for f in tracked_files() if f.name != "scan_blocklist.txt"]
    hits = scan(files, blocklist)
    for f, n, kind in hits:
        print(f"{kind}: {Path(f).relative_to(ROOT)}:{n}")
    print("clean" if not hits else f"{len(hits)} problem(s): fix them before publishing")
    sys.exit(1 if hits else 0)


if __name__ == "__main__":
    main()

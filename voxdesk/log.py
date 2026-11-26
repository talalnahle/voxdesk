"""One log for the app: %APPDATA%\\VoxDesk\\logs\\voxdesk.log (+ recent events for the UI)."""
import collections
import threading
from datetime import datetime

from . import paths

RECENT = collections.deque(maxlen=200)
_lock = threading.Lock()


def say(text: str) -> None:
    line = f"[{datetime.now():%H:%M:%S}] {text}"
    with _lock:
        RECENT.append(line)
        try:
            with open(paths.logs_dir() / "voxdesk.log", "a", encoding="utf-8") as f:
                f.write(line + "\n")
        except OSError:
            pass
    try:
        print(line, flush=True)
    except Exception:
        pass


def last() -> str:
    return RECENT[-1] if RECENT else ""

"""Where VoxDesk keeps the user's data (never inside the repo)."""
import os
import sys
from pathlib import Path


def data_dir() -> Path:
    base = os.environ.get("VOXDESK_DATA") or os.path.join(
        os.environ.get("APPDATA", str(Path.home())), "VoxDesk")
    p = Path(base)
    p.mkdir(parents=True, exist_ok=True)
    return p


def _sub(name: str) -> Path:
    p = data_dir() / name
    p.mkdir(exist_ok=True)
    return p


def calls_dir() -> Path:
    return _sub("calls")


def logs_dir() -> Path:
    return _sub("logs")


def jobs_dir() -> Path:
    return _sub("jobs")


def resource(*parts: str) -> Path:
    """A file shipped with the app (works from source and from the PyInstaller build)."""
    root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return root.joinpath("voxdesk", *parts)

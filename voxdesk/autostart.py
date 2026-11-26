"""Start VoxDesk with Windows (per user: HKCU\\...\\Run, no admin rights needed)."""
import sys
import winreg
from pathlib import Path

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
NAME = "VoxDesk"


def default_command() -> str:
    """How to launch this install: the .exe when packaged, pythonw -m voxdesk from source."""
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" --minimized'
    pyw = Path(sys.executable).with_name("pythonw.exe")
    launcher = Path(__file__).resolve().parent.parent / "VoxDesk.pyw"
    return f'"{pyw}" "{launcher}" --minimized'


def enable(cmd: str, name: str = NAME) -> None:
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
        winreg.SetValueEx(k, name, 0, winreg.REG_SZ, cmd)


def disable(name: str = NAME) -> None:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
            winreg.DeleteValue(k, name)
    except FileNotFoundError:
        pass


def command(name: str = NAME):
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            return winreg.QueryValueEx(k, name)[0]
    except FileNotFoundError:
        return None


def is_enabled(name: str = NAME) -> bool:
    return command(name) is not None

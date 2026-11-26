"""
Control cellular calls through Microsoft Phone Link (the phone is paired over Bluetooth,
so call audio goes through the PC).

Seen on Phone Link 1.26101 (English UI):
  ringing : Windows notification, window "New notification" (ShellExperienceHost) with texts
            "Incoming Call", "<phone> • via Phone Link" and buttons "Accept on PC", "Message", "Decline"
  in call : a small "Phone Link" window with text "00:05 - Call on PC" and buttons
            "Mute", "Keypad", "Hold call", "End"
  dialer  : main "Phone Link" window, tab "Calls (Ctrl+4)", box "Search contacts", button "Call"
"""
import re
import subprocess
import time

import uiautomation as auto

auto.SetGlobalSearchTimeout(1)
PRIVATE = "Private number"
TIMER = re.compile(r"\d\d[:∶]\d\d")
SKIP = re.compile(r"(?i)^(incoming call|calls|accept on pc|message|decline|phone link|call on pc|"
                  r"mute|keypad|hold call|end|minimi[sz]e|maximi[sz]e|close|unmute)$|via phone link|"
                  r"\d\d[:∶]\d\d")


def _pids(pattern):
    out = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, text=True, encoding="mbcs", errors="replace", creationflags=0x08000000).stdout
    return {int(r.split('","')[1]) for r in out.splitlines() if re.search(pattern, r, re.I)}


def _walk(win, depth=12):
    try:
        for c, _ in auto.WalkControl(win, maxDepth=depth):
            yield c
    except Exception:
        return


def _texts(win, only_text=False):
    out = []
    for c in _walk(win):
        try:
            if only_text and c.ControlTypeName != "TextControl":
                continue
            n = (c.Name or "").replace("\xa0", " ").strip()
            if n and not 0xE000 <= ord(n[0]) <= 0xF8FF and n not in out and len(n) < 120:
                out.append(n)
        except Exception:
            pass
    return out


def _button(win, pattern):
    for c in _walk(win):
        try:
            if c.ControlTypeName == "ButtonControl" and re.fullmatch(pattern, (c.Name or "").strip()):
                return c
        except Exception:
            pass
    return None


def _press(ctrl):
    try:
        ctrl.GetInvokePattern().Invoke()
        return True
    except Exception:
        pass
    try:
        ctrl.Click(simulateMove=False)
        return True
    except Exception:
        return False


def _people(texts):
    return [t for t in texts if not SKIP.search(t)]


# ---------------------------------------------------------------- incoming
def incoming():
    """Return (toast, caller) while a Phone Link call is ringing, else None."""
    shell = _pids(r"ShellExperienceHost")
    for w in auto.GetRootControl().GetChildren():
        try:
            if w.ProcessId not in shell or w.Name != "New notification":
                continue
            texts = _texts(w)
            if "Incoming Call" in texts and any("via Phone Link" in t for t in texts):
                people = _people(_texts(w, only_text=True))
                if people and re.search(r"(?i)private|unknown|withheld|dold|okänd", people[0]):
                    return w, PRIVATE
                return w, (people[0] if people else PRIVATE)
        except Exception:
            pass
    return None


def accept(toast):
    btn = _button(toast, r"Accept on PC")
    return _press(btn) if btn else False


# ---------------------------------------------------------------- in call
def _call_window():
    pids = _pids(r"PhoneExperienceHost|YourPhone|PhoneLink")
    for w in auto.GetRootControl().GetChildren():
        try:
            if w.ProcessId not in pids or w.Name != "Phone Link":
                continue
            # the call panel is a small window of its own, or sits inside the main window
            # (calls placed from the PC); a native search finds the End button in both
            if auto.ButtonControl(searchFromControl=w, Name="End", searchDepth=25).Exists(0, 0):
                return w
        except Exception:
            pass
    return None


def in_call():
    return _call_window() is not None


def caller():
    """Name or number shown in the call window (for the transcript)."""
    w = _call_window()
    people = _people(_texts(w, only_text=True)) if w else []
    return people[0] if people else ""


def _status(w):
    """The '00:20 - Call on mobile device' / '00:05 - Call on PC' line, or ''."""
    t = auto.TextControl(searchFromControl=w, RegexName=r".*\d\d[:∶]\d\d.*Call on.*", searchDepth=25)
    return t.Name if t.Exists(0, 0) else ""


def connected():
    """True once the timer runs (other side answered)."""
    w = _call_window()
    return bool(w) and bool(_status(w))


def window_report():
    """Buttons + texts of the call window (logged, to see the audio state on outbound calls)."""
    w = _call_window()
    if not w:
        return "no call window"
    tr = auto.ButtonControl(searchFromControl=w, RegexName=r"(?i).*transfer.*", searchDepth=25)
    return f"status='{_status(w)}' transfer-button={tr.Name if tr.Exists(0, 0) else 'none'}"


def audio_to_pc():
    """Calls placed from the PC can keep their audio on the phone: press the
    'audio to PC' type button if the call window offers one. Returns what it did."""
    w = _call_window()
    if not w:
        return "no call window"
    for attempt in range(3):
        if "Call on PC" in _status(w):
            return "audio on PC" + (" (after transfer)" if attempt else " already")
        btn = auto.ButtonControl(searchFromControl=w, RegexName=r"(?i)transfer to (pc|computer).*",
                                 searchDepth=25)
        if not btn.Exists(0, 0):
            time.sleep(1)
            continue
        if not _press(btn):
            try:
                btn.Click(simulateMove=False)
            except Exception:
                pass
        time.sleep(2)
    return f"audio state: '{_status(w)}'"


def end_call(tries=4):
    for _ in range(tries):
        w = _call_window()
        if not w:
            return True
        btn = auto.ButtonControl(searchFromControl=w, Name="End", searchDepth=25)
        if btn.Exists(0, 0) and not _press(btn):
            try:
                btn.Click(simulateMove=False)
            except Exception:
                pass
        time.sleep(1.5)
    return not in_call()


# ---------------------------------------------------------------- outbound
def _main_window():
    pids = _pids(r"PhoneExperienceHost|YourPhone|PhoneLink")
    for w in auto.GetRootControl().GetChildren():
        try:
            if w.ProcessId in pids and w.Name == "Phone Link" and not _button(w, r"End"):
                return w
        except Exception:
            pass
    return None


def dial(number, timeout=15):
    """Open Phone Link > Calls, type the number and press Call."""
    import os
    if not _main_window():
        os.startfile(r"shell:AppsFolder\Microsoft.YourPhone_8wekyb3d8bbwe!App")
    end = time.time() + timeout
    while time.time() < end:
        win = _main_window()
        if win:
            break
        time.sleep(1)
    else:
        return False
    try:
        win.SetActive()
    except Exception:
        pass
    tab = next((c for c in _walk(win, 18) if c.ControlTypeName == "TabItemControl"
                and (c.Name or "").startswith("Calls")), None)
    if tab:
        try:
            tab.GetSelectionItemPattern().Select()
        except Exception:
            _press(tab)
        time.sleep(2)
    box = next((c for c in _walk(win, 25) if c.ControlTypeName == "EditControl"
                and (c.Name or "") == "Search contacts"), None)
    if not box:
        return False
    box.Click(simulateMove=False)
    time.sleep(0.3)
    auto.SendKeys("{Ctrl}a{Del}", waitTime=0.2)
    digits = re.sub(r"[^\d+]", "", number)
    auto.SendKeys(digits, interval=0.03, waitTime=0.6)
    auto.SendKeys("{Enter}", waitTime=0.5)          # pick the number / first suggestion
    tail = re.sub(r"\D", "", digits)[-6:]
    for attempt in range(2):
        # wait until the dial panel on the right shows the number (else Call does nothing)
        for _ in range(10):
            shown = [re.sub(r"\D", "", t) for t in _texts(win, only_text=True)]
            if any(s.endswith(tail) for s in shown if len(s) >= 6):
                break
            time.sleep(0.5)
        call = next((c for c in _walk(win, 25) if c.ControlTypeName == "ButtonControl"
                     and (c.AutomationId or "") == "ButtonCall"), None)
        if not call:
            return False
        try:
            call.Click(simulateMove=False)          # real click (Invoke is ignored here)
        except Exception:
            _press(call)
        for _ in range(8):                          # a call window should open
            time.sleep(0.5)
            if _call_window():
                return True
    return False

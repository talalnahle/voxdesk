"""
Control WhatsApp Desktop calls through Windows UI Automation.

Seen on WhatsApp Desktop 2.2645 (English UI):
  incoming : top-level window "Voice call" with TextControl <caller name> and button "Accept call"
  in call  : same window with a timer text and button "End call"
"""
import os
import re
import subprocess
import time

import uiautomation as auto

auto.SetGlobalSearchTimeout(1)
CALL_WINDOW = "Voice call"
SKIP_TEXT = {"WhatsApp", "Voice call", "Accept", "End-to-end encrypted"}


def _wa_pids():
    out = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, text=True, encoding="mbcs", errors="replace", creationflags=0x08000000).stdout
    return {int(r.split('","')[1]) for r in out.splitlines() if "whatsapp" in r.lower()}


import ctypes
from ctypes import wintypes

_user32 = ctypes.windll.user32
WM_CLOSE = 0x0010


def _call_hwnds():
    """Call windows found with plain Win32 (works even when WhatsApp's UI Automation stops
    answering, which happens right after a call ends on the agent's side)."""
    pids, found = _wa_pids(), []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def cb(hwnd, _):
        pid = wintypes.DWORD()
        _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value in pids and _user32.IsWindowVisible(hwnd):
            buf = ctypes.create_unicode_buffer(256)
            _user32.GetWindowTextW(hwnd, buf, 256)
            if buf.value == CALL_WINDOW:
                found.append(hwnd)
        return True

    _user32.EnumWindows(cb, 0)
    return found


def _call_windows():
    out = []
    for hwnd in _call_hwnds():
        try:
            out.append(auto.ControlFromHandle(hwnd))
        except Exception:
            pass
    return out


def _button(win, pattern, tries=3):
    for attempt in range(tries):
        try:
            for c, _ in auto.WalkControl(win, maxDepth=8):
                try:
                    if c.ControlTypeName == "ButtonControl" and \
                            re.fullmatch(pattern, c.Name.replace("\xa0", " ")):
                        return c
                except Exception:
                    pass
            return None
        except Exception:            # UI Automation busy (COMError): wait and walk again
            time.sleep(0.7)
    return None


def _caller_name(win):
    for c, d in auto.WalkControl(win, maxDepth=8):
        try:
            name = (c.Name or "").strip()
            if (c.ControlTypeName == "TextControl" and name and name not in SKIP_TEXT
                    and not 0xE000 <= ord(name[0]) <= 0xF8FF  # icon-font glyphs
                    and not re.fullmatch(r"[\d∶:]+", name)
                    and "encrypted" not in name):
                return name
        except Exception:
            pass
    return "unknown"


def incoming():
    """Return (window, caller_name) if a WhatsApp call is ringing, else None."""
    for w in _call_windows():
        if _button(w, r"Accept call"):
            return w, _caller_name(w)
    return None


def window_texts(win):
    """All control names in the call window (logged so group-call wording can be checked)."""
    out = []
    for c, _ in auto.WalkControl(win, maxDepth=8):
        try:
            name = (c.Name or "").replace("\xa0", " ").strip()
            if name and not 0xE000 <= ord(name[0]) <= 0xF8FF and name not in out:
                out.append(name)
        except Exception:
            pass
    return out


def is_group_call(win):
    """A group call shows the group name / 'Group call' / participants instead of one person."""
    try:
        if re.search(r"(?i)group|participants|مجموعة|grupp", win.Name or ""):
            return True
    except Exception:
        pass
    return any(re.search(r"(?i)\bgroup\b|participants|members|مجموعة|grupp|\d+ (people|others)", t)
               for t in window_texts(win))


def accept(win):
    btn = _button(win, r"Accept call")
    return _press(btn) if btn else False


def ensure_audio(mic="CABLE Output"):
    """In an active call: make sure WhatsApp's microphone is the virtual cable.
    (Speaker stays on the default communications device = Realtek, which works.)"""
    win = next(iter(_call_windows()), None)
    if win:
        _full_view(win)
    report = []
    for want in (mic,):
        btn = _button(win, r"Audio settings|Device settings") if win else None
        if not btn:
            return "audio settings button not found"
        _click(btn)
        time.sleep(1.0)
        items = [c for c, _ in auto.WalkControl(win, maxDepth=25)
                 if c.ControlTypeName == "MenuItemControl" and want in (c.Name or "")]
        if not items:
            report.append(f"{want}: not offered")
        elif items[0].Name.strip().startswith("Selected Device"):
            report.append(f"{want}: already set")
        else:
            items[0].Click(simulateMove=False)
            report.append(f"{want}: switched")
            time.sleep(0.8)
        auto.SendKeys("{Esc}")          # close the menu if still open
        time.sleep(0.5)
    return ", ".join(report)


def in_call():
    """A call window that is not ringing = an active call. The window can shrink to a
    mini view (no 'End call' button), so don't rely on that button."""
    hwnds = _call_hwnds()
    if not hwnds:
        return False
    try:
        return any(not _button(w, r"Accept call") for w in _call_windows()) or not _call_windows()
    except Exception:
        return True          # a call window exists but can't be read: treat as in call


def _press(ctrl):
    """Press a button without needing it on screen (works when the window is minimized
    or hidden); fall back to a mouse click."""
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


def _restore(win):
    """Un-minimize the call window and bring it to the front with plain Win32
    (a minimized WebView window gives its buttons a zero size, so they can't be pressed)."""
    try:
        hwnd = win.NativeWindowHandle
        if _user32.IsZoomed(hwnd) or _user32.IsIconic(hwnd):
            _user32.ShowWindow(hwnd, 9)                  # SW_RESTORE (leave full screen / minimized)
            time.sleep(0.5)
        _user32.ShowWindow(hwnd, 1)                      # SW_SHOWNORMAL
        # medium size: full screen and the small mini view both hide the End call button
        sw, sh = _user32.GetSystemMetrics(0), _user32.GetSystemMetrics(1)
        w, h = int(sw * 0.32), int(sh * 0.62)           # ~ the size a title-bar double-click gives
        _user32.MoveWindow(hwnd, (sw - w) // 2, (sh - h) // 2, w, h, True)
        _user32.keybd_event(0x12, 0, 0, 0)               # Alt tap: lets us take the foreground
        _user32.keybd_event(0x12, 0, 2, 0)
        _user32.SetForegroundWindow(hwnd)
        _user32.BringWindowToTop(hwnd)
    except Exception:
        pass
    time.sleep(1.0)


def _wake_controls(win):
    """WhatsApp hides the call buttons in the big call view until the mouse moves over it:
    move the mouse across the window so they show up."""
    try:
        r = win.BoundingRectangle
        # an empty spot: left part of the window, a bit below the title bar
        # (not the middle = avatar/name, not the bottom = the call buttons)
        x, y = r.left + r.width() // 8, r.top + int(r.height() * 0.30)
        for dx in (0, 15, 30):
            _user32.SetCursorPos(x + dx, y)
            time.sleep(0.1)
        _user32.mouse_event(0x0002, 0, 0, 0, 0)          # left down
        _user32.mouse_event(0x0004, 0, 0, 0, 0)          # left up: one real click
    except Exception:
        pass
    time.sleep(0.8)


def _visible(ctrl):
    try:
        r = ctrl.BoundingRectangle
        return r.width() > 0 and r.height() > 0
    except Exception:
        return False


def _click(ctrl):
    """Real mouse click on a button that is on screen (Invoke is a silent no-op when the
    window is minimized)."""
    if _visible(ctrl):
        try:
            ctrl.Click(simulateMove=False)
            return True
        except Exception:
            pass
    return _press(ctrl)


def _full_view(win):
    """Restore the call window so its buttons are on screen; expand a mini view if needed."""
    btn = _button(win, r"End call", tries=1)
    if btn and _visible(btn):
        return
    _restore(win)
    _wake_controls(win)
    btn = _button(win, r"End call", tries=1)
    if btn and _visible(btn):
        return
    mx = _button(win, r"Maximi[sz]e")
    if mx:
        _click(mx)
        time.sleep(1.2)


LAST_HANGUP = []      # what end_call saw, for the log


def end_call(tries=4):
    """Hang up: restore the call window, click End call with the mouse, and check the
    call window is really gone. Returns True on success."""
    LAST_HANGUP.clear()
    for n in range(tries):
        if not _call_hwnds():
            return True
        for w in _call_windows():
            try:
                _full_view(w)                     # medium size + one click so the buttons show
                btn = _button(w, r"End call", tries=1) or _button(w, r"Decline call", tries=1)
                if btn and not _visible(btn):     # hidden again: one more click on empty space
                    _wake_controls(w)
                    btn = _button(w, r"End call", tries=1) or btn
                LAST_HANGUP.append(f"try {n + 1}: button={'yes' if btn else 'no'} "
                                   f"on-screen={_visible(btn) if btn else '-'} "
                                   f"clicked={_click(btn) if btn else '-'}")
                if not btn and n == tries - 1:
                    LAST_HANGUP.append(f"window: {window_texts(w)[:25]}")
            except Exception as e:
                LAST_HANGUP.append(f"try {n + 1}: {e}")
        time.sleep(1.5)
    return not _call_hwnds()


def _main_window():
    pids = _wa_pids()
    for w in auto.GetRootControl().GetChildren():
        try:
            if w.ProcessId in pids and w.Name != CALL_WINDOW:
                return w
        except Exception:
            pass
    return None


# ---------------------------------------------------------------- open the RIGHT chat
# The chat header has a button "Contact info <title>"; the message box is "Type a message to <title>".
# A deep link can be slow or fail (unknown number), so we never act until the open chat is confirmed.

def chat_title(win=None):
    win = win or _main_window()
    if not win:
        return None
    try:
        b = auto.ButtonControl(searchFromControl=win, RegexName=r"^Contact info .*", searchDepth=40)
        if b.Exists(0, 0):
            return b.Name[len("Contact info "):].replace("\xa0", " ").strip()
    except Exception:
        pass
    return None


def chat_matches(title, number, names=(), self_chat=False) -> bool:
    if not title:
        return False
    digits = re.sub(r"\D", "", number)[-8:]
    if digits and len(digits) >= 6 and digits in re.sub(r"\D", "", title):
        return True
    low = title.lower()
    if any(n and n.strip().lower() == low for n in names):
        return True
    return self_chat and low.endswith("(you)")


def box_belongs(box_name, title) -> bool:
    """The message box is named "Type a message to <title>" (without the " (You)" of your own chat)."""
    if not title:
        return True
    name = (box_name or "").replace(" ", " ").strip()
    t = re.sub(r"\s*\(you\)\s*$", "", title, flags=re.I).strip()
    return name.endswith(t)


def chat_confirmed(before, after, number, names=(), self_chat=False) -> bool:
    """The chat open after the deep link is the target: it changed, or it matches the target."""
    if not after:
        return False
    return after != before or chat_matches(after, number, names, self_chat)


PHONE_TEXT = re.compile(r"\+[\d \-]{8,}")


def _drawer_close(win):
    """The Close button of the contact-info panel (never the window's own Close)."""
    top = win.BoundingRectangle.top
    for c, _ in auto.WalkControl(win, maxDepth=45):
        try:
            if (c.ControlTypeName == "ButtonControl" and (c.Name or "") == "Close"
                    and (c.AutomationId or "") != "Close" and c.BoundingRectangle.top > top + 60
                    and c.BoundingRectangle.width() > 0):
                return c
        except Exception:
            pass
    return None


def chat_number_matches(win, number) -> bool:
    """Open 'Contact info' for the open chat and check its phone number, then close the panel.
    Used when the chat title alone (a saved name) can't prove which number it is."""
    want = re.sub(r"\D", "", number)[-8:]
    btn = auto.ButtonControl(searchFromControl=win, RegexName=r"^Contact info .*", searchDepth=40)
    if len(want) < 6 or not btn.Exists(0, 0):
        return False
    _press(btn)
    found = False
    end = time.time() + 4
    while time.time() < end and not found:
        time.sleep(0.5)
        for c, _ in auto.WalkControl(win, maxDepth=45):
            try:
                n = (c.Name or "").replace("\xa0", " ").strip()
                if c.ControlTypeName == "TextControl" and PHONE_TEXT.fullmatch(n) \
                        and re.sub(r"\D", "", n).endswith(want):
                    found = True
                    break
            except Exception:
                pass
    close = _drawer_close(win)
    if close:
        _press(close)
        time.sleep(0.4)
    return found


def open_chat(number, names=(), self_chat=False, timeout=20):
    """Open the chat for `number` and return the main window once it is confirmed, else None."""
    win = _main_window()
    before = chat_title(win)
    os.startfile(f"whatsapp://send?phone={re.sub(r'[^0-9]', '', number)}")
    end = time.time() + timeout
    while time.time() < end:
        time.sleep(1)
        win = _main_window()
        after = chat_title(win)
        if chat_confirmed(before, after, number, names, self_chat):
            return win
        if after and after == before and time.time() > end - timeout + 3:
            # still the same chat: maybe it IS the target (saved under a name) - check its number
            return win if chat_number_matches(win, number) else None
    return None


def dial(number, names=(), timeout=20):
    """Open the chat for `number` (confirmed) and press its Voice call button."""
    win = open_chat(number, names, timeout=timeout)
    if not win:
        return False
    btn = auto.ButtonControl(searchFromControl=win, Name="Voice call", searchDepth=40)
    if not btn.Exists(2, 0.3):
        return False
    _click(btn)
    time.sleep(1.5)
    # some versions open a small menu: Voice call / Video call
    if not _call_hwnds():
        item = auto.MenuItemControl(searchFromControl=win, Name="Voice call", searchDepth=40)
        if item.Exists(1, 0.3):
            _click(item)
    return True


def send_message(number, text, names=(), self_chat=False, timeout=20):
    """Open the chat with `number` (confirmed), type `text` and press Enter."""
    win = open_chat(number, names, self_chat, timeout)
    if not win:
        return False
    title = chat_title(win)
    box = auto.EditControl(searchFromControl=win, RegexName=r"^Type a message.*", searchDepth=45)
    if not box.Exists(3, 0.3) or not box_belongs(box.Name, title):
        return False                              # the box belongs to another chat: don't paste
    try:
        old_clip = auto.GetClipboardText()
    except Exception:
        old_clip = None
    box.Click(simulateMove=False)
    time.sleep(0.3)
    auto.SetClipboardText(text)
    auto.SendKeys("{Ctrl}v", waitTime=0.5)
    time.sleep(0.8)
    auto.SendKeys("{Enter}", waitTime=0.5)
    time.sleep(0.5)
    auto.SetClipboardText(old_clip if old_clip is not None else "")   # don't leave the transcript there
    return True


def call_connected():
    """True once the call window shows the running timer (the other side answered)."""
    for w in _call_windows():
        for c, _ in auto.WalkControl(w, maxDepth=8):
            try:
                if c.ControlTypeName == "TextControl" and re.fullmatch(r"\d\d[∶:]\d\d", c.Name.strip()):
                    return True
            except Exception:
                pass
    return False

"""The VoxDesk service: listens for calls and places calls, one at a time."""
import re
import subprocess
import threading
import time
from datetime import datetime

from . import config, paths, prompts, secrets
from .log import last, say

NO_WINDOW = 0x08000000
WHATSAPP_APP = r"shell:AppsFolder\5319275A.WhatsAppDesktop_cv1g1gvanyjgm!App"


_LANG_CACHE = {}


def _wa_english() -> bool:
    """VoxDesk finds WhatsApp's buttons by their English names: check the UI language."""
    import uiautomation as auto
    from .engine import whatsapp as wa
    with auto.UIAutomationInitializerInThread():
        win = wa._main_window()
        if not win:
            return True                       # nothing to judge yet (window still starting)
        return auto.EditControl(searchFromControl=win, Name="Search or start a new chat",
                                searchDepth=40).Exists(0, 0)


def _whatsapp_line(apps: str) -> str:
    if "whatsapp" not in apps:
        return "not running"
    now = time.time()
    if now - _LANG_CACHE.get("t", 0) > 30:     # checked at most every 30 s
        try:
            _LANG_CACHE.update(t=now, ok=_wa_english())
        except Exception:
            _LANG_CACHE.update(t=now, ok=True)
    return "running" if _LANG_CACHE.get("ok", True) else "not English"


class BusyError(Exception):
    pass


def _running_apps() -> str:
    try:
        return subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, text=True,
                              encoding="mbcs", errors="replace", creationflags=NO_WINDOW).stdout.lower()
    except Exception:
        return ""


class Service:
    def __init__(self):
        self.running = False
        self._stop = threading.Event()
        self._thread = None
        self._busy = threading.Lock()
        self._state = threading.RLock()      # guards start/stop
        self.current = ""                     # what the busy call is

    # ---------------------------------------------------------------- state
    def ready(self):
        cfg = config.load()
        if not secrets.get_key():
            return False, "Add your ElevenLabs API key in Setup."
        if not cfg.get("agent_id"):
            return False, "Create your agent in Setup."
        return True, ""

    def status(self):
        cfg = config.load()
        apps = _running_apps()
        ok, why = self.ready()
        return {
            "running": self.running,
            "ready": ok, "needs": why,
            "busy": self._busy.locked(), "current": self.current,
            "mode": cfg["inbound"]["mode"],
            "lines": {"whatsapp": _whatsapp_line(apps),
                      "cellular": "running" if "phoneexperiencehost" in apps else "not running"},
            "last_event": last(),
        }

    def set_running(self, on: bool):
        self.start() if on else self.stop()

    def start(self):
        with self._state:
            if self.running:
                return
            ok, why = self.ready()
            if not ok:
                say(f"service not started: {why}")
                raise RuntimeError(why)
            from .engine import audio
            if "whatsapp" not in _running_apps():   # the WhatsApp line needs WhatsApp Desktop open
                try:
                    import os
                    os.startfile(WHATSAPP_APP)
                except OSError:
                    say("WhatsApp Desktop is not installed (only Phone Link calls will work).")
            try:
                for p in audio.check_setup()[2]:
                    say("AUDIO SETUP: " + p)
            except Exception as e:
                say(f"AUDIO SETUP: could not check the audio devices ({e})")
            # every run gets its own stop event, so an old listener that is still busy
            # (in a call, or waiting rings) exits instead of running next to the new one
            self._stop = threading.Event()
            self.running = True
            self._thread = threading.Thread(target=self._listen_thread, args=(self._stop,), daemon=True)
            self._thread.start()
            say("Service on: listening for WhatsApp and Phone Link calls.")

    def stop(self):
        with self._state:
            if self.running:
                self.running = False
                self._stop.set()
                say("Service off.")

    def set_mode(self, mode):
        cfg = config.load()
        cfg["inbound"]["mode"] = mode
        config.save(cfg)
        say(f"Answer mode: {mode}")

    # ---------------------------------------------------------------- calls
    def _take(self, label, answer, *args):
        """Hold the one-call lock from the moment we decide to answer (before waiting rings),
        so no outbound call can start meanwhile. `answer()` returns (call function, args) once
        the call is accepted, or None if the ring went away."""
        if not self._busy.acquire(blocking=False):
            say(f"{label}: left ringing, another call is in progress")
            return False
        self.current = label
        try:
            todo = answer(*args)
            if todo:
                fn, fargs = todo
                fn(*fargs)
            return True
        finally:
            self.current = ""
            self._busy.release()

    def place_call(self, channel, number, task):
        ok, why = self.ready()
        if not ok:
            raise RuntimeError(why)
        if not self._busy.acquire(blocking=False):      # taken here, released by the worker
            raise BusyError("busy")
        self.current = f"outbound {channel} {number}"
        from .engine import calls

        def worker():
            try:
                import uiautomation as auto
                with auto.UIAutomationInitializerInThread():
                    fn = calls.place_whatsapp_call if channel == "whatsapp" else calls.place_cellular_call
                    fn(config.load(), number, task)
            except calls.CallError as e:
                say(f"call to {number} failed: {e}")
            except Exception as e:
                say(f"call to {number} failed: {e}")
            finally:
                self.current = ""
                self._busy.release()

        threading.Thread(target=worker, daemon=True).start()
        return {"started": True, "channel": channel, "number": number}

    def _listen_thread(self, stop):
        import uiautomation as auto
        with auto.UIAutomationInitializerInThread():
            self._listen(stop)

    def _listen(self, stop):
        from .engine import calls
        from .engine import phonelink as pl
        from .engine import whatsapp as wa
        from .engine.lines import find_contact, should_take
        wa_seen = cell_seen = False
        while not stop.is_set():
            try:
                cfg = config.load()
                wait = cfg["inbound"].get("ring_seconds_before_answer", 4)
                busy = self._busy.locked()

                ring = None if busy else wa.incoming()
                if not ring:
                    wa_seen = False if not busy else wa_seen
                elif not wa_seen:
                    wa_seen = True
                    win, caller = ring
                    contact = find_contact(cfg, wa_name=caller)
                    group = wa.is_group_call(win)
                    take = should_take(cfg, contact) and not (group and not cfg["inbound"].get("answer_groups"))
                    who = contact["name"] if contact else caller
                    say(f"WhatsApp {'group ' if group else ''}call from {who} -> "
                        f"{'agent answers' if take else 'left ringing'}")
                    if take:
                        def answer_wa(cfg=cfg, who=who, contact=contact):
                            if stop.wait(wait):
                                return None
                            ring2 = wa.incoming()
                            if not (ring2 and wa.accept(ring2[0])):
                                return None
                            task = (contact or {}).get("task") or cfg["inbound"]["default_task"]
                            return calls.handle_call, (cfg, "whatsapp", "inbound", who, task,
                                                       prompts.greeting(cfg))
                        self._take(f"inbound WhatsApp {who}", answer_wa)

                busy = self._busy.locked()
                ring = None if busy else pl.incoming()
                if not ring:
                    cell_seen = False if not busy else cell_seen
                elif not cell_seen:
                    cell_seen = True
                    _, number = ring
                    contact = find_contact(cfg, number=number) or find_contact(cfg, wa_name=number)
                    take = should_take(cfg, contact)
                    who = contact["name"] if contact else number
                    say(f"Phone Link call from {who} -> {'agent answers' if take else 'left ringing'}")
                    if take:
                        def answer_pl(cfg=cfg, who=who, contact=contact):
                            if stop.wait(wait):
                                return None
                            ring2 = pl.incoming()
                            if not (ring2 and pl.accept(ring2[0])):
                                return None
                            for _ in range(10):
                                time.sleep(0.5)
                                if pl.in_call():
                                    break
                            if who == pl.PRIVATE:
                                who = pl.caller() or who
                            task = (contact or {}).get("task") or cfg["inbound"]["default_task"]
                            return calls.handle_call, (cfg, "cellular", "inbound", who, task,
                                                       prompts.greeting(cfg))
                        self._take(f"inbound cellular {who}", answer_pl)
            except Exception as e:
                say(f"listener error (continuing): {e}")
            stop.wait(0.7)

    # ---------------------------------------------------------------- history
    NAME = re.compile(r"(\d{4}-\d\d-\d\d)_(\d\d-\d\d-\d\d)_(whatsapp|cellular)_(inbound|outbound)_(.*)")

    def list_calls(self, limit=10):
        out = []
        for f in sorted(paths.calls_dir().glob("*.txt"), reverse=True)[:limit]:
            m = self.NAME.fullmatch(f.stem)
            if not m:
                continue
            first = f.read_text(encoding="utf-8", errors="replace").splitlines()[:1]
            who = re.search(r"call with (.*?) \|", first[0]) if first else None
            out.append({"id": f.stem, "date": m.group(1), "time": m.group(2).replace("-", ":"),
                        "channel": m.group(3), "direction": m.group(4),
                        "contact": who.group(1) if who else m.group(5)})
        return out

    def get_call(self, call_id):
        if not self.NAME.fullmatch(call_id or "") or "/" in call_id or "\\" in call_id:
            raise KeyError(call_id)
        f = paths.calls_dir() / f"{call_id}.txt"
        if not f.exists():
            raise KeyError(call_id)
        from .engine.calls import conversation_id
        text = f.read_text(encoding="utf-8", errors="replace")
        return {"id": call_id, "text": text, "conversation_id": conversation_id(text)}

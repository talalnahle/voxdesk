"""VoxDesk desktop app: tray icon + window. The service runs in this process."""
import ctypes
import sys
import threading
import webbrowser

from pathlib import Path

from . import APP_NAME, __version__, agent_setup, autostart, config, paths, prompts, secrets
from .log import say


def mcp_client_config() -> dict:
    """The MCP server entry for this install (stdio), as Claude Desktop / Gemini CLI expect it."""
    if getattr(sys, "frozen", False):
        entry = {"command": str(Path(sys.executable).with_name("voxdesk-mcp.exe")), "args": []}
    else:
        root = Path(__file__).resolve().parent.parent
        entry = {"command": str(Path(sys.executable).with_name("python.exe")),
                 "args": [str(root / "voxdesk_mcp.py")]}
    return {"mcpServers": {"voxdesk": entry}}


# ---------------------------------------------------------------- bridge for the UI (window.pywebview.api)
class Api:
    def __init__(self, service, app):
        self._service = service
        self._app = app

    def status(self):
        return self._service.status()

    def toggle_service(self, on):
        try:
            self._service.set_running(bool(on))
            self._app.refresh_tray()
            return {"ok": True}
        except RuntimeError as e:
            return {"ok": False, "error": str(e)}

    def place_call(self, channel, number, task):
        from .service import BusyError
        number, task = (number or "").strip(), (task or "").strip()
        if len(number) < 6 or not task:
            return {"ok": False, "error": "Enter a number (with country code) and a task."}
        try:
            self._service.place_call(channel, number, task)
            return {"ok": True}
        except BusyError:
            return {"ok": False, "error": "A call is already in progress."}
        except RuntimeError as e:
            return {"ok": False, "error": str(e)}

    def list_calls(self, limit=30):
        return self._service.list_calls(int(limit))

    def get_call(self, call_id):
        try:
            return self._service.get_call(call_id)
        except KeyError:
            return None

    def get_settings(self):
        cfg = config.load()
        cfg["key_masked"] = secrets.masked()
        cfg["autostart"] = autostart.is_enabled()
        cfg["version"] = __version__
        cfg["data_dir"] = str(paths.data_dir())
        cfg["default_prompt"] = prompts.DEFAULT_PROMPT
        cfg["default_greeting"] = prompts.DEFAULT_GREETING
        cfg["mcp_config"] = mcp_client_config()
        return cfg

    def save_settings(self, changes):
        cfg = config.load()
        for k, v in (changes or {}).items():
            if k in ("inbound", "outbound", "notify", "mcp") and isinstance(v, dict):
                cfg[k].update(v)
            elif k in config.DEFAULTS:
                cfg[k] = v
        config.save(cfg)
        if "autostart" in (changes or {}):
            self.set_autostart(bool(changes["autostart"]))
        return {"ok": True}

    def save_key(self, key):
        ok, msg = agent_setup.check_key(key)
        if ok:
            secrets.set_key(key)
        return {"ok": ok, "message": msg, "masked": secrets.masked()}

    def list_voices(self):
        key = secrets.get_key()
        if not key:
            return {"ok": False, "error": "Add your API key first."}
        try:
            return {"ok": True, "voices": agent_setup.list_voices(key)}
        except Exception as e:
            return {"ok": False, "error": f"Could not load voices: {e}"}

    def setup_agent(self):
        key = secrets.get_key()
        cfg = config.load()
        if not key:
            return {"ok": False, "error": "Add your API key first."}
        if not cfg.get("voice_id"):
            return {"ok": False, "error": "Pick a voice first."}
        try:
            agent_id = agent_setup.create_or_update_agent(cfg, key)
            say("Agent saved on ElevenLabs.")
            return {"ok": True, "agent_id": agent_id}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def check_audio(self):
        from .engine import audio
        try:
            speaker, mic, problems = audio.check_setup()
            return {"speaker": speaker, "mic": mic, "problems": problems}
        except Exception as e:
            return {"speaker": "", "mic": "", "problems": [f"Audio check failed: {e}"]}

    def set_autostart(self, on):
        autostart.enable(autostart.default_command()) if on else autostart.disable()
        return {"ok": True, "autostart": autostart.is_enabled()}

    def open_url(self, url):
        if str(url).startswith(("https://", "http://")):
            webbrowser.open(url)

    def open_data_folder(self):
        import os
        os.startfile(str(paths.data_dir()))


# ---------------------------------------------------------------- tray + window
def _icon_image(on: bool):
    from PIL import Image, ImageDraw
    s = 64
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((4, 4, s - 4, s - 4), radius=16, fill=(28, 33, 38, 255))
    color = (52, 199, 120, 255) if on else (140, 148, 156, 255)
    for i, h in enumerate((14, 26, 36, 26, 14)):          # a small voice waveform
        x = 16 + i * 8
        d.rounded_rectangle((x - 2, s / 2 - h / 2, x + 2, s / 2 + h / 2), radius=2, fill=color)
    return img


class App:
    def __init__(self, minimized=False):
        from .service import Service
        self.service = Service()
        self.minimized = minimized
        self.window = None
        self.tray = None
        self.quitting = False

    def show(self):
        if self.window:
            self.window.show()
            self.window.restore()

    def refresh_tray(self):
        if self.tray:
            on = self.service.running
            self.tray.icon = _icon_image(on)
            self.tray.title = f"{APP_NAME}: {'listening' if on else 'off'}"
            self.tray.update_menu()

    def _tray(self):
        import pystray
        menu = pystray.Menu(
            pystray.MenuItem("Open VoxDesk", lambda: self.show(), default=True),
            pystray.MenuItem("Service on", lambda: self._toggle(),
                             checked=lambda _: self.service.running),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Quit", lambda: self.quit()),
        )
        self.tray = pystray.Icon(APP_NAME, _icon_image(False), f"{APP_NAME}: off", menu)
        self.tray.run_detached()

    def _toggle(self):
        try:
            self.service.set_running(not self.service.running)
        except RuntimeError:
            self.show()
        self.refresh_tray()

    def quit(self):
        self.quitting = True
        self.service.stop()
        if self.tray:
            self.tray.stop()
        if self.window:
            self.window.destroy()

    def _on_closing(self):
        if self.quitting:
            return True
        self.window.hide()                         # closing the window keeps VoxDesk in the tray
        return False

    def _after_start(self):
        cfg = config.load()
        # first run of the installed app: register autostart (from source it stays opt-in,
        # so a developer checkout never starts itself at login)
        if getattr(sys, "frozen", False) and cfg.get("autostart") and not cfg.get("_autostart_done"):
            autostart.enable(autostart.default_command())
            cfg["_autostart_done"] = True
            config.save(cfg)
        if cfg.get("service_on_at_launch", True):
            try:
                self.service.start()
            except RuntimeError:
                self.show()                        # not set up yet: open Setup
        self.refresh_tray()

    def run(self):
        import webview
        from . import control_api
        self.service.on_show = self.show
        control_api.serve(self.service)
        self._tray()
        self.window = webview.create_window(
            APP_NAME, str(paths.resource("ui", "index.html")), js_api=Api(self.service, self),
            width=480, height=760, min_size=(420, 600), hidden=self.minimized,
            background_color="#16181b")
        self.window.events.closing += self._on_closing
        webview.start(lambda: threading.Timer(1.5, self._after_start).start(),
                      private_mode=True)


def _already_running() -> bool:
    """Single instance: if VoxDesk already runs, ask it to show its window."""
    ctypes.windll.kernel32.CreateMutexW(None, False, "Global\\VoxDeskSingleInstance")
    if ctypes.windll.kernel32.GetLastError() != 183:      # ERROR_ALREADY_EXISTS
        return False
    from .control_api import read_control
    import json
    import urllib.request
    c = read_control()
    if c:
        try:
            req = urllib.request.Request(f"http://127.0.0.1:{c['port']}/show", data=b"{}",
                                         headers={"Authorization": f"Bearer {c['token']}"})
            urllib.request.urlopen(req, timeout=3)
        except Exception:
            pass
    return True


def main():
    args = sys.argv[1:]
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    if args[:1] == ["--session"] and len(args) >= 2:          # packaged call child
        from .engine.session import run_session
        return run_session(args[1])
    if _already_running():
        return
    say(f"{APP_NAME} {__version__} starting")
    App(minimized="--minimized" in args).run()

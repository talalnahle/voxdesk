"""User settings in %APPDATA%\\VoxDesk\\config.json (the API key is NOT here, see secrets.py)."""
import copy
import json
import os
import threading
import time

from . import paths

DEFAULTS = {
    "owner_name": "",
    "agent_id": "",
    "voice_id": "",
    "languages": ["en"],
    "service_on_at_launch": True,
    "autostart": True,
    "max_call_seconds": 60,
    "hold_music": False,
    "prompt": "",            # empty = the built-in neutral prompt (prompts.DEFAULT_PROMPT)
    "inbound": {
        "mode": "all",       # off | listed | all
        "ring_seconds_before_answer": 4,
        "answer_groups": False,
        "default_task": "The owner is busy. Greet the caller, ask who is calling and why, "
                        "take a short message, and say the owner will call back.",
        "greeting": "",      # empty = prompts.DEFAULT_GREETING
    },
    "outbound": {"greeting": ""},   # empty = wait for the other person to speak first
    "notify": {"enabled": False, "whatsapp_number": ""},
    "mcp": {"http_enabled": False, "http_port": 8765, "http_token": ""},
    "contacts": [],          # [{"name", "number", "wa_name", "task"}]
}


_lock = threading.RLock()


def _file():
    return paths.data_dir() / "config.json"


def _merge(base: dict, saved: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in saved.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def _valid(cfg: dict) -> bool:
    """Every section that is a dict in DEFAULTS must still be a dict."""
    return all(isinstance(cfg.get(k), dict) for k, v in DEFAULTS.items() if isinstance(v, dict))


def _retry(fn, tries=20):
    """Windows can briefly refuse a file another thread/process has open: retry, never give up silently."""
    for i in range(tries):
        try:
            return fn()
        except PermissionError:
            if i == tries - 1:
                raise
            time.sleep(0.02 * (i + 1))


def load() -> dict:
    with _lock:
        f = _file()
        text = None
        try:
            text = _retry(lambda: f.read_text(encoding="utf-8"))
        except FileNotFoundError:
            pass
        if text is not None:
            try:
                saved = json.loads(text)
                if not isinstance(saved, dict):
                    raise ValueError("config is not an object")
                cfg = _merge(DEFAULTS, saved)
                if not _valid(cfg):
                    raise ValueError("config has a section of the wrong type")
                return cfg
            except ValueError:
                # only a really broken file is replaced (kept as config.bad.json for the user)
                _retry(lambda: f.replace(f.with_name("config.bad.json")))
        cfg = copy.deepcopy(DEFAULTS)
        save(cfg)
        return cfg


def save(cfg: dict) -> None:
    with _lock:
        f = _file()
        tmp = f.with_name(f"config.{os.getpid()}.{threading.get_ident()}.tmp")
        tmp.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
        _retry(lambda: tmp.replace(f))

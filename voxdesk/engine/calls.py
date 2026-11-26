"""Parent side of a call: start the session child, make sure the line closes, send the transcript."""
import json
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

from .. import paths, secrets
from ..log import say
from . import audio
from . import phonelink as pl
from . import whatsapp as wa
from .lines import LINES, find_contact

NO_WINDOW = 0x08000000
ROW = re.compile(r"\[(\d\d:\d\d:\d\d)\] (agent|them|error): (.*)")
TAG = re.compile(r"\[[a-zA-Z_ ]+\]\s*")          # [happy], [slow] ... voice tags


class CallError(Exception):
    pass


def session_command(job: Path) -> list:
    if getattr(sys, "frozen", False):
        return [sys.executable, "--session", str(job)]
    return [sys.executable, "-u", "-m", "voxdesk.engine.session", str(job)]


def handle_call(cfg, channel, direction, contact, task, greeting) -> Path:
    """Run one connected call end to end. Returns the transcript path."""
    stamp = f"{datetime.now():%Y-%m-%d_%H-%M-%S}"
    safe = re.sub(r"[^\w+]", "", contact)[:40] or "unknown"
    transcript = paths.calls_dir() / f"{stamp}_{channel}_{direction}_{safe}.txt"
    ready = paths.jobs_dir() / f"{stamp}.ready"
    transcript.write_text(f"[{datetime.now():%H:%M:%S}] info: {channel} {direction} call with "
                          f"{contact} | task: {task}\n", encoding="utf-8")

    hold = audio.HoldMusic(say).start() if cfg.get("hold_music") else None
    if channel == "whatsapp":
        t0 = time.time()
        say(f"WhatsApp audio: {wa.ensure_audio()} ({time.time() - t0:.1f}s)")

    job = paths.jobs_dir() / f"{stamp}.json"
    job.write_text(json.dumps({"channel": channel, "direction": direction, "contact": contact,
                               "task": task, "greeting": greeting, "transcript": str(transcript),
                               "ready_flag": str(ready)}, ensure_ascii=False), encoding="utf-8")
    root = Path(__file__).resolve().parents[2]
    child = subprocess.Popen(session_command(job), cwd=root, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, creationflags=NO_WINDOW)

    start = time.time()
    hard_limit = start + cfg.get("max_call_seconds", 60) + 30
    while child.poll() is None:
        if hold and (ready.exists() or time.time() - start > 15):
            hold.stop()
            hold = None
        if time.time() > hard_limit:
            say("call session over time: stopping it")
            child.kill()
            break
        time.sleep(0.2)
    if hold:
        hold.stop()
    if child.returncode not in (0, None):
        say(f"call session exited with code {child.returncode} (VoxDesk keeps running)")

    try:                                      # whatever happened: make sure the line is closed
        if LINES[channel]["active"]():
            ok = LINES[channel]["hang_up"]()
            say("line closed" if ok is not False else "COULD NOT close the line")
    except Exception as e:
        say(f"hang-up check failed: {e}")
    try:                                      # ... and always send the transcript
        notify_transcript(cfg, transcript, channel, direction, contact)
    except Exception as e:
        say(f"could not send the transcript: {e}")
    for p in (job, ready):
        p.unlink(missing_ok=True)
    say(f"call finished: {transcript.name}")
    return transcript


# ---------------------------------------------------------------- outbound
def place_whatsapp_call(cfg, number, task) -> Path:
    if wa.in_call():
        raise CallError("WhatsApp is already in a call")
    say(f"WhatsApp: calling {number} ...")
    contact = find_contact(cfg, number=number)
    names = [contact.get("name", ""), contact.get("wa_name", "")] if contact else []
    if not wa.dial(number, names):
        raise CallError("could not confirm the WhatsApp chat for that number (is it on WhatsApp?)")
    for i in range(60):
        time.sleep(1)
        if wa.call_connected():
            break
        if i >= 5 and not list(wa._call_windows()):      # a few seconds' grace for the window
            raise CallError("no answer or declined")
    else:
        wa.end_call()
        raise CallError("no answer after 60 s")
    return handle_call(cfg, "whatsapp", "outbound", contact["name"] if contact else number,
                       task, cfg["outbound"]["greeting"])


def place_cellular_call(cfg, number, task) -> Path:
    """Experimental: Phone Link moves the audio back to the phone a few seconds after
    'Transfer to PC' on calls placed from the PC (a Phone Link limitation)."""
    if pl.in_call():
        raise CallError("Phone Link is already in a call")
    say(f"Cellular (Phone Link): dialing {number} ...")
    if not pl.dial(number):
        raise CallError("could not dial from Phone Link (is the phone connected?)")
    for _ in range(60):
        time.sleep(1)
        if pl.connected():
            break
    else:
        pl.end_call()
        raise CallError("no answer after 60 s")
    say(f"Phone Link audio: {pl.audio_to_pc()}")
    contact = find_contact(cfg, number=number)
    return handle_call(cfg, "cellular", "outbound", contact["name"] if contact else number,
                       task, cfg["outbound"]["greeting"])


# ---------------------------------------------------------------- transcript message
def conversation_id(text: str) -> str:
    m = re.search(r"conversation id: (\S+)", text)
    return m.group(1) if m else ""


def format_message(text, channel, direction, contact, summary) -> str:
    lines = text.splitlines()
    talk, times = [], []
    for ln in lines:
        m = ROW.match(ln)
        if m:
            times.append(m.group(1))
            said = TAG.sub("", m.group(3)).strip()
            who = {"agent": "🤖 Assistant", "them": "👤 " + contact, "error": "⚠️ Error"}[m.group(2)]
            talk.append(f"{who}: {said}")
    start = lines[0][1:6] if lines else ""
    duration = ""
    if len(times) >= 2:
        fmt = "%H:%M:%S"
        secs = int((datetime.strptime(times[-1], fmt) - datetime.strptime(times[0], fmt)).total_seconds())
        duration = f" · ⏱ {secs // 60}:{secs % 60:02d}"
    kind = {"whatsapp": "WhatsApp", "cellular": "cellular"}.get(channel, channel)
    way = "Inbound" if direction == "inbound" else "Outbound"
    msg = [f"📞 {way} {kind} call — {contact}", f"🕐 {start}{duration}"]
    if summary:
        msg += ["", f"📝 Summary: {summary}"]
    msg += ["", "— Transcript —", *(talk or ["(nothing was said)"])]
    return "\n".join(msg)


def get_summary(cid, tries=6) -> str:
    key = secrets.get_key()
    if not cid or not key:
        return ""
    from elevenlabs.client import ElevenLabs
    client = ElevenLabs(api_key=key)
    for _ in range(tries):
        try:
            conv = client.conversational_ai.conversations.get(conversation_id=cid)
            summary = getattr(getattr(conv, "analysis", None), "transcript_summary", None)
            if summary:
                return summary.strip()
        except Exception:
            pass
        time.sleep(5)
    return ""


def notify_transcript(cfg, transcript, channel, direction, contact):
    note = cfg.get("notify", {})
    number = note.get("whatsapp_number")
    if not note.get("enabled") or not number:
        return
    text = Path(transcript).read_text(encoding="utf-8")
    msg = format_message(text, channel, direction, contact, get_summary(conversation_id(text)))
    ok = wa.send_message(number, msg, self_chat=True)
    say("transcript sent to WhatsApp" if ok else "could not confirm the WhatsApp chat, transcript not sent (it is in the Calls tab)")

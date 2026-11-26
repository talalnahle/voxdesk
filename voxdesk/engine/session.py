"""
Child process: runs ONE conversation and writes its transcript file.

It is a separate process so that a crash inside the audio stack (it happened) can never
stop the listener. Started as `python -m voxdesk.engine.session JOB.json`, or as
`VoxDesk.exe --session JOB.json` from the packaged app.
"""
import json
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

import numpy as np
import pyaudiowpatch as pyaudio

from .. import config, secrets
from . import audio
from . import whatsapp as wa
from .lines import LINES


def run_session(job_path):
    from elevenlabs.client import ElevenLabs
    from elevenlabs.conversational_ai.conversation import (
        AudioInterface, Conversation, ConversationInitiationData)

    job = json.loads(Path(job_path).read_text(encoding="utf-8"))
    cfg = config.load()
    line = LINES[job["channel"]]
    ready_flag = Path(job["ready_flag"])
    fh = open(job["transcript"], "a", encoding="utf-8")
    flock = threading.Lock()

    def log(who, text):
        with flock:
            row = f"[{datetime.now():%H:%M:%S}] {who}: {text}"
            try:
                print(row, flush=True)
            except Exception:
                pass
            fh.write(row + "\n")
            fh.flush()

    class PhoneAudio(AudioInterface):
        def __init__(self):
            self.pa = pyaudio.PyAudio()
            self.player = audio.CablePlayer(self.pa)
            self.running = False
            self.stopped = False
            self.stop_lock = threading.Lock()
            self.first_audio = True

        def start(self, input_callback):
            self.running = True
            self.cap = threading.Thread(target=self._capture, args=(input_callback,), daemon=True)
            self.cap.start()

        def _capture(self, input_callback):
            dev = audio.default_loopback(self.pa)
            ch, rate = dev["maxInputChannels"], int(dev["defaultSampleRate"])
            frames = rate // 4                                   # 250 ms
            stream = self.pa.open(format=pyaudio.paInt16, channels=ch, rate=rate, input=True,
                                  input_device_index=dev["index"], frames_per_buffer=frames)
            try:
                while self.running:
                    raw = stream.read(frames, exception_on_overflow=False)
                    mono = np.frombuffer(raw, np.int16).reshape(-1, ch).mean(axis=1)
                    n = int(len(mono) * audio.RATE / rate)
                    pcm = np.interp(np.linspace(0, len(mono) - 1, n), np.arange(len(mono)), mono)
                    if self.running:
                        try:
                            input_callback(pcm.astype(np.int16).tobytes())
                        except Exception:
                            pass
            finally:
                stream.stop_stream()
                stream.close()

        def output(self, pcm):
            if self.first_audio:
                self.first_audio = False
                ready_flag.touch()                       # the parent stops the hold music
            self.player.write(pcm)

        def interrupt(self):
            self.player.clear()

        def stop(self):
            # the SDK may call this from several threads at once: only the first one acts
            with self.stop_lock:
                if self.stopped:
                    return
                self.stopped = True
            end = time.time() + 6                        # let the goodbye finish playing
            while self.player.pending_seconds() > 0 and time.time() < end:
                time.sleep(0.1)
            self.running = False
            cap = getattr(self, "cap", None)
            if cap and threading.current_thread() is not cap:
                cap.join(timeout=2)
            self.player.close()

    key = secrets.get_key()
    if not key or not cfg.get("agent_id"):
        log("error", "no API key or agent: open VoxDesk > Setup")
        ready_flag.touch()
        fh.close()
        return

    ended = threading.Event()
    conv = Conversation(
        ElevenLabs(api_key=key), cfg["agent_id"], requires_auth=True,
        audio_interface=PhoneAudio(),
        config=ConversationInitiationData(dynamic_variables={
            "owner_name": cfg.get("owner_name") or "the owner",
            "direction": job["direction"], "contact": job["contact"],
            "task": job["task"], "greeting": job["greeting"]}),
        callback_agent_response=lambda t: log("agent", t),
        callback_user_transcript=lambda t: log("them", t),
        callback_end_session=lambda *a: ended.set(),
    )
    try:
        conv.start_session()
    except Exception as e:
        log("error", f"could not start the agent: {e}")
        ready_flag.touch()
        fh.close()
        return

    limit = time.time() + cfg.get("max_call_seconds", 60) + 5
    reason = "agent ended the call"
    while not ended.is_set():
        time.sleep(0.5)
        if not line["active"]():
            reason = "the other side hung up"
            break
        if time.time() > limit:
            reason = "time limit reached"
            break
    log("info", reason)
    try:
        conv.end_session()
        cid = conv.wait_for_session_end()
        log("info", f"conversation id: {cid}")
    except Exception as e:
        log("info", f"session close: {e}")
    try:
        if line["active"]():
            ok = line["hang_up"]()
            log("info", "line closed" if ok is not False else "could not close the line")
            if job["channel"] == "whatsapp" and wa.LAST_HANGUP:
                log("info", "hang-up steps: " + " | ".join(wa.LAST_HANGUP))
        else:
            log("info", "line already closed")
    except Exception as e:
        log("error", f"hang-up failed: {e}")
    fh.close()


if __name__ == "__main__":
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    run_session(sys.argv[1])

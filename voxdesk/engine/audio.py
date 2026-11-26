"""
Audio bridge.

  caller -> WhatsApp / Phone Link -> default speakers -> WASAPI loopback capture -> agent
  agent  -> "CABLE Input" -> "CABLE Output" (= the call microphone) -> caller

Only PyAudioWPatch is used: mixing two PortAudio libraries in one process crashed natively.
"""
import threading
import time

import numpy as np
import pyaudiowpatch as pyaudio

RATE = 16000                     # ElevenLabs PCM: 16 kHz mono int16
AGENT_OUT_DEVICE = "CABLE Input"  # the agent's voice goes here
CALL_MIC = "CABLE Output"         # WhatsApp / Phone Link must use this as microphone


def pa_device(pa, name, output):
    api = pa.get_host_api_info_by_type(pyaudio.paWASAPI)["index"]
    for i in range(pa.get_device_count()):
        d = pa.get_device_info_by_index(i)
        if d["hostApi"] != api or not d["name"].startswith(name) or d.get("isLoopbackDevice"):
            continue
        if (d["maxOutputChannels"] if output else d["maxInputChannels"]) > 0:
            return d
    raise RuntimeError(f"audio device not found: {name} (is VB-Cable installed?)")


def default_loopback(pa):
    """Loopback of the default speakers (where call audio is played)."""
    return pa.get_default_wasapi_loopback()


def check_setup():
    """Returns (speaker, mic, problems: list[str])."""
    pa = pyaudio.PyAudio()
    try:
        api = pa.get_host_api_info_by_type(pyaudio.paWASAPI)
        speaker = pa.get_device_info_by_index(api["defaultOutputDevice"])["name"]
        mic = pa.get_device_info_by_index(api["defaultInputDevice"])["name"]
        try:
            pa_device(pa, AGENT_OUT_DEVICE, output=True)
            cable = True
        except RuntimeError:
            cable = False
    finally:
        pa.terminate()
    problems = []
    if not cable:
        problems.append("VB-Audio Virtual Cable is not installed (see docs/SETUP.md).")
    if "CABLE" in speaker:
        problems.append("Your default speaker is the VB-Cable. Set it back to your real speakers.")
    if cable and CALL_MIC not in mic:
        problems.append("Set the default microphone to 'CABLE Output (VB-Audio Virtual Cable)'.")
    return speaker, mic, problems


class CablePlayer:
    """Plays 16 kHz mono int16 PCM into the virtual cable."""

    def __init__(self, pa):
        dev = pa_device(pa, AGENT_OUT_DEVICE, output=True)
        self.rate = int(dev["defaultSampleRate"])
        self.ch = min(2, dev["maxOutputChannels"])
        self.buf = bytearray()
        self.lock = threading.Lock()
        self.stream = pa.open(format=pyaudio.paInt16, channels=self.ch, rate=self.rate,
                              output=True, output_device_index=dev["index"],
                              frames_per_buffer=self.rate // 50, stream_callback=self._cb)
        self.stream.start_stream()

    def _cb(self, _in, frames, _t, _s):
        need = int(np.ceil(frames * RATE / self.rate)) + 1
        with self.lock:
            src = bytes(self.buf[:need * 2])
            del self.buf[:max(0, need - 1) * 2]
        s = np.frombuffer(src, dtype=np.int16).astype(np.float32)
        if len(s) < need:
            s = np.concatenate([s, np.zeros(need - len(s), np.float32)])
        x = np.interp(np.linspace(0, need - 1, frames, endpoint=False), np.arange(need), s)
        out = np.repeat(x.astype(np.int16)[:, None], self.ch, axis=1)
        return out.tobytes(), pyaudio.paContinue

    def write(self, pcm):
        with self.lock:
            self.buf.extend(pcm)

    def clear(self):
        with self.lock:
            self.buf.clear()

    def pending_seconds(self):
        with self.lock:
            return len(self.buf) / 2 / RATE

    def close(self):
        try:
            self.stream.stop_stream()
            self.stream.close()
        except Exception:
            pass


def hold_music_pcm():
    """A soft 3-note chime loop (generated, no file needed)."""
    sr, notes, step = RATE, [523.25, 659.25, 783.99, 659.25], 0.38
    total = int(sr * step * len(notes) + sr * 0.5)
    out = np.zeros(total, np.float32)
    for i, f in enumerate(notes):
        t = np.arange(int(sr * 1.2)) / sr
        tone = (np.sin(2 * np.pi * f * t) + 0.3 * np.sin(4 * np.pi * f * t)) * np.exp(-t * 3.5)
        start = int(i * step * sr)
        end = min(total, start + len(tone))
        out[start:end] += tone[:end - start]
    out = out / np.abs(out).max() * 0.22
    return (out * 32767).astype(np.int16).tobytes()


class HoldMusic:
    """Loops the chime into the cable until stop()."""

    def __init__(self, log=print):
        self.log = log
        self.stop_evt = threading.Event()
        self.thread = threading.Thread(target=self._run, daemon=True)

    def start(self):
        self.thread.start()
        return self

    def _run(self):
        pa = pyaudio.PyAudio()
        try:
            player = CablePlayer(pa)
            loop = hold_music_pcm()
            while not self.stop_evt.is_set():
                if player.pending_seconds() < 0.5:
                    player.write(loop)
                time.sleep(0.1)
            player.clear()
            time.sleep(0.1)
            player.close()
        except Exception as e:
            self.log(f"hold music error: {e}")
        finally:
            pa.terminate()

    def stop(self):
        self.stop_evt.set()
        self.thread.join(timeout=3)

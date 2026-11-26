import threading
import time

import pytest


@pytest.fixture
def svc(tmp_path, monkeypatch):
    monkeypatch.setenv("VOXDESK_DATA", str(tmp_path))
    from voxdesk.service import Service
    s = Service()
    monkeypatch.setattr(s, "ready", lambda: (True, ""))
    return s


def test_inbound_takes_the_lock_before_waiting_rings(svc):
    from voxdesk.service import BusyError
    started = threading.Event()

    def answer():                      # stands for: wait 4 rings, press Accept
        started.set()
        time.sleep(0.5)
        return None                    # caller hung up meanwhile

    t = threading.Thread(target=svc._take, args=("inbound x", answer))
    t.start()
    started.wait(2)
    with pytest.raises(BusyError):     # an outbound call during the rings is refused
        svc.place_call("whatsapp", "+15550100", "task")
    t.join()
    assert not svc._busy.locked()      # released when the ring went away


def test_take_skips_when_busy(svc):
    called = []
    svc._busy.acquire()
    try:
        assert svc._take("inbound y", lambda: called.append(1)) is False
    finally:
        svc._busy.release()
    assert called == []


def test_restart_leaves_one_listener(svc, monkeypatch):
    seen = []

    def fake_listen(stop):
        seen.append(stop)
        stop.wait(5)

    monkeypatch.setattr(svc, "_listen", fake_listen)
    monkeypatch.setattr("voxdesk.engine.audio.check_setup", lambda: ("", "", []))
    monkeypatch.setattr("voxdesk.service._running_apps", lambda: "whatsapp")
    svc.start()
    first = svc._thread
    svc.stop()
    svc.start()
    first.join(1)
    assert not first.is_alive()
    for _ in range(50):
        if len(seen) == 2:
            break
        time.sleep(0.02)
    assert len(seen) == 2 and seen[0] is not seen[1] and seen[0].is_set()
    svc.stop()


def test_line_status_shows_non_english_whatsapp_as_unavailable(svc, monkeypatch):
    import voxdesk.service as S
    monkeypatch.setattr(S, "_running_apps", lambda: "whatsapp.root.exe phoneexperiencehost.exe")
    monkeypatch.setattr(S, "_wa_english", lambda: False)
    assert svc.status()["lines"] == {"whatsapp": "not English", "cellular": "running"}
    monkeypatch.setattr(S, "_wa_english", lambda: True)
    S._LANG_CACHE.clear()
    assert svc.status()["lines"]["whatsapp"] == "running"
    monkeypatch.setattr(S, "_running_apps", lambda: "")
    assert svc.status()["lines"] == {"whatsapp": "not running", "cellular": "not running"}

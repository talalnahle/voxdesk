import json
import urllib.error
import urllib.request

import pytest


class Busy(Exception):
    pass


class FakeService:
    def __init__(self):
        self.busy = False
        self.on = False
        self.mode = "all"

    def status(self):
        return {"running": self.on, "busy": self.busy, "mode": self.mode}

    def set_running(self, on):
        self.on = on

    def place_call(self, channel, number, task):
        from voxdesk.service import BusyError
        if self.busy:
            raise BusyError("busy")
        return {"started": True, "channel": channel, "number": number}

    def set_mode(self, mode):
        self.mode = mode

    def list_calls(self, limit=10):
        return [{"id": "a"}][:limit]

    def get_call(self, call_id):
        if call_id != "a":
            raise KeyError(call_id)
        return {"id": "a", "text": "hi"}


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setenv("VOXDESK_DATA", str(tmp_path))
    from voxdesk import control_api
    svc = FakeService()
    server, port, token = control_api.serve(svc, port=0)
    yield svc, port, token, tmp_path
    server.shutdown()


def call(port, path, token=None, body=None):
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}",
                                 data=json.dumps(body).encode() if body is not None else None,
                                 method="POST" if body is not None else "GET")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def test_no_token_is_401(api):
    _, port, _, _ = api
    assert call(port, "/status")[0] == 401
    assert call(port, "/status", token="wrong")[0] == 401


def test_status_with_token(api):
    _, port, token, data = api
    code, body = call(port, "/status", token)
    assert code == 200 and body["running"] is False
    saved = json.loads((data / "control.json").read_text())
    assert saved == {"port": port, "token": token}


def test_call_while_busy_is_409(api):
    svc, port, token, _ = api
    svc.busy = True
    code, body = call(port, "/call", token, {"channel": "whatsapp", "number": "+15550100", "task": "x"})
    assert code == 409 and body == {"error": "busy"}


def test_service_mode_calls(api):
    svc, port, token, _ = api
    assert call(port, "/service", token, {"on": True})[0] == 200 and svc.on is True
    assert call(port, "/mode", token, {"mode": "listed"})[0] == 200 and svc.mode == "listed"
    assert call(port, "/mode", token, {"mode": "bogus"})[0] == 400
    assert call(port, "/calls?limit=1", token) == (200, [{"id": "a"}])
    assert call(port, "/calls/a", token)[1]["text"] == "hi"
    assert call(port, "/calls/zzz", token)[0] == 404


def test_real_service_refuses_second_call(tmp_path, monkeypatch):
    monkeypatch.setenv("VOXDESK_DATA", str(tmp_path))
    from voxdesk.service import BusyError, Service
    svc = Service()
    monkeypatch.setattr(svc, "ready", lambda: (True, ""))
    svc._busy.acquire()                     # an inbound call is in progress
    try:
        with pytest.raises(BusyError):
            svc.place_call("whatsapp", "+15550100", "task")
        assert svc._take("inbound x", lambda: pytest.fail("must not answer")) is False
    finally:
        svc._busy.release()

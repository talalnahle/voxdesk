import asyncio

import pytest


@pytest.fixture(autouse=True)
def data_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("VOXDESK_DATA", str(tmp_path))
    return tmp_path


def run(coro):
    return asyncio.run(coro) if asyncio.iscoroutine(coro) else coro


def test_lists_all_six_tools():
    from voxdesk.mcp_server import build_server
    tools = run(build_server().list_tools())
    names = {t.name for t in tools}
    assert names == {"get_status", "place_call", "list_calls", "get_transcript", "set_service", "set_mode"}


def test_app_not_running_message():
    from voxdesk import mcp_server
    assert mcp_server.get_status() == "VoxDesk is not running. Start the VoxDesk app first."


def test_talks_to_control_api(data_dir):
    from voxdesk import control_api, mcp_server

    class Svc:
        def status(self):
            return {"running": True, "busy": False}

        def list_calls(self, limit):
            return [{"id": "x", "contact": "Sam"}]

    server, _, _ = control_api.serve(Svc())
    try:
        assert '"running": true' in mcp_server.get_status()
        assert "Sam" in mcp_server.list_calls(5)
        assert "mode must be" in mcp_server.set_mode("sometimes")
    finally:
        server.shutdown()


def _init_body():
    return {"jsonrpc": "2.0", "id": 1, "method": "initialize",
            "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}}}


def test_http_mode_accepts_tunnel_host_and_needs_token():
    from starlette.testclient import TestClient
    from voxdesk.mcp_server import _http_app, build_server
    hdr = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}
    with TestClient(_http_app(build_server(), "tok"), base_url="https://abc.trycloudflare.com") as c:
        assert c.post("/mcp", json=_init_body(), headers=hdr).status_code == 401
        assert c.post("/mcp", json=_init_body(), headers={**hdr, "Authorization": "Bearer nope"}).status_code == 401
        ok = c.post("/mcp", json=_init_body(), headers={**hdr, "Authorization": "Bearer tok"})
        assert ok.status_code == 200

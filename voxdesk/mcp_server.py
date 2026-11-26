"""
VoxDesk MCP server: lets an AI assistant (Claude, Gemini CLI, Antigravity, ChatGPT ...)
check the service, place calls and read transcripts. It talks to the running VoxDesk app
through its local control API, so the app must be running.

  voxdesk-mcp                         stdio (Claude Desktop / Code, Gemini CLI, Antigravity)
  voxdesk-mcp --http [--port 8765]    streamable HTTP with a bearer token (ChatGPT via a tunnel)
"""
import argparse
import json
import sys
import urllib.error
import urllib.request

from mcp.server import MCPServer

from .control_api import read_control

NOT_RUNNING = "VoxDesk is not running. Start the VoxDesk app first."

INSTRUCTIONS = (
    "VoxDesk places and answers real phone calls with the user's ElevenLabs voice agent "
    "(WhatsApp Desktop, or the cellular line through Phone Link). Only place a call when the "
    "user clearly asked for it, with a number and what the assistant should say. Calls are "
    "short (about a minute); read the result with list_calls and get_transcript afterwards."
)


def _request(method, path, body=None):
    c = read_control()
    if not c:
        return None, NOT_RUNNING
    req = urllib.request.Request(
        f"http://127.0.0.1:{c['port']}{path}", method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Authorization": f"Bearer {c['token']}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return json.loads(r.read()), None
    except urllib.error.HTTPError as e:
        try:
            return None, json.loads(e.read()).get("error", str(e))
        except Exception:
            return None, str(e)
    except (urllib.error.URLError, OSError):
        return None, NOT_RUNNING


def _out(data, err):
    return err if err else json.dumps(data, ensure_ascii=False, indent=1)


# ---------------------------------------------------------------- tools
def get_status() -> str:
    """Is the VoxDesk service on, is a call in progress, which lines are available."""
    return _out(*_request("GET", "/status"))


def place_call(number: str, task: str, channel: str = "whatsapp") -> str:
    """Call a phone number and let the voice assistant do the task.

    number: international format, e.g. +46 70 174 06 50 (spaces are fine).
    task: what the assistant should say or find out, in plain words.
    channel: "whatsapp" (reliable) or "cellular" (Phone Link, experimental for outbound).
    Returns at once; the call runs in the background. Use list_calls to see the result.
    """
    data, err = _request("POST", "/call", {"channel": channel, "number": number, "task": task})
    return err if err else f"Calling {number} on {channel}. Check list_calls in about a minute."


def list_calls(limit: int = 10) -> str:
    """The most recent calls (newest first) with their ids."""
    return _out(*_request("GET", f"/calls?limit={int(limit)}"))


def get_transcript(call_id: str) -> str:
    """The full transcript of one call (use an id from list_calls)."""
    data, err = _request("GET", f"/calls/{call_id}")
    return err if err else data["text"]


def set_service(on: bool) -> str:
    """Turn answering calls on or off."""
    return _out(*_request("POST", "/service", {"on": bool(on)}))


def set_mode(mode: str) -> str:
    """Who gets answered: "all", "listed" (contacts only) or "off"."""
    if mode not in ("all", "listed", "off"):
        return 'mode must be "all", "listed" or "off"'
    return _out(*_request("POST", "/mode", {"mode": mode}))


def build_server() -> MCPServer:
    from . import __version__
    server = MCPServer(name="voxdesk", version=__version__, instructions=INSTRUCTIONS)
    for fn in (get_status, place_call, list_calls, get_transcript, set_service, set_mode):
        server.tool()(fn)
    return server


def _http_app(server, token):
    """The streamable HTTP app, refusing requests without the bearer token."""
    import hmac
    from mcp.server.transport_security import TransportSecuritySettings
    # Behind a tunnel the Host header is the public name, so the SDK's DNS-rebinding host check
    # would refuse every request (421). The bearer token below is what protects this endpoint.
    app = server.streamable_http_app(
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False))
    want = f"Bearer {token}".encode()

    async def guarded(scope, receive, send):
        if scope["type"] not in ("http", "lifespan"):
            return
        if scope["type"] == "http":
            auth = dict(scope.get("headers") or []).get(b"authorization", b"")
            if not hmac.compare_digest(auth, want):
                await send({"type": "http.response.start", "status": 401,
                            "headers": [(b"content-type", b"text/plain")]})
                await send({"type": "http.response.body", "body": b"unauthorized"})
                return
        await app(scope, receive, send)
    return guarded


def main(argv=None):
    p = argparse.ArgumentParser(prog="voxdesk-mcp", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--http", action="store_true", help="serve streamable HTTP instead of stdio")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=0, help="default: the port in Settings (8765)")
    a = p.parse_args(argv)
    server = build_server()
    if not a.http:
        server.run("stdio")
        return
    from . import config
    cfg = config.load()
    token = cfg["mcp"].get("http_token")
    if not token:
        import secrets as pysecrets
        token = cfg["mcp"]["http_token"] = pysecrets.token_urlsafe(32)
        config.save(cfg)
    import uvicorn
    port = a.port or cfg["mcp"].get("http_port", 8765)
    print(f"VoxDesk MCP on http://{a.host}:{port}/mcp  (send 'Authorization: Bearer <token>', "
          r"token: %APPDATA%\VoxDesk\config.json > mcp.http_token)", file=sys.stderr)
    uvicorn.run(_http_app(server, token), host=a.host, port=port, log_level="warning")


if __name__ == "__main__":
    main()

"""Local control API (127.0.0.1 only, bearer token). Used by the window, the tray and the MCP server.

The port and token are written to %APPDATA%\\VoxDesk\\control.json, readable only by this user.
"""
import hmac
import json
import secrets as pysecrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from . import paths

MODES = ("off", "listed", "all")
CHANNELS = ("whatsapp", "cellular")


def read_control():
    """{'port', 'token'} of the running app, or None."""
    try:
        return json.loads((paths.data_dir() / "control.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def serve(service, port=0):
    """Start the API in a daemon thread. Returns (server, port, token)."""
    token = pysecrets.token_urlsafe(32)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code, body):
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _authorized(self):
            got = self.headers.get("Authorization", "")
            return hmac.compare_digest(got.encode(), f"Bearer {token}".encode())

        def _body(self):
            n = int(self.headers.get("Content-Length") or 0)
            try:
                return json.loads(self.rfile.read(n) or b"{}") if n else {}
            except ValueError:
                return None

        def do_GET(self):
            if not self._authorized():
                return self._send(401, {"error": "unauthorized"})
            url = urlparse(self.path)
            if url.path == "/status":
                return self._send(200, service.status())
            if url.path == "/calls":
                try:
                    limit = max(1, min(100, int(parse_qs(url.query).get("limit", ["10"])[0])))
                except ValueError:
                    return self._send(400, {"error": "limit must be a number"})
                return self._send(200, service.list_calls(limit))
            if url.path.startswith("/calls/"):
                try:
                    return self._send(200, service.get_call(url.path[len("/calls/"):]))
                except KeyError:
                    return self._send(404, {"error": "no such call"})
            return self._send(404, {"error": "not found"})

        def do_POST(self):
            if not self._authorized():
                return self._send(401, {"error": "unauthorized"})
            body = self._body()
            if not isinstance(body, dict):
                return self._send(400, {"error": "body must be a JSON object"})
            path = urlparse(self.path).path
            if path == "/show":                       # a second launch asks us to show the window
                show = getattr(service, "on_show", None)
                if show:
                    show()
                return self._send(200, {"ok": True})
            if path == "/service":
                try:
                    service.set_running(bool(body.get("on")))
                except RuntimeError as e:
                    return self._send(409, {"error": str(e)})
                return self._send(200, service.status())
            if path == "/mode":
                if body.get("mode") not in MODES:
                    return self._send(400, {"error": f"mode must be one of {MODES}"})
                service.set_mode(body["mode"])
                return self._send(200, service.status())
            if path == "/call":
                from .service import BusyError
                channel = body.get("channel", "whatsapp")
                number, task = str(body.get("number", "")).strip(), str(body.get("task", "")).strip()
                if channel not in CHANNELS or len(number) < 6 or not task:
                    return self._send(400, {"error": "need channel (whatsapp|cellular), number and task"})
                try:
                    return self._send(200, service.place_call(channel, number, task))
                except BusyError:
                    return self._send(409, {"error": "busy"})
                except RuntimeError as e:
                    return self._send(409, {"error": str(e)})
            return self._send(404, {"error": "not found"})

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    port = server.server_address[1]
    (paths.data_dir() / "control.json").write_text(
        json.dumps({"port": port, "token": token}), encoding="utf-8")
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, port, token

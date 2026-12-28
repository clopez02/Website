"""The helper's HTTP front door. Loopback only, standard library only.

    python -m venus_helper.server            # http://127.0.0.1:8765

Routes, and nothing else:

    GET  /health
    GET  /actions
    POST /actions/create_method    {"spec": {...}}
    POST /actions/run_simulation   {"method_id": "..."}
    GET  /runs
    GET  /runs/<id>

The site served from localhost calls these. The socket is bound to 127.0.0.1,
so nothing off this PC can reach it, and requests from any other web origin are
refused.
"""
from __future__ import annotations

import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

from .actions import ACTIONS, ActionError, Helper
from .config import Config

MAX_BODY = 1_000_000          # a workflow spec is a few kB
#: Web origins allowed to call the helper from a page (the local site).
ALLOWED_ORIGINS = {f"http://{h}:{p}" for h in ("localhost", "127.0.0.1")
                   for p in ("8787", "8788", "3000", "5173", "8765")}


class HelperHandler(BaseHTTPRequestHandler):
    server_version = "venus-helper/1.0"
    helper: Helper

    # ---------------------------------------------------------------- plumbing
    def log_message(self, fmt: str, *args) -> None:
        print(f"{self.address_string()} {fmt % args}", flush=True)

    def _origin_ok(self) -> bool:
        origin = self.headers.get("Origin")
        return origin is None or origin in ALLOWED_ORIGINS

    def _send(self, status: int, payload: dict) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        origin = self.headers.get("Origin")
        if origin in ALLOWED_ORIGINS:
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")
        self.end_headers()
        self.wfile.write(body)

    def _body(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        if length > MAX_BODY:
            raise ActionError("Request body is too large.", 413)
        if not length:
            return {}
        try:
            data = json.loads(self.rfile.read(length).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise ActionError("Body must be JSON.") from None
        if not isinstance(data, dict):
            raise ActionError("Body must be a JSON object.")
        return data

    # ----------------------------------------------------------------- routing
    def do_OPTIONS(self) -> None:                                  # noqa: N802
        self.send_response(204)
        origin = self.headers.get("Origin")
        if origin in ALLOWED_ORIGINS:
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.send_header("Vary", "Origin")
        self.end_headers()

    def do_GET(self) -> None:                                      # noqa: N802
        self._route("GET")

    def do_POST(self) -> None:                                     # noqa: N802
        self._route("POST")

    def _route(self, verb: str) -> None:
        if not self._origin_ok():
            self._send(403, {"error": "This helper only answers the local site."})
            return
        path = urlparse(self.path).path.rstrip("/") or "/"
        try:
            self._send(200, self._dispatch(verb, path))
        except ActionError as exc:
            self._send(exc.status, {"error": str(exc)})
        except Exception as exc:                                   # pragma: no cover - unexpected
            self.log_message("error on %s %s: %s", verb, path, exc)
            self._send(500, {"error": f"Helper failed: {exc}"})

    def _dispatch(self, verb: str, path: str) -> dict:
        h = self.helper
        if verb == "GET":
            if path in ("/", "/health"):
                return h.health()
            if path == "/actions":
                return {"actions": ACTIONS}
            if path == "/runs":
                return h.list_runs()
            if path.startswith("/runs/"):
                return h.get_run(path.split("/", 2)[2])
        elif verb == "POST" and path.startswith("/actions/"):
            name = path.split("/", 2)[2]
            body = self._body()
            if name == "create_method":
                spec = body.get("spec")
                if spec is None:
                    raise ActionError("Send the workflow spec as {\"spec\": {...}}.")
                return h.create_method(spec)
            if name == "run_simulation":
                method_id = body.get("method_id")
                if not method_id:
                    raise ActionError("Send {\"method_id\": \"...\"} from create_method.")
                return h.run_simulation(str(method_id))
            raise ActionError(f"No such action. This helper does: {', '.join(ACTIONS)}.", 404)
        raise ActionError("Not found.", 404)


def serve(port: int = 8765, config: Config | None = None) -> None:
    HelperHandler.helper = Helper(config)
    httpd = ThreadingHTTPServer(("127.0.0.1", port), HelperHandler)
    state = HelperHandler.helper.health()
    print(f"venus-helper on http://127.0.0.1:{port}  actions: {', '.join(ACTIONS)}")
    print("  VENUS: " + ("{venus_version}, simulation={simulation}".format(**state)
                         if state.get("available") else state.get("reason", "unavailable")))
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nstopping")
    finally:
        httpd.server_close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Local VENUS helper for the method site.")
    parser.add_argument("--port", type=int, default=8765)
    serve(parser.parse_args().port)


if __name__ == "__main__":
    main()

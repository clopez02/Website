"""The EVO helper's HTTP front door. Loopback only, standard library only.

    python -m evo_helper.server             # http://127.0.0.1:8767

    GET  /health   /actions   /worktables/<script.esc>   /outputs   /outputs/<id>   /templates/dilution   /runner
    POST /actions/check_spec  /create_worklist  /create_script
                  /create_worklist_script          {"spec": {...}}
    POST /actions/create_csv_script            {"spec": {..., "csv", "source", "dest"}}
    POST /actions/create_tube_worklist   {"spec": {..., "racks", "dest", "tubes_csv" or "samples" and "volume_ul"}}
    POST /actions/create_pool_script     {"spec": {"source", "picks", "dest", "dest_well", "well_max_ul"}}
    POST /actions/create_pool_worklist   {"spec"}
    POST /actions/create_mca_dilution    {"spec": {"format", "factor", "plates", "roma", "first_tips"}}
    POST /actions/create_method_script  /simulate_method       {"spec": {..., "parts"}}
    POST /actions/simulate                                         {"request": {"action": "create_...", "spec": {...}}}
    POST /actions/recommend_output                                 {"facts": {...}}
    POST /actions/screen_dilution      {"answers": {"head", "roma", "plates", "samples", "reads", "dilution_factor", "start"}}

Same limits as the VENUS (8765) and MM4 (8766) helpers: bound to 127.0.0.1, and
requests from any web origin other than the local site are refused.
"""
from __future__ import annotations

import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Lock
from urllib.parse import unquote, urlparse

from .actions import ACTIONS, ActionError, Helper
from .config import Config
from .worktable import EvoError

DEFAULT_PORT = 8767
MAX_BODY = 2_000_000          # several plates of transfers
#: Web origins allowed to call the helper from a page (the local site).
ALLOWED_ORIGINS = {f"http://{h}:{p}" for h in ("localhost", "127.0.0.1")
                   for p in ("8787", "8788", "3000", "5173", "8765", "8766", "8767")}


class HelperHandler(BaseHTTPRequestHandler):
    server_version = "evo-helper/1.0"
    helper: Helper
    lock = Lock()                 # one at a time: EVOware's API is one process
    sim_lock = Lock()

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
            # A simulation takes minutes. It has its own lock, so /health still answers meanwhile.
            with self.sim_lock if path in ("/actions/simulate_method", "/actions/simulate") else self.lock:
                payload = self._dispatch(verb, path)
            self._send(200, payload)
        except ActionError as exc:
            self._send(exc.status, {"error": str(exc)})
        except EvoError as exc:
            self._send(400, {"error": str(exc)})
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
            if path == "/runner":
                return h.runner_status()
            if path == "/outputs":
                return h.list_outputs()
            if path.startswith("/outputs/"):
                return h.get_output(path.split("/", 2)[2])
            if path.startswith("/templates/"):
                return h.template(path.split("/", 2)[2])
            if path.startswith("/worktables/"):
                return h.read_worktable(unquote(path.split("/", 2)[2]))
        elif verb == "POST" and path.startswith("/actions/"):
            name = path.split("/", 2)[2]
            key = {"check_spec": "spec", "create_worklist": "spec", "create_worklist_script": "spec",
                   "create_method_script": "spec", "create_tube_worklist": "spec", "create_mca_dilution": "spec", "create_pool_script": "spec", "create_pool_worklist": "spec", "simulate_method": "spec",
                   "create_script": "spec", "simulate": "request",
                   "create_csv_script": "spec", "recommend_output": "facts", "screen_dilution": "answers"}.get(name)
            if not key:
                raise ActionError(f"No such action. This helper does: {', '.join(ACTIONS)}.", 404)
            value = self._body().get(key)
            if not isinstance(value, dict):
                raise ActionError(f'Send the request as {{"{key}": {{...}}}}.')
            return getattr(h, name)(value)
        raise ActionError("Not found.", 404)


def serve(port: int = DEFAULT_PORT, config: Config | None = None) -> None:
    HelperHandler.helper = Helper(config)
    httpd = ThreadingHTTPServer(("127.0.0.1", port), HelperHandler)
    state = HelperHandler.helper.health()
    print(f"evo-helper on http://127.0.0.1:{port}  actions: {', '.join(ACTIONS)}")
    print("  EVOware: " + ("installed" if state["installed"] else "not found") + ". Scripts run on EVOsim only.")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nstopping")
    finally:
        httpd.server_close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Local EVOware helper for the method site.")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    serve(parser.parse_args().port)


if __name__ == "__main__":
    main()

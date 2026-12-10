from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from urllib.parse import urlsplit

from .desk.service import Desk


POST = {
    "/bundle": "bundle", "/stage": "stage", "/ingest": "ingest", "/preview": "preview",
    "/coverage": "coverage", "/witnesses": "witnesses", "/plan": "plan", "/apply": "apply",
    "/recover": "recover",
    "/audit": "audit", "/delivery": "delivery", "/group": "inspect", "/timeline": "timeline",
    "/factors": "possible_divisors", "/curve": "curve", "/diff": "diff", "/compare": "compare",
    "/captures": "capture_versions", "/gaps": "capture_gaps", "/energy-compare": "compare_energy",
    "/intake": "intake_summary", "/matrix": "scale_matrix", "/simulate": "simulate",
    "/project": "project", "/group-timeline": "group_timeline", "/checkpoint-replays": "checkpoint_replays",
}
GET = {
    "/state": "state", "/status": "status", "/reconcile": "reconcile", "/verify": "verify", "/starts": "starts",
}
MAX_BODY = 2**21


def route(root: Path, method: str, path: str, data: dict) -> tuple[int, dict]:
    if (method, path) == ("GET", "/healthz"):
        return 200, {"ok": True}
    if (method, path) == ("GET", "/routes"):
        return 200, {"GET": sorted({*GET, "/healthz", "/routes"}), "POST": sorted(POST)}
    action = GET.get(path) if method == "GET" else POST.get(path) if method == "POST" else None
    if action is None:
        return 404, {"error": "unknown route"}
    if not isinstance(data, dict):
        return 400, {"error": "request must be an object"}
    try:
        return 200, getattr(Desk(root), action)(**data)
    except LookupError as exc:
        return 404, {"error": str(exc)}
    except (ValueError, TypeError) as exc:
        return 400, {"error": str(exc)}


def serve(root: Path, host: str, port: int) -> None:
    class Handler(BaseHTTPRequestHandler):
        def send(self, status: int, payload: dict) -> None:
            encoded = json.dumps(payload, sort_keys=True).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)

        def do_GET(self) -> None:
            self.send(*route(root, "GET", urlsplit(self.path).path, {}))

        def do_POST(self) -> None:
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= MAX_BODY:
                    raise ValueError("expected JSON body within 2 MiB")
                data = json.loads(self.rfile.read(size))
            except (ValueError, UnicodeError) as exc:
                self.send(400, {"error": str(exc)})
                return
            self.send(*route(root, "POST", urlsplit(self.path).path, data))

    with ThreadingHTTPServer((host, port), Handler) as server:
        server.serve_forever()

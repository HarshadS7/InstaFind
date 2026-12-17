"""HTTP server for the local API. Binds to 127.0.0.1 only and refuses foreign pages."""

from __future__ import annotations

import argparse
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from engine.api import files
from engine.api.backend import Backend
from engine.api.mock import MockBackend
from engine.api.routes import Api, Response

HOST = "127.0.0.1"
DEFAULT_PORT = 8765
MAX_BODY = 1_000_000

# The only pages allowed to call the API: the Tauri window in dev and in release builds.
ALLOWED_ORIGINS = frozenset(
    {
        "http://localhost:1420",
        "tauri://localhost",
        "http://tauri.localhost",
        "https://tauri.localhost",
    }
)
ALLOWED_HOSTS = frozenset({"127.0.0.1", "localhost"})


def host_allowed(host_header: str | None) -> bool:
    """Reject other Host names, which blocks DNS-rebinding attacks from web pages."""
    if not host_header:
        return False
    return host_header.partition(":")[0] in ALLOWED_HOSTS


def make_handler(api: Api) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        server_version = "InstaFind"
        protocol_version = "HTTP/1.1"

        def _send(self, response: Response, origin: str | None) -> None:
            self.send_response(response.status)
            self.send_header("Content-Type", response.content_type)
            self.send_header("Content-Length", str(len(response.body)))
            if origin:
                self.send_header("Access-Control-Allow-Origin", origin)
                self.send_header("Vary", "Origin")
            self.end_headers()
            self.wfile.write(response.body)

        def _reject(self) -> tuple[bool, str | None]:
            origin = self.headers.get("Origin")
            bad_host = not host_allowed(self.headers.get("Host"))
            bad_origin = origin is not None and origin not in ALLOWED_ORIGINS
            return bad_host or bad_origin, origin

        def _dispatch(self, method: str) -> None:
            rejected, origin = self._reject()
            if rejected:
                self._send(Response(403, b'{"error": "forbidden"}'), None)
                return
            if method == "GET" and self.path.split("?", 1)[0] == "/file":
                files.serve(self, api.backend.resolve_file, self.path, origin)
                return
            length = int(self.headers.get("Content-Length") or 0)
            if length > MAX_BODY:
                self._send(Response(413, b'{"error": "body too large"}'), origin)
                self.close_connection = True
                return
            body = self.rfile.read(length) if length else b""
            self._send(api.handle(method, self.path, body), origin)

        def do_GET(self) -> None:
            self._dispatch("GET")

        def do_POST(self) -> None:
            self._dispatch("POST")

        def do_OPTIONS(self) -> None:
            rejected, origin = self._reject()
            if rejected:
                self._send(Response(403, b'{"error": "forbidden"}'), None)
                return
            self.send_response(204)
            if origin:
                self.send_header("Access-Control-Allow-Origin", origin)
                self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
                self.send_header("Access-Control-Allow-Headers", "Content-Type, Range")
                self.send_header("Access-Control-Max-Age", "600")
                self.send_header("Vary", "Origin")
            self.send_header("Content-Length", "0")
            self.end_headers()

        def log_message(self, format: str, *args: object) -> None:  # noqa: A002
            pass  # the app polls often; stay quiet

    return Handler


def make_server(backend: Backend, port: int = DEFAULT_PORT) -> ThreadingHTTPServer:
    """Port 0 picks a free port; read it back from `server.server_address`."""
    server = ThreadingHTTPServer((HOST, port), make_handler(Api(backend)))
    server.daemon_threads = True
    return server


REPO_ROOT = Path(__file__).resolve().parents[2]


def _exit_when_stdin_closes(server: ThreadingHTTPServer) -> None:
    try:
        while sys.stdin.buffer.read(4096):
            pass
    except (OSError, ValueError):
        pass
    server.shutdown()


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="InstaFind local engine API")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--mock", action="store_true", help="serve canned results, no models")
    parser.add_argument("--data-dir", type=Path, default=REPO_ROOT / "data")
    parser.add_argument("--models-dir", type=Path, default=REPO_ROOT / "models")
    parser.add_argument(
        "--exit-on-stdin-close",
        action="store_true",
        help="shut down when stdin closes (the app holds it open, so a crashed app takes us down)",
    )
    args = parser.parse_args(argv)

    if args.mock:
        demo = args.data_dir / "demo" / "operating-systems.pdf"  # made by scripts/seed_demo.py
        backend: Backend = MockBackend(demo if demo.is_file() else None)
    else:
        from engine.api.real import open_engine

        try:
            backend = open_engine(args.data_dir, args.models_dir)
        except FileNotFoundError as exc:
            raise SystemExit(f"{exc}\n(or start with --mock)") from None
    server = make_server(backend, args.port)
    kind = "mock" if args.mock else f"index in {args.data_dir}"
    print(f"InstaFind engine API ({kind}) on http://{HOST}:{server.server_address[1]}", flush=True)
    if args.exit_on_stdin_close:
        threading.Thread(target=_exit_when_stdin_closes, args=(server,), daemon=True).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        if hasattr(backend, "close"):
            backend.close()


if __name__ == "__main__":
    main()

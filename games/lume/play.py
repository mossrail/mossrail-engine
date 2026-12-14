#!/usr/bin/env python3
"""Transport the native campaign over loopback, using Python's standard library."""
import argparse
import base64
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import selectors
import subprocess
from tempfile import TemporaryDirectory
from threading import Lock
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent


class Player:
    def __init__(self, binary, work):
        self.work = work
        self.binary = binary
        self.lock = Lock()
        self.child = None

    def request(self, values):
        with self.lock:
            if self.child is None or self.child.poll() is not None:
                self.child = subprocess.Popen(
                    [str(self.binary), "game", "session", "--in", str(ROOT / "campaign.json"), "--out", self.work],
                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
                )
            values["new"] = True
            try:
                self.child.stdin.write(json.dumps(values) + "\n")
                self.child.stdin.flush()
                with selectors.DefaultSelector() as selector:
                    selector.register(self.child.stdout, selectors.EVENT_READ)
                    if not selector.select(8):
                        raise TimeoutError("Engine sem resposta")
                    line = self.child.stdout.readline(256 * 1024)
                answer = json.loads(line)
                if answer.get("ok"):
                    answer["images"] = [
                        "data:image/png;base64," + base64.b64encode((Path(self.work) / name).read_bytes()).decode("ascii")
                        for name in answer["images"]
                    ]
                return answer
            except (OSError, ValueError, TimeoutError):
                if self.child.poll() is None:
                    self.child.kill()
                self.child.wait()
                self.child = None
                raise


class Handler(BaseHTTPRequestHandler):
    def send_data(self, status, mime, body, cache="no-store"):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", len(body))
        self.send_header("Cache-Control", cache)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy",
                         "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
                         "img-src 'self' data:; media-src 'self'; base-uri 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = urlsplit(self.path).path
        files = {"/": ("index.html", "text/html; charset=utf-8"),
                 "/style.css": ("style.css", "text/css; charset=utf-8"),
                 "/app.js": ("app.js", "text/javascript; charset=utf-8")}
        if path in files:
            name, fmt = files[path]
            self.send_data(200, fmt, (ROOT / "web" / name).read_bytes())
            return
        if path.startswith("/assets/"):
            name = path.removeprefix("/assets/")
            if name and all(c.isascii() and (c.isalnum() or c in "-_.") for c in name):
                asset = ROOT / "assets" / name
                format_ = {".png": "image/png", ".wav": "audio/wav"}.get(asset.suffix)
                if format_ and asset.is_file():
                    self.send_data(200, format_, asset.read_bytes(), "public, max-age=1800")
                    return
        self.send_error(HTTPStatus.NOT_FOUND)

    def do_POST(self):
        if urlsplit(self.path).path != "/api/state":
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        if self.headers.get_content_type() != "application/json":
            self.send_error(HTTPStatus.UNSUPPORTED_MEDIA_TYPE)
            return
        try:
            count = int(self.headers.get("Content-Length", "0"))
            if not 1 <= count <= 128 * 1024:
                self.send_error(HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
                return
            values = json.loads(self.rfile.read(count))
            if not isinstance(values, dict):
                raise ValueError("expected object")
            answer = self.server.player.request(values)
            self.send_data(200 if answer["ok"] else 422, "application/json",
                           json.dumps(answer, ensure_ascii=False).encode("utf-8"))
        except (OSError, ValueError, TimeoutError):
            self.send_data(503, "application/json", b'{"ok":false,"message":"A engine local ficou indisponivel."}')

    def log_message(self, fmt, *args):
        pass


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Jogue Lume no navegador, com a Pixel Engine local.")
    parser.add_argument("--engine", type=Path, default=ROOT.parents[1] / "build" / "engine")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--bind", default="127.0.0.1")
    args = parser.parse_args()
    binary = args.engine.resolve()
    if not binary.is_file():
        parser.error(f"Compile ou forneça --engine. Caminho tentado: {binary}")
    with TemporaryDirectory(prefix="lume-web-") as work, ThreadingHTTPServer((args.bind, args.port), Handler) as server:
        server.player = Player(binary, work)
        print(f"Lume está em http://{args.bind}:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            if server.player.child and server.player.child.poll() is None:
                server.player.child.terminate()
                server.player.child.wait(timeout=3)

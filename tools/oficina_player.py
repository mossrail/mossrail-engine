"""Loopback-only interactive front end for the native Workshop stage. No gameplay logic here."""
import argparse
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
import secrets
import subprocess

WEB = Path(__file__).resolve().parent / "player"
MAX_RESPONSE = 1024 * 1024

class Engine:
    def __init__(self, executable, scene, record, space=False, saves=None):
        mode = ("workshop","session3d") if space else ("scene","session")
        args = [str(executable.resolve()), *mode, "--in", str(scene.resolve())]
        if space and saves: raise ValueError("checkpoints currently support 2D stages only")
        if saves: args.extend(["--saves", str(saves.resolve())])
        if record: args.extend(["--out", str(record.resolve())])
        self.process = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        try:
            self.initial = self.read()
            if self.initial.get("protocol") != 1: raise RuntimeError("engine did not start a Workshop session")
        except BaseException:
            self.close()
            raise

    def read(self):
        row = self.process.stdout.readline(MAX_RESPONSE + 1)
        if not row or len(row) > MAX_RESPONSE: raise RuntimeError("native session ended unexpectedly")
        return json.loads(row)

    def send(self, data):
        self.process.stdin.write(json.dumps(data,separators=(",",":")).encode() + b"\n")
        self.process.stdin.flush()
        return self.read()

    def close(self):
        if self.process.stdin and not self.process.stdin.closed: self.process.stdin.close()
        try: self.process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.process.terminate()
            self.process.wait(timeout=5)
        if self.process.stdout: self.process.stdout.close()

def server(engine, port):
    token = secrets.token_urlsafe(24)
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.0"
        def send(self, body, mime, status=200):
            self.send_response(status)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control","no-store")
            self.send_header("X-Content-Type-Options","nosniff")
            self.send_header("Content-Security-Policy","default-src 'self'; connect-src 'self'; frame-ancestors 'none'")
            self.end_headers()
            try: self.wfile.write(body)
            except BrokenPipeError: pass

        def json(self, obj, status=200):
            self.send(json.dumps(obj,ensure_ascii=False).encode(),"application/json; charset=utf-8",status)

        def local(self):
            host=f"127.0.0.1:{self.server.server_port}"
            return self.headers.get("Host")==host and self.headers.get("Origin",f"http://{host}")==f"http://{host}"

        def do_GET(self):
            if not self.local(): return self.send(b"Forbidden","text/plain",403)
            routes={"/":("index.html","text/html"),"/main.js":("main.js","text/javascript"),"/main.css":("main.css","text/css")}
            if self.path=="/info":
                return self.json({**engine.initial,"token":token})
            if self.path not in routes: return self.send(b"Not found","text/plain",404)
            name,mime=routes[self.path]
            self.send((WEB/name).read_bytes(),mime+"; charset=utf-8")

        def do_POST(self):
            if self.path!="/input": return self.send(b"Not found","text/plain",404)
            if not self.local() or not secrets.compare_digest(self.headers.get("X-Oficina-Session",""),token):
                return self.send(b"Forbidden","text/plain",403)
            try:
                length=int(self.headers.get("Content-Length","0"))
                if not 1<=length<=512: raise ValueError("invalid request size")
                obj=json.loads(self.rfile.read(length))
                if not isinstance(obj,dict): raise ValueError("invalid fields")
                if set(obj) in ({"save"},{"load"}):
                    if not engine.initial.get("checkpoint_storage"): raise ValueError("checkpoint storage is disabled")
                    if next(iter(obj.values())) not in ("auto","slot-1","slot-2","slot-3"):
                        raise ValueError("invalid checkpoint slot")
                elif set(obj)=={"inspect"}:
                    if obj["inspect"] is not True or engine.initial.get("dimension")==3:
                        raise ValueError("inspection not available for this stage")
                else:
                    if set(obj)-{"action","ticks","audio"}: raise ValueError("invalid fields")
                    if type(obj.get("ticks",1)) is not int or not 1<=obj.get("ticks",1)<=6: raise ValueError("invalid tick count")
                    if type(obj.get("audio",False)) is not bool or type(obj.get("action")) is not str: raise ValueError("invalid action")
                try: response=engine.send(obj)
                except (RuntimeError,BrokenPipeError) as error: return self.json({"ok":False,"error":str(error)},503)
                return self.json(response,200 if response.get("ok") else 400)
            except (ValueError,TypeError,UnicodeError) as error:
                return self.json({"ok":False,"error":str(error)},400)

        def log_message(self,*args): pass

        def setup(self):
            super().setup()
            self.connection.settimeout(3)

    return HTTPServer(("127.0.0.1",port),Handler)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine",default=Path("build/engine"),type=Path)
    parser.add_argument("--scene",required=True,type=Path)
    parser.add_argument("--record",type=Path)
    parser.add_argument("--saves",type=Path,help="existing directory for 2D checkpoint slots")
    parser.add_argument("--space",action="store_true",help="load the native 3D session rather than the 2D stage")
    parser.add_argument("--port",type=int,default=0)
    args=parser.parse_args()
    engine=Engine(args.engine,args.scene,args.record,args.space,args.saves)
    try:
        with server(engine,args.port) as http:
            print(f"http://127.0.0.1:{http.server_port}/",flush=True)
            try: http.serve_forever()
            except KeyboardInterrupt: pass
    finally: engine.close()

if __name__=="__main__": main()


#!/usr/bin/env python3
"""Ephemeral localhost TLS: verified name/CA, authenticated saves, no redirects."""
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import secrets
import json
import shutil
import ssl
import subprocess
import sys
import tempfile
from threading import Thread
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
from mossrail_save_https import https_authority, https_request
from mossrail_save_model import SaveFault
from mossrail_save_server import MAX_RESPONSE, make_server
from mossrail_save_store import Store


def generate_cert(home, prefix):
    cert, key = (home/(prefix + ext) for ext in (".pem", ".key"))
    subprocess.run(["openssl","req","-x509","-newkey","rsa:2048","-nodes","-sha256",
                    "-days","1","-subj","/CN=localhost","-addext","subjectAltName=DNS:localhost",
                    "-keyout",key,"-out",cert],check=True,capture_output=True,timeout=15)
    return cert,key


@contextmanager
def tls(server, cert, key):
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(cert,key)
    server.socket = context.wrap_socket(server.socket,server_side=True)
    with server:
        thread = Thread(target=lambda:server.serve_forever(poll_interval=.03),daemon=True)
        thread.start()
        try:
            yield f"https://localhost:{server.server_port}"
        finally:
            server.shutdown()
            thread.join(timeout=5)
            if thread.is_alive():
                raise RuntimeError("localhost TLS fixture did not stop")


@unittest.skipUnless(shutil.which("openssl"),"OpenSSL CLI generates ephemeral localhost-only TLS fixtures")
class SelfHostedHTTPS(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root=Path(cls.enterClassContext(tempfile.TemporaryDirectory(prefix="mossrail-save-tls-")))
        cls.cert,cls.key=generate_cert(cls.root,"single-test-host")
        cls.other,_=generate_cert(cls.root,"unrelated-test-host")

    def setUp(self):
        self.token=secrets.token_urlsafe(32)

    def reject(self, code, fn, *args):
        with self.assertRaises(SaveFault) as caught:
            fn(*args)
        self.assertEqual(caught.exception.code,code)
        self.assertNotIn(self.token,str(caught.exception))

    def test_real_private_store_roundtrip_with_verified_certificate(self):
        store=Store(self.root/"tls.sqlite3")
        server=make_server(store,{self.token:("server","match")})
        model={"version":2,"profile":{"id":"Agent","settings":{"sound":False},"preferences":{}},
               "worlds":{"Town":{"entities":{},"components":{},"checkpoint":None}}}
        with tls(server,self.cert,self.key) as origin:
            self.assertEqual(https_authority(origin,self.cert,self.token),{"scope":"server","owner":"match"})
            put=https_request(origin,self.cert,self.token,"PUT","round",{"expected":0,"state":model})
            self.assertEqual(put["state"],model)
            self.assertEqual(https_request(origin,self.cert,self.token,"GET","round"),put)
            self.reject("MR_SAVE_CONFLICT",https_request,origin,self.cert,self.token,"PUT","round",
                        {"expected":0,"state":model})
            self.reject("MR_SAVE_AUTH",https_authority,origin,self.cert,secrets.token_urlsafe(32))
        self.assertEqual(store.load("server","match","round"),put)

    def test_cli_checked_https_pulls_into_independent_backup_db(self):
        host=Store(self.root/"cli-remote.sqlite3")
        local=self.root/"cli-backup.sqlite3"
        model={"version":2,"profile":{"id":"tester","settings":{},"preferences":{"scale":2}},
               "worlds":{}}
        saved=host.commit("local","tester","one",model,expected=0)
        path=self.root/"cli-token"
        path.touch(mode=0o600)
        path.write_text(self.token)
        cli=ROOT/"tools/mossrail_save.py"
        with tls(make_server(host,{self.token:("local","tester")}),self.cert,self.key) as origin:
            proc=subprocess.run([sys.executable,cli,"--db",local,"sync","--scope","local",
                                 "--owner","tester","--slot","one","--direction","pull",
                                 "--https-origin",origin,"--ca-file",self.cert,"--token-file",path,
                                 "--expected","0"],cwd=ROOT,capture_output=True,timeout=15)
            self.assertEqual(proc.returncode,0,proc.stderr.decode())
            receipt=json.loads(proc.stdout)
            self.assertEqual(receipt["sha256"],saved["sha256"])
            self.assertNotIn(self.token.encode(),proc.stdout)
        self.assertEqual(Store(local).load("local","tester","one")["state"],model)

    def test_hostname_wrong_ca_and_non_origin_rejected_without_reflecting_paths(self):
        server=make_server(Store(self.root/"tls-no-write.sqlite3"),{self.token:("local","device")})
        with tls(server,self.cert,self.key) as origin:
            self.reject("MR_SAVE_HTTPS_TLS",https_authority,origin,self.other,self.token)
            self.reject("MR_SAVE_HTTPS_TLS",https_authority,origin.replace("localhost","127.0.0.1"),
                        self.cert,self.token)
            self.reject("MR_SAVE_HTTPS_CA",https_authority,origin,self.key,self.token)
            for value in (origin+"/",origin+"?id=bad",origin+"#",origin.replace("https","http"),
                          origin.replace("//","//alice@")):
                self.reject("MR_SAVE_HTTPS_ORIGIN",https_authority,value,self.cert,self.token)

    def test_redirect_and_oversize_response_rejected_without_followup(self):
        requests=[]
        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*args):
                pass
            def do_GET(self):
                requests.append(self.path)
                if self.path=="/v1/authority":
                    self.send_response(302)
                    self.send_header("Location","https://localhost:%d/elsewhere"%self.server.server_port)
                    self.send_header("Content-Length","0")
                else:
                    self.send_response(200)
                    self.send_header("Content-Type","application/json")
                    self.send_header("Content-Length",str(MAX_RESPONSE+1))
                self.end_headers()
        server=HTTPServer(("127.0.0.1",0),Handler)
        with tls(server,self.cert,self.key) as origin:
            self.reject("MR_SAVE_HTTPS_REDIRECT",https_authority,origin,self.cert,self.token)
            self.reject("MR_SAVE_STORAGE",https_request,origin,self.cert,self.token,"GET","slot")
        self.assertEqual(requests,["/v1/authority","/v1/slots/slot"])


if __name__=="__main__":
    unittest.main()

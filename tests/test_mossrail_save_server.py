#!/usr/bin/env python3
"""Exercise independent private stores through the real loopback transport."""
from contextlib import contextmanager, redirect_stderr
from http.client import HTTPConnection
from io import StringIO
import json
from pathlib import Path
import secrets
import sys
import tempfile
from threading import Thread
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"tools"))
from mossrail_save_model import SaveFault
from mossrail_save_server import client_authority, client_request, make_server
from mossrail_save_store import Store


def state(label):
    return {"version":2,"profile":{"id":"agent","settings":{"label":label},"preferences":{}},
            "worlds":{"Village":{"entities":{},"components":{},"checkpoint":None}}}


@contextmanager
def listening(store, bindings):
    with make_server(store, bindings) as server:
        worker = Thread(target=lambda:server.serve_forever(poll_interval=.03),daemon=True)
        worker.start()
        try:
            yield server
        finally:
            server.shutdown()
            worker.join(timeout=5)
            if worker.is_alive():
                raise RuntimeError("loopback server did not stop")


class SaveLoopback(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory(prefix="mossrail-save-http-")))
        self.host = Store(self.home/"host.sqlite3")
        self.device = Store(self.home/"device.sqlite3")
        self.local_token, self.host_token = (secrets.token_urlsafe(32) for _ in range(2))
        self.bindings = {self.local_token:("local","alex"), self.host_token:("server","alex")}
        self.port = self.enterContext(listening(self.host,self.bindings)).server_port

    def reject(self, code, token, method, slot, payload=None):
        with self.assertRaises(SaveFault) as caught:
            client_request(self.port,token,method,slot,payload)
        self.assertEqual(caught.exception.code,code)
        self.assertNotIn(token,str(caught.exception))

    def test_authenticated_namespaces_cas_and_sync_from_independent_private_store(self):
        slot = "slot.demo"
        self.assertEqual(client_authority(self.port,self.local_token),{"scope":"local","owner":"alex"})
        self.assertEqual(client_authority(self.port,self.host_token),{"scope":"server","owner":"alex"})
        initial = self.device.commit("local","alex",slot,state("portable copy"),expected=0)
        self.host.commit("server","alex",slot,state("host match"),expected=0)
        self.reject("MR_SAVE_NOT_FOUND",self.local_token,"GET",slot)
        self.reject("MR_SAVE_CONFLICT",self.local_token,"PUT",slot,{"expected":1,"state":initial["state"]})
        pushed = client_request(self.port,self.local_token,"PUT",slot,{"expected":0,"state":initial["state"]})
        self.assertEqual((pushed["rev"],pushed["sha256"]),(1,initial["sha256"]))
        self.assertEqual(client_request(self.port,self.local_token,"GET",slot),pushed)
        revised = client_request(self.port,self.local_token,"PUT",slot,{"expected":1,"state":state("new")})
        self.assertEqual(revised["rev"],2)
        self.reject("MR_SAVE_CONFLICT",self.local_token,"PUT",slot,{"expected":1,"state":state("stale")})
        match = client_request(self.port,self.host_token,"GET",slot)
        self.assertEqual((match["rev"],match["state"]),(1,state("host match")))
        self.assertEqual(self.device.load("local","alex",slot),initial)
        self.assertEqual(self.host.load("local","alex",slot),revised)

    def test_unauthorized_and_malformed_requests_do_not_reflect_private_inputs_or_write(self):
        secret = "private-placeholder-canary"
        log = StringIO()
        with redirect_stderr(log):
            self.reject("MR_SAVE_AUTH",secrets.token_urlsafe(32),"GET","main")
            self.reject("MR_SAVE_SCHEMA",self.local_token,"PUT","main",{"expected":True,"state":state(secret)})
            for method, route, payload, expected in (
                ("GET","/v1/other/"+secret,None,404),
                ("PUT","/v1/slots/main",b'{"expected":0,"secret":"'+secret.encode()+b'"}',400),
                ("PUT","/v1/slots/main",b'{"expected":0,"expected":1,"state":{}}',400),
                ("POST","/v1/slots/main",None,405),
            ):
                with self.subTest(method=method,expected=expected):
                    conn = HTTPConnection("127.0.0.1",self.port,timeout=4)
                    try:
                        conn.request(method,route,body=payload,headers={
                            "Authorization":"Bearer "+self.local_token,"Content-Type":"application/json"})
                        response=conn.getresponse()
                        wire=response.read()
                        self.assertEqual(response.status,expected)
                        self.assertIn("error",json.loads(wire))
                        self.assertNotIn(secret.encode(),wire)
                        self.assertNotIn(self.local_token.encode(),wire)
                        self.assertIsNone(response.getheader("Access-Control-Allow-Origin"))
                    finally:
                        conn.close()
        self.assertEqual(log.getvalue(),"")
        self.reject("MR_SAVE_NOT_FOUND",self.local_token,"GET","main")

    def test_server_bind_is_loopback_and_host_token_cannot_spill_other_scope(self):
        class WrongResult:
            def load(self,scope,owner,slot):
                return {"scope":"server","owner":owner,"slot":slot,"rev":1,"sha256":"0"*64,
                        "state":state("only for server records")}
        with listening(WrongResult(),self.bindings) as server:
            self.assertEqual(server.server_address[0],"127.0.0.1")
            with self.assertRaises(SaveFault) as caught:
                client_request(server.server_port,self.local_token,"GET","main")
            self.assertEqual(caught.exception.code,"MR_SAVE_STORAGE")
            self.assertNotIn("only for server",str(caught.exception))


if __name__ == "__main__":
    unittest.main()

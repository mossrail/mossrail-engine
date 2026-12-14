"""Native game checkpoint -> scoped asynchronous save -> exact native resume."""

from contextlib import contextmanager
import copy
import hashlib
import json
from pathlib import Path
import secrets
import sqlite3
import stat
import subprocess
import sys
import tempfile
from threading import Thread
import unittest

from native_checkpoints import segment

ROOT = Path(__file__).resolve().parents[1]
ENGINE = Path(sys.argv.pop(1)).resolve() if len(sys.argv)>1 else ROOT/"build/engine"
DEMO = ROOT/"demos/portable/ronda-neon"
sys.path.insert(0,str(ROOT/"tools"))

from mossrail_save_async import SaveQueue
from mossrail_save_model import SaveFault, encode
from mossrail_save_server import client_request, make_server
from mossrail_save_store import Store


def read(file):
    return json.loads(file.read_bytes())


def sha(data):
    return hashlib.sha256(data).hexdigest()


@contextmanager
def loopback(store, principals):
    server=make_server(store,principals,port=0)
    worker=Thread(target=lambda:server.serve_forever(poll_interval=.05),daemon=True)
    worker.start()
    try:
        host,port=server.server_address
        assert host=="127.0.0.1"
        yield port
    finally:
        server.shutdown()
        server.server_close()
        worker.join(timeout=5)


class SaveService(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)

    def run_native(self,frames,inp,name,*extra):
        output=self.root/name
        proc=subprocess.run([ENGINE,"--project",DEMO/"project.json","--input",inp,"--frames",str(frames),
                             "--headless","1","--ecs","1","--out",output,*map(str,extra)],
                            cwd=self.root,stdin=subprocess.DEVNULL,capture_output=True,timeout=25)
        self.assertEqual(0,proc.returncode,(proc.stdout,proc.stderr))
        return output

    def cli(self,db,command,key,*args,code=0):
        scope,owner,slot=key
        proc=subprocess.run([sys.executable,ROOT/"tools/mossrail_save.py","--db",db,command,
                             "--scope",scope,"--owner",owner,"--slot",slot,*map(str,args)],
                            cwd=self.root,stdin=subprocess.DEVNULL,capture_output=True,timeout=25)
        self.assertEqual(code,proc.returncode,(proc.stdout,proc.stderr))
        return json.loads(proc.stdout if code==0 else proc.stderr)

    def test_native_checkpoint_roundtrip_async_incremental_recovery_and_resume(self):
        owner,slot,key="reader","ronda",("local","reader","ronda")
        source_save=self.root/"source-native"
        script=DEMO/"input.json"
        first=self.run_native(100,script,"first","--save-root",source_save,"--save-slot",slot)
        original=(source_save/f"{slot}.save.json").read_bytes()
        certified=json.loads(original)
        self.assertEqual(100,certified["payload"]["state"]["next_frame"])
        ecs=read(first/"world.ecs.json")
        self.assertEqual(1,ecs["version"])
        self.assertTrue(ecs["slots"])
        self.assertTrue(ecs["types"])
        db=self.root/"saves.sqlite"
        store=Store(db)
        self.assertEqual(0o600,stat.S_IMODE(db.stat().st_mode))
        legacy={"version":1,"profile":{"id":owner,"options":{"language":"pt-BR"}},
                "worlds":{"ronda":{"entities":{"native_slots":ecs["slots"]},
                                   "components":{"native_types":ecs["types"]}}}}
        r1=store.commit(*key,legacy,expected=0)
        self.assertEqual(2,r1["state"]["version"])
        self.assertEqual({"id":owner,"settings":{},"preferences":{"language":"pt-BR"}},r1["state"]["profile"])
        self.assertIsNone(r1["state"]["worlds"]["ronda"]["checkpoint"])
        # Exercise the public native import, then combine its unchanged
        # engine-owned checkpoint with the migrated application settings.
        capture_db=self.root/"capture.sqlite"
        self.cli(capture_db,"capture-native",key,"--world","ronda","--checkpoint",
                 source_save/f"{slot}.save.json","--ecs",first/"world.ecs.json","--expected",0)
        captured=Store(capture_db).load(*key)["state"]["worlds"]["ronda"]
        self.assertEqual(ecs["slots"],captured["entities"]["slots"])
        self.assertEqual(ecs["types"],captured["components"]["types"])
        self.assertEqual(sha(original),captured["checkpoint"]["sha256"])
        with_checkpoint=copy.deepcopy(r1["state"])
        expected_checkpoint=copy.deepcopy(captured["checkpoint"])
        with_checkpoint["worlds"]["ronda"]["checkpoint"]=expected_checkpoint.copy()
        with SaveQueue(store) as queue:
            saved=queue.submit(*key,with_checkpoint,expected=1,autosave=True)
            with_checkpoint["worlds"]["ronda"]["checkpoint"]["envelope_b64"]=["caller change, not saved"]
            r2=saved.result(timeout=10)
            self.assertTrue(saved.autosave)
            self.assertEqual(2,r2["rev"])
            self.assertEqual(sha(encode(r2["state"])),r2["sha256"])
            self.assertEqual(expected_checkpoint,r2["state"]["worlds"]["ronda"]["checkpoint"])
            stats=store.stats(*key)
            changed=copy.deepcopy(r2["state"])
            changed["profile"]["settings"]["sound"]=False
            r3=queue.submit(*key,changed,expected=2).result(timeout=10)
            conflicted=queue.submit(*key,r2["state"],expected=2)
            with self.assertRaises(SaveFault) as denied:
                conflicted.result(timeout=10)
            self.assertEqual("MR_SAVE_CONFLICT",denied.exception.code)
        self.assertEqual(stats["chunks"]+1,store.stats(*key)["chunks"])
        self.assertEqual([3,2,1],[row["rev"] for row in store.history(*key)])
        self.assertEqual(r3,Store(db).load(*key))
        # Damage only the newest fixture revision's checksum. No native save
        # is changed, and an ordinary read must not silently become a backup.
        with sqlite3.connect(db) as cn:
            cn.execute("UPDATE revisions SET digest=? WHERE scope=? AND owner=? AND slot=? AND rev=3",
                       ("0"*64,*key))
        with self.assertRaises(SaveFault) as broken:
            store.load(*key)
        self.assertEqual("MR_SAVE_CORRUPT",broken.exception.code)
        backup=store.load(*key,recover=True)
        self.assertTrue(backup["recovered"])
        self.assertEqual((2,r2["sha256"]),(backup["rev"],backup["sha256"]))
        self.assertEqual(3,store.history(*key)[0]["rev"])

        # Emulate an independent backup/replica computer using a second local
        # database and the production transport, never the public Internet.
        replica=Store(self.root/"replica.sqlite")
        token=secrets.token_urlsafe(32)
        token_path=self.root/"client-token"
        token_path.write_text(token,encoding="ascii")
        token_path.chmod(0o600)
        restored_db=self.root/"received.sqlite"
        with loopback(replica,{token:("local",owner)}) as port:
            transfer=client_request(port,token,"PUT",slot,{"expected":0,"state":backup["state"]})
            self.assertEqual(backup["sha256"],transfer["sha256"])
            fetched=client_request(port,token,"GET",slot)
            self.assertEqual(transfer,fetched)
            pull=self.cli(restored_db,"sync",key,"--direction","pull","--port",port,
                          "--token-file",token_path,"--expected",0)
            self.assertEqual(backup["sha256"],pull["sha256"])
        self.assertEqual(1,replica.load(*key)["rev"])
        held=fetched["state"]["worlds"]["ronda"]
        self.assertEqual(ecs["slots"],held["entities"]["native_slots"])
        self.assertEqual(ecs["types"],held["components"]["native_types"])
        new_save=self.root/"restored-native"
        new_save.mkdir(mode=0o700)
        file=new_save/f"{slot}.save.json"
        self.cli(restored_db,"extract-native",key,"--world","ronda","--out",file)
        self.assertEqual(0o600,stat.S_IMODE(file.stat().st_mode))
        self.assertEqual(held["checkpoint"]["sha256"],sha(file.read_bytes()))
        self.assertEqual(original,file.read_bytes())
        tail=segment(script,100,self.root/"tail.json")
        resumed=self.run_native(100,tail,"resumed","--save-root",new_save,"--save-slot",slot,"--resume",1)
        baseline=self.run_native(200,script,"continuous")
        frames=read(resumed/"telemetry.json")
        self.assertEqual(("primary",100),(frames["restored_from"],frames["start_frame"]))
        self.assertEqual(read(first/"telemetry.json")["frames"]+frames["frames"],read(baseline/"telemetry.json")["frames"])
        self.assertEqual((baseline/"world.ecs.json").read_bytes(),(resumed/"world.ecs.json").read_bytes())

    def test_profile_and_authority_bearers_cannot_cross_save_namespaces(self):
        db=self.root/"local-sync.sqlite"
        store=Store(db)
        client=secrets.token_urlsafe(32)
        token_path=self.root/"client-token"
        token_path.write_text(client,encoding="ascii")
        token_path.chmod(0o600)
        authority=secrets.token_urlsafe(32)
        unfamiliar=secrets.token_urlsafe(32)
        other=secrets.token_urlsafe(32)
        profile={"version":2,"profile":{"id":"same-owner","settings":{"volume":30},"preferences":{}},
                 "worlds":{}}
        match={"version":2,"profile":{"id":"same-owner","settings":{},"preferences":{}},
               "worlds":{"match":{"entities":{"pawn":{"team":"blue"}},"components":{},"checkpoint":None}}}
        principals={client:("local","same-owner"),authority:("server","same-owner"),other:("local","observer")}
        with loopback(store,principals) as port:
            def request(token,method,slot="saved",payload=None):
                return client_request(port,token,method,slot,payload)
            saved=request(authority,"PUT",payload={"expected":0,"state":match})
            self.assertEqual("server",saved["scope"])
            for denied,code in ((client,"MR_SAVE_NOT_FOUND"),(other,"MR_SAVE_NOT_FOUND"),(unfamiliar,"MR_SAVE_AUTH")):
                with self.assertRaises(SaveFault) as error:
                    request(denied,"GET")
                self.assertEqual(code,error.exception.code)
            separate=request(client,"PUT",payload={"expected":0,"state":profile})
            self.assertEqual(("local",1), (separate["scope"],separate["rev"]))
            self.assertEqual(profile,request(client,"GET")["state"])
            self.assertEqual(match,request(authority,"GET")["state"])
            mismatched=self.cli(db,"sync",("server","same-owner","saved"),"--direction","push",
                                "--port",port,"--token-file",token_path,"--expected",0,code=2)
            self.assertEqual("MR_SAVE_AUTH",mismatched["diagnostic"])
            with self.assertRaises(SaveFault) as stale:
                request(client,"PUT",payload={"expected":0,"state":profile})
            self.assertEqual("MR_SAVE_CONFLICT",stale.exception.code)
        self.assertEqual(saved,store.load("server","same-owner","saved"))
        self.assertEqual(separate,store.load("local","same-owner","saved"))


if __name__=="__main__":
    unittest.main()

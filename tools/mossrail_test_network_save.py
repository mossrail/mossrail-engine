"""Local Unix peer authorization plus byte-identical native replay across a save."""
from hashlib import sha256
import json
from pathlib import Path
import shutil
import socket
import subprocess
import sys

from mossrail_agent_sdk import SDKError,UnixClient
from mossrail_document import fail


def run(root,engine,temp):
    demo=root/"demos/portable/ronda-neon"
    code=root/"tools/mossrail_save.py"
    inp=demo/"input.json"
    frame=100
    def check(ok,name):
        if not ok:
            fail("MR_TEST_NETWORK_SAVE",name)
    def command(name,*argv):
        try:
            r=subprocess.run(argv,cwd=root,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL,timeout=20,check=False)
        except (OSError,subprocess.TimeoutExpired):
            check(False,name)
        check(r.returncode==0,name)
    def load(path):
        check(0<path.stat().st_size<=16*1024**2,"Native evidence size.")
        return json.loads(path.read_bytes())

    scene=temp/"clareira.json"
    shutil.copyfile(root/"demos/scene-visual/clareira.json",scene)
    base_sha=sha256(scene.read_bytes()).hexdigest()
    client_end,peer=socket.socketpair(socket.AF_UNIX,socket.SOCK_STREAM)
    with client_end,peer:
        args=[root/"mossrail","--workspace",temp,"--engine",engine,"api","session-fd",
              "--fd",str(peer.fileno()),"--actor","test-reader","--method","scene.inspect"]
        with subprocess.Popen(args,pass_fds=(peer.fileno(),),stdin=subprocess.DEVNULL,
                              stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,cwd=root) as child:
            peer.close()
            try:
                with UnixClient.from_socket(client_end,timeout=10) as client:
                    req={"path":scene.name}
                    before=client.call("scene.inspect",req)
                    check(before["revision"]==base_sha,"Unix scene revision did not match the file.")
                    try:
                        client.call("scene.apply",{"path":scene.name,"expected_revision":base_sha,
                            "operations":[{"op":"set_local","id":"Batedora","local":{"position":[318,174]}}]})
                    except SDKError as exc:
                        check(exc.code=="MR_AGENT_IPC_METHOD" and exc.rpc_code==-32601,
                              "Unexpected write refusal category.")
                    else:
                        check(False,"Read-only RPC scope allowed a write.")
                    check(client.call("scene.inspect",req)==before,"Scene changed after refused write.")
            finally:
                try:child.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    child.kill();child.wait()
            check(child.returncode==0,"Unix session did not stop cleanly.")
    check(sha256(scene.read_bytes()).hexdigest()==base_sha,"Read-only scene mutated.")
    slot,restored=temp/"slot",temp/"restored"
    restored.mkdir(mode=0o700)
    prefix,tail,baseline=(temp/k for k in ("prefix","tail","baseline"))
    native=(engine,"--project",demo,"--headless","1","--ecs","1")
    command("Capture native prefix.",*native,"--input",inp,"--frames",str(frame),
            "--save-root",slot,"--save-slot","neon","--autosave","25","--out",prefix)
    checkpoint=slot/"neon.save.json"
    restored_path=restored/"neon.save.json"
    archive=(sys.executable,code,"--db",temp/"save.db")
    key=("--scope","local","--owner","tester","--slot","neon","--world","ronda")
    command("Persist native checkpoint.",*archive,"capture-native",*key,
            "--checkpoint",checkpoint,"--ecs",prefix/"world.ecs.json","--expected","0")
    command("Extract native checkpoint.",*archive,"extract-native",*key,"--out",restored_path)
    check(checkpoint.read_bytes()==restored_path.read_bytes(),"Restored checkpoint mismatched bytes.")
    events=load(inp)["events"]
    held=[e["keys"] for e in events if e["frame"]<=frame][-1]
    replay={"events":[{"frame":0,"keys":held},*[{**e,"frame":e["frame"]-frame}
                                              for e in events if e["frame"]>frame]]}
    suffix=temp/"suffix.json"
    suffix.write_text(json.dumps(replay),encoding="utf8")
    command("Run uninterrupted baseline.",*native,"--input",inp,"--frames",str(2*frame),"--out",baseline)
    command("Resume from extracted slot.",*native,"--input",suffix,"--frames",str(frame),"--resume","1",
            "--save-root",restored,"--save-slot","neon","--out",tail)
    a,b,c=(load(k/"telemetry.json") for k in (prefix,tail,baseline))
    check(b["start_frame"]==frame and b["restored_from"]=="primary","Native restored from wrong checkpoint.")
    check(len(a["frames"])==len(b["frames"])==frame and a["frames"]+b["frames"]==c["frames"],
          "Resumed native telemetry disagreed with continuous replay.")
    check(any(row.get("goal") is True or any(x.get("type")=="goal" for x in row.get("events",[]))
              for row in b["frames"]),"No goal in resumed native game.")
    check((tail/"world.ecs.json").read_bytes()==(baseline/"world.ecs.json").read_bytes(),
          "Resumed native ECS disagreed with continuous replay.")
    return {"status":"passed","unix_requests":3,"unix_refusals":1,"transport":"AF_UNIX socketpair",
            "checkpoint_byte_equal":True,"resumed_frames":frame,"replay_frames":2*frame,"ecs_byte_equal":True}

#!/usr/bin/env python3
"""Versioned local Mossrail saves and optional explicit private backup sync."""
import argparse
import base64
import binascii
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
import sys

from asset_inventory import InventoryError, project_root
from mossrail_document import Fault, decode, write_new
from mossrail_save_model import SaveFault, encode, identifier, state
from mossrail_save_store import Store
from mossrail_save_async import SaveQueue
from mossrail_save_server import client_authority, client_request, make_server

CAP = 4 * 1024 * 1024
TOKEN_CAP = 16 * 1024
CHECKPOINT_CAP = 768 * 1024
NATIVE_FORMAT = "mossrail/native-headless-checkpoint"
HEX = re.compile(r"[a-f0-9]{64}\Z", re.ASCII)


def need(test, code, message):
    if not test:
        raise SaveFault(code,message)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def secret_input(path, cap, private=False):
    with project_root(path.parent) as directory:
        fd=os.open(path.name,os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,dir_fd=directory)
        with os.fdopen(fd,"rb") as source:
            inode=os.fstat(source.fileno())
            need(stat.S_ISREG(inode.st_mode) and inode.st_nlink==1 and 0<inode.st_size<=cap,
                 "MR_SAVE_INPUT","A bounded regular input file is required.")
            need(not private or (inode.st_uid==os.getuid() and stat.S_IMODE(inode.st_mode)==0o600),
                 "MR_SAVE_SECRET","Credential files must be owned and permissioned 0600.")
            raw=source.read(cap+1)
            after=os.fstat(source.fileno())
            need(len(raw)==inode.st_size==after.st_size and inode.st_mtime_ns==after.st_mtime_ns,
                 "MR_SAVE_INPUT","The input changed while it was read.")
            return raw


def create_file(output, raw):
    with project_root(output.parent) as folder:
        write_new(folder,output.name,raw,mode=0o600)


def compact(data):
    return json.dumps(data,sort_keys=True,ensure_ascii=False,separators=(",",":"),allow_nan=False).encode("utf8")


def receipt(record):
    return {key:value for key,value in record.items() if key!="state"}


def native_wire(raw):
    """Check the exact inner payload bytes originally written by C++."""
    need(0<len(raw)<=CHECKPOINT_CAP,"MR_SAVE_NATIVE","The native checkpoint exceeds its allowed size.")
    prefix='{"payload":'
    text=raw.decode("utf8")
    need(text.startswith(prefix),"MR_SAVE_NATIVE","Expected a native checkpoint envelope.")
    payload,end=json.JSONDecoder().raw_decode(text,len(prefix))
    tail=text[end:]
    expected=digest(text[len(prefix):end].encode("utf8"))
    require=(',"sha256":"'+expected+'"}\n')
    need(hmac.compare_digest(tail.encode("utf8"),require.encode("utf8")),"MR_SAVE_NATIVE","Native checkpoint digest does not match.")
    payload=decode(text[len(prefix):end].encode("utf8"))  # duplicate keys are rejected
    need(type(payload) is dict and set(payload)=={"format","project_sha256","state","version"}
         and payload["format"]==NATIVE_FORMAT and type(payload["version"]) is int and payload["version"]==1
         and type(payload["project_sha256"]) is str and HEX.fullmatch(payload["project_sha256"])
         and type(payload["state"]) is dict and type(payload["state"].get("next_frame")) is int,
         "MR_SAVE_NATIVE","Native checkpoint payload is unsupported.")
    return payload


def from_native(owner, world, checkpoint_path, ecs_path):
    need(identifier(owner) and identifier(world),"MR_SAVE_INPUT","Invalid native profile or world ID.")
    raw=secret_input(checkpoint_path,CHECKPOINT_CAP)
    native_wire(raw)
    ecs=decode(secret_input(ecs_path,CAP))
    need(type(ecs) is dict and set(ecs)=={"version","types","slots"}
         and type(ecs["version"]) is int and ecs["version"]==1
         and type(ecs["types"]) is dict and type(ecs["slots"]) is list,
         "MR_SAVE_NATIVE","Expected the original typed ECS snapshot.")
    b64=base64.b64encode(raw).decode("ascii")
    packed={"format":NATIVE_FORMAT,"sha256":digest(raw),"envelope_b64":[b64[i:i+4096] for i in range(0,len(b64),4096)]}
    return state({"version":2,"profile":{"id":owner,"settings":{},"preferences":{}},
                  "worlds":{world:{"entities":{"slots":ecs["slots"],"version":ecs["version"]},
                                   "components":{"types":ecs["types"]},"checkpoint":packed}}})


def to_native(model,world):
    need(identifier(world) and world in model["worlds"],"MR_SAVE_NATIVE","Native world does not exist.")
    packed=model["worlds"][world]["checkpoint"]
    need(type(packed) is dict and set(packed)=={"format","sha256","envelope_b64"}
         and packed["format"]==NATIVE_FORMAT and type(packed["sha256"]) is str
         and HEX.fullmatch(packed["sha256"]) and type(packed["envelope_b64"]) is list
         and 1<=len(packed["envelope_b64"])<=256
         and all(type(s) is str and 1<=len(s)<=4096 for s in packed["envelope_b64"]),
         "MR_SAVE_NATIVE","No compatible native envelope in this world.")
    try:
        raw=base64.b64decode("".join(packed["envelope_b64"]),validate=True)
    except binascii.Error:
        raise SaveFault("MR_SAVE_NATIVE","Invalid native transport base64.") from None
    need(hmac.compare_digest(digest(raw),packed["sha256"]),"MR_SAVE_NATIVE","Native outer digest does not match.")
    native_wire(raw)
    return raw


def address(sub):
    sub.add_argument("--scope",choices=("local","server"),required=True)
    sub.add_argument("--owner",required=True)
    sub.add_argument("--slot",required=True)


def maxrev(text):
    if not text.isascii() or not text.isdecimal() or not 1<=len(text)<=9:
        raise argparse.ArgumentTypeError("expected revision 0..999999999")
    return int(text)


def parse():
    main=argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    main.add_argument("--db",required=True,type=Path)
    subs=main.add_subparsers(dest="action",required=True)
    def add(name,help,scope=True):
        entry=subs.add_parser(name,help=help,allow_abbrev=False)
        if scope:address(entry)
        return entry
    put=add("put","Validate, migrate and commit a new revision")
    put.add_argument("state_file",type=Path)
    put.add_argument("--expected",type=maxrev,required=True)
    put.add_argument("--autosave",action="store_true",help="Queue an asynchronous save and report its receipt after completion")
    get=add("get","Read the current checked state or explicitly recover a prior revision")
    get.add_argument("--recover",action="store_true")
    get.add_argument("--out",type=Path,help="Write only the private state document to an unused file")
    add("history","List revision identifiers and checksums")
    add("stats","Report counts of unique payload chunks and revisions")
    native=add("capture-native","Import an actual engine checkpoint plus typed ECS")
    native.add_argument("--world",required=True)
    native.add_argument("--checkpoint",type=Path,required=True)
    native.add_argument("--ecs",type=Path,required=True)
    native.add_argument("--expected",type=maxrev,required=True)
    restore=add("extract-native","Export original native checkpoint bytes to a new private file")
    restore.add_argument("--world",required=True)
    restore.add_argument("--out",type=Path,required=True)
    restore.add_argument("--recover",action="store_true")
    sync=add("sync","Synchronize an explicitly authorized backup over loopback or pinned HTTPS")
    sync.add_argument("--direction",choices=("push","pull"),required=True)
    carrier=sync.add_mutually_exclusive_group(required=True)
    carrier.add_argument("--port",type=int,help="Use a same-host service on 127.0.0.1")
    carrier.add_argument("--https-origin",help="Operator-owned HTTPS origin only, no path")
    sync.add_argument("--ca-file",type=Path,help="Local private CA bundle, required for HTTPS")
    sync.add_argument("--token-file",type=Path,required=True)
    sync.add_argument("--expected",type=maxrev,required=True,help="Revision of the destination")
    serve=add("serve","Run an optional loopback-only authorized save host",False)
    serve.add_argument("--bindings",type=Path,required=True)
    serve.add_argument("--port",type=int,default=0)
    return main.parse_args()


def dispatch(args):
    store=Store(args.db)
    if args.action=="serve":
        bindings=decode(secret_input(args.bindings,TOKEN_CAP,private=True))
        need(type(bindings) is dict and 1<=len(bindings)<=64 and
             all(type(v) is list and len(v)==2 for v in bindings.values()),
             "MR_SAVE_SECRET","Expected private token-to-authority bindings.")
        with make_server(store,{k:tuple(v) for k,v in bindings.items()},args.port) as server:
            print(compact({"host":"127.0.0.1","port":server.server_port}).decode(),flush=True)
            try:server.serve_forever()
            except KeyboardInterrupt:pass
        return None

    scope,owner,slot=args.scope,args.owner,args.slot
    need(identifier(owner) and identifier(slot),"MR_SAVE_INPUT","Invalid save owner or slot.")
    key=(scope,owner,slot)
    if args.action=="put":
        model=state(decode(secret_input(args.state_file,CAP)))
        if args.autosave:
            with SaveQueue(store) as worker:
                result=worker.submit(*key,model,args.expected,autosave=True).result(timeout=20)
        else:result=store.commit(*key,model,args.expected)
        return receipt(result)
    if args.action=="get":
        result=store.load(*key,recover=args.recover)
        if args.out:
            create_file(args.out,encode(result["state"])+b"\n")
            return receipt(result)
        return result
    if args.action=="history":return store.history(*key)
    if args.action=="stats":return store.stats(*key)
    if args.action=="capture-native":
        model=from_native(owner,args.world,args.checkpoint,args.ecs)
        return receipt(store.commit(*key,model,args.expected))
    if args.action=="extract-native":
        record=store.load(*key,recover=args.recover)
        create_file(args.out,to_native(record["state"],args.world))
        return receipt(record)
    token=secret_input(args.token_file,256,private=True).decode("ascii").strip()
    need(bool(args.https_origin)==bool(args.ca_file),"MR_SAVE_SYNC","Explicit HTTPS requires a local CA file.")
    if args.https_origin:
        from mossrail_save_https import https_authority, https_request
        authority=https_authority(args.https_origin,args.ca_file,token)
        def request(method, name, value=None):
            return https_request(args.https_origin,args.ca_file,token,method,name,value)
    else:
        authority=client_authority(args.port,token)
        def request(method, name, value=None):
            return client_request(args.port,token,method,name,value)
    need(authority=={"scope":scope,"owner":owner},
         "MR_SAVE_AUTH","The token is not authorized for this save scope and owner.")
    if args.direction=="push":
        source=store.load(*key)
        remote=request("PUT",slot,{"expected":args.expected,"state":source["state"]})
        return receipt(remote)
    remote=request("GET",slot)
    need(type(remote) is dict and remote.get("scope")==scope and remote.get("owner")==owner
         and remote.get("slot")==slot and type(remote.get("sha256")) is str
         and hmac.compare_digest(digest(encode(remote.get("state"))),remote["sha256"]),
         "MR_SAVE_SYNC","The remote backup did not pass scope and integrity checks.")
    return receipt(store.commit(*key,remote["state"],args.expected))


def main():
    args=parse()
    try:
        result=dispatch(args)
        if result is not None:print(compact(result).decode())
    except SaveFault as error:
        # Only controlled diagnostics; never print a path, payload, or token.
        print(compact({"ok":False,"diagnostic":error.code}).decode(),file=sys.stderr)
        return 2
    except (OSError,ValueError,Fault,InventoryError,sqlite3.Error,TimeoutError):
        print('{"ok":false,"diagnostic":"MR_SAVE_IO"}',file=sys.stderr)
        return 2
    return 0


if __name__=="__main__":
    sys.exit(main())

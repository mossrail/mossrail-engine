"""Bounded, detached world data and position diffs."""
from copy import deepcopy
import hashlib
import hmac
import json
import math
import re

from mossrail_document import Fault

H=re.compile(r"[a-f0-9]{64}\Z")
Q=re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}\.[A-Za-z0-9][A-Za-z0-9_-]{0,63}\Z")
LIMIT=512*1024


def need(ok,message):
    if not ok:raise Fault("MR_WORLD_STATE",message)


def encode(data):
    try:
        raw=json.dumps(data,ensure_ascii=False,sort_keys=True,allow_nan=False,separators=(",",":")).encode()
    except (UnicodeError,ValueError,TypeError,RecursionError):
        raise Fault("MR_WORLD_STATE","Invalid world state JSON.") from None
    need(len(raw)<=LIMIT,"World state exceeds its byte limit.")
    return raw


def detach(value):
    count=0
    text_bytes=0
    def charge(x,limit):
        nonlocal text_bytes
        try:n=len(x.encode("utf-8"))
        except UnicodeError:raise Fault("MR_WORLD_STATE","Invalid world state Unicode.") from None
        text_bytes+=n
        need(n<=limit and text_bytes<=LIMIT,"World state text exceeds its byte limit.")
        return x
    def read(x,depth):
        nonlocal count
        count+=1
        need(depth<=20 and count<=8192,"World state exceeds its structural limits.")
        typ=type(x)
        if x is None or typ is bool:return x
        if typ is int:
            need(-2**63<=x<2**63,"World integer must fit signed 64 bits.")
            return x
        if typ is float:
            need(math.isfinite(x),"World state must be finite.")
            return x
        if typ is str:return charge(x,8192)
        if typ is list:
            need(len(x)<=1024,"World list exceeds its length limit.")
            return [read(item,depth+1) for item in x]
        need(typ is dict and len(x)<=1024 and all(type(i) is str and 1<=len(i)<=256 for i in x),
             "World maps need bounded text keys.")
        return {charge(i,256):read(x[i],depth+1) for i in sorted(x)}
    result=read(value,0)
    encode(result)
    return result


def persistent(rows,known):
    need(type(rows) is dict and all(type(k) is str and Q.fullmatch(k) and type(v) is dict
                  and (known is None or k in known) for k,v in rows.items()),
         "Expected object state for known persistent IDs.")


class WorldState:
    def __init__(self,manifest_sha256,globals_initial):
        need(type(manifest_sha256) is str and H.fullmatch(manifest_sha256)
             and type(globals_initial) is dict,"Expected a pinned world and global defaults.")
        self.pin=manifest_sha256
        self.current=detach({"global":globals_initial,"persistent":{}})

    def inspect(self):
        return deepcopy(self.current)

    def update(self,global_patch,persistent_patch,known):
        need(type(global_patch) is dict,"Global patch must be an object.")
        persistent(persistent_patch,known)
        patch=detach({"global":global_patch,"persistent":persistent_patch})
        data=self.inspect()
        data["global"].update(patch["global"])
        for name,value in patch["persistent"].items():
            data["persistent"].setdefault(name,{}).update(value)
        self.current=detach(data)
        return self.inspect()

    def save(self):
        payload={"version":1,"manifest_sha256":self.pin,**self.inspect()}
        return {"payload":payload,"sha256":hashlib.sha256(encode(payload)).hexdigest()}

    def restore(self,snapshot,allowed_persistent=None):
        need(type(snapshot) is dict and set(snapshot)=={"payload","sha256"} and
             type(snapshot["sha256"]) is str and H.fullmatch(snapshot["sha256"]),"Invalid snapshot envelope.")
        p=snapshot["payload"]
        need(type(p) is dict and set(p)=={"version","manifest_sha256","global","persistent"}
             and type(p["version"]) is int and p["version"]==1 and p["manifest_sha256"]==self.pin
             and type(p["global"]) is dict,"Snapshot version or world does not match.")
        persistent(p["persistent"],allowed_persistent)
        data=detach({"global":p["global"],"persistent":p["persistent"]})
        need(hmac.compare_digest(hashlib.sha256(encode({"version":1,"manifest_sha256":self.pin,**data})).hexdigest(),
                                 snapshot["sha256"]),"Snapshot hash does not match.")
        self.current=data
        return self.inspect()


def scene_diff(before,after):
    return {"added":sorted(after.keys()-before.keys()),"removed":sorted(before.keys()-after.keys()),
            "moved":[{"id":k,"before":list(before[k]["position"]),"after":list(after[k]["position"])}
                     for k in sorted(before.keys()&after.keys())
                     if before[k]["position"]!=after[k]["position"]]}

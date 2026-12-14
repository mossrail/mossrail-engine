"""Inert, hash-chained local meter with no imputed token usage."""
from copy import deepcopy
from hashlib import sha256
import json
import re
from time import monotonic_ns

SCHEMA="mossrail.agent-benchmark-budget/v1"
METHOD=re.compile(r"[a-z][a-z0-9_.-]{0,63}\Z")


class BudgetExceeded(ValueError):
    pass


def digest(obj):
    return sha256(json.dumps(obj,sort_keys=True,separators=(",",":"),ensure_ascii=True,
                             allow_nan=False).encode("ascii")).hexdigest()


class Meter:
    def __init__(self,*,max_wall_ms,max_tool_calls,allowed_tools,max_tokens=None,token_counter=None):
        if (type(max_wall_ms) is not int or not 1<=max_wall_ms<=3600000 or
            type(max_tool_calls) is not int or not 1<=max_tool_calls<=128 or
            not isinstance(allowed_tools,(set,list,tuple)) or not 1<=len(allowed_tools)<=64 or
            not all(type(t) is str and METHOD.fullmatch(t) for t in allowed_tools) or
            len(set(allowed_tools))!=len(allowed_tools) or
            token_counter is not None and not callable(token_counter) or
            max_tokens is not None and (token_counter is None or type(max_tokens) is not int or max_tokens<0)):
            raise ValueError("Invalid measured session configuration.")
        self.clock=monotonic_ns()
        self.counter=token_counter
        self.last=0
        self.base=self._raw() if token_counter is not None else None
        self.events=[];self.result=None;self.reason=None;self.busy=False
        self.header={"schema":SCHEMA,"limits":{"wall_ms":max_wall_ms,"tool_calls":max_tool_calls,"tokens":max_tokens},
                     "allowed_tools":sorted(allowed_tools),
                     "token_mode":"provider-counter" if token_counter is not None else "unmeasured"}
        self.chain=digest(self.header)

    def _raw(self):
        n=self.counter()
        if type(n) is not int or not 0<=n<=10**15:
            raise ValueError("Counter did not return a measured cumulative integer.")
        return n

    def sample(self):
        wall=(monotonic_ns()-self.clock)//1_000_000
        tokens=None
        if self.counter is not None:
            try:
                tokens=self._raw()-self.base
                if tokens<self.last:
                    raise ValueError
                self.last=tokens
            except Exception:
                tokens=self.last;self.reason=self.reason or "counter-unavailable"
        if wall>self.header["limits"]["wall_ms"]:
            self.reason=self.reason or "wall_ms"
        cap=self.header["limits"]["tokens"]
        if cap is not None and tokens>cap:self.reason=self.reason or "tokens"
        return wall,tokens

    def call(self,method,callback,*args,**kwargs):
        if self.result is not None or self.busy or method not in self.header["allowed_tools"] or not callable(callback):
            raise ValueError("Invalid bounded measurement call.")
        before,t0=self.sample()
        if len(self.events)>=self.header["limits"]["tool_calls"]:
            self.reason=self.reason or "tool_calls"
        if self.reason:raise BudgetExceeded(self.reason)
        self.busy=True
        good=False
        try:
            data=callback(*args,**kwargs)
            good=True
        finally:
            self.busy=False
            wall,t=self.sample()
            entry={"sequence":len(self.events)+1,"method":method,"outcome":"ok" if good else "error",
                   "wall_ms":wall,"elapsed_ms":wall-before,"tokens":t,
                   "tokens_delta":t-t0 if t is not None else None,"previous_sha256":self.chain}
            self.chain=digest(entry)
            self.events.append({**entry,"sha256":self.chain})
        if self.reason:raise BudgetExceeded(self.reason)
        return data

    def finish(self,*,completed):
        if type(completed) is not bool or self.busy:
            raise ValueError("Explicit sealed completion is required.")
        if self.result is not None:return deepcopy(self.result)
        wall,t=self.sample()
        state=("budget_exceeded" if self.reason in ("wall_ms","tokens","tool_calls") else
               "complete" if not self.reason and completed and self.events and all(e["outcome"]=="ok" for e in self.events)
               else "incomplete")
        report={**self.header,"status":state,"reason":self.reason,
                "measured":{"wall_ms":wall,"tool_calls":len(self.events),"tokens":t},
                "events":self.events,"chain_sha256":self.chain}
        self.result={**report,"receipt_sha256":digest(report)}
        return deepcopy(self.result)


def verify(doc):
    try:
        if doc["schema"]!=SCHEMA or type(doc["events"]) is not list or not 0<=len(doc["events"])<=128 or             doc["measured"]["tool_calls"]!=len(doc["events"]):return False
        chain=digest({k:doc[k] for k in ("schema","limits","allowed_tools","token_mode")})
        for i,e in enumerate(doc["events"],1):
            if e["sequence"]!=i or e["previous_sha256"]!=chain:return False
            chain=digest({k:v for k,v in e.items() if k!="sha256"})
            if e["sha256"]!=chain:return False
        return doc["chain_sha256"]==chain and doc["receipt_sha256"]==digest({k:v for k,v in doc.items() if k!="receipt_sha256"})
    except (KeyError,TypeError,ValueError,AttributeError,RecursionError):
        return False

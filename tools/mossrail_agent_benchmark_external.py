"""Declared-only inventory of external engine executables; never launches them."""
import os
from pathlib import Path
import re

COMMANDS={
 "unity":["-batchmode","-nographics","-quit","-projectPath","$AUTHORIZED_PROJECT",
          "-executeMethod","MossrailBench.Entry.Run","-logFile","$LOCAL_LOG"],
 "unreal":["$AUTHORIZED_UPROJECT","-run=MossrailBench","-unattended","-NullRHI","-NoSound","-stdout"],
 "godot":["--headless","--path","$AUTHORIZED_PROJECT","--script","res://benchmark.gd"],
}
PREREQUISITES={
 "unity":"Approved Unity activation and independently reviewed editor method MossrailBench.Entry.Run.",
 "unreal":"Approved Unreal EULA/project and independently reviewed commandlet MossrailBench.",
 "godot":"Authorized project and independently reviewed local res://benchmark.gd.",
}


def inventory(paths,hosts=None):
    hosts={} if hosts is None else hosts
    if (type(paths) is not dict or paths.keys()-COMMANDS.keys() or type(hosts) is not dict or
        hosts.keys()-COMMANDS.keys() or any(type(v) is not str or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}",v)
                                           for v in hosts.values())):
        raise ValueError("Expected explicitly declared local engine paths and host labels.")
    rows=[]
    for engine,args in sorted(COMMANDS.items()):
        value=paths.get(engine)
        executable=None
        if value is not None:
            if type(value) is not str or not value.startswith("/") or len(value)>4096 or not value.isprintable():
                raise ValueError("Expected an absolute explicit tool path.")
            try:
                path=Path(value).resolve(strict=True)
                if path.is_file() and os.access(path,os.X_OK):
                    executable=str(path)
            except (OSError,RuntimeError):
                pass
        rows.append({"engine":engine,"host_label":hosts.get(engine),"status":"not-declared" if value is None else
                     "available-unverified" if executable is not None else "unavailable",
                     "measurements":None,"runtime_verified":False,"license_verified":False,
                     "handoff":{"requires_operator_approval":True,"shell":False,
                                "argv":[executable or "$APPROVED_EXECUTABLE",*args],
                                "requirements":[PREREQUISITES[engine],
                                                "Use independent authorized copies and schema-pinned test input.",
                                                "Respect local sandbox, timeout, and same plan identity."]}})
    return {"schema":"mossrail.external-benchmark-inventory/v1","executed":False,
            "receipt_schema":"mossrail.agent-benchmark-receipt/v1","engines":rows}

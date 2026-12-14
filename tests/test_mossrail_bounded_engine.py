#!/usr/bin/env python3
"""Exercise the native engine and benign resource/isolation probes."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
from mossrail_bounded_engine import Limits, RunnerError, run_engine  # noqa: E402

ENGINE=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else ROOT/"build/engine"
PROBE=r"""
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/resource.h>
#include <sys/socket.h>
#include <sys/types.h>
#include <time.h>
#include <unistd.h>
int main(void) {
#if JOB == 0
    struct rlimit memory;
    if (getrlimit(RLIMIT_AS, &memory) || memory.rlim_cur != (size_t)96*1024*1024) return 1;
    if (getenv("MR_TEST_ENV_MARKER")) return 2;
    if (open(HOST_MARKER, O_RDONLY) >= 0 || errno != ENOENT) return 3;
    if (open("/work/probe-result", O_CREAT|O_WRONLY, 0600) >= 0 || errno != EROFS) return 4;
    if (socket(AF_INET, SOCK_STREAM, 0) >= 0 || errno != EPERM) return 5;
    if (fork() >= 0 || errno != EPERM) return 6;
    volatile size_t request = (size_t)120*1024*1024;
    if (malloc(request) != NULL) return 7;
    puts("pixel-engine 9.9.9");
    return 0;
#elif JOB == 1
    const struct timespec wait = {3,0};
    nanosleep(&wait, NULL);
#elif JOB == 2
    volatile unsigned n=0;
    for (;;) n+=1;
#elif JOB == 3
    char bytes[2048] = {-1};
    for (int n=0; n<100; ++n) (void)write(STDOUT_FILENO, bytes, sizeof bytes);
#elif JOB == 4
    fputs("MR_TEST_PRIVATE_STDERR_DO_NOT_RETURN",stderr);
    return 9;
#endif
    return 0;
}
"""


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def error(code, fn, *args, **kwargs):
    try:
        fn(*args,**kwargs)
    except RunnerError as e:
        assert e.code==code,(e.code,str(e),code)
        assert "MR_TEST_PRIVATE_STDERR_DO_NOT_RETURN" not in str(e)
        return e.diagnostic
    raise AssertionError(f"Expected {code}.")


def main():
    pin=digest(ENGINE)
    version=run_engine(ENGINE,pin,"version")
    assert version["result"]["version"]=="1.0.3"
    assert version["isolation"]["network"]=="seccomp-socket-deny"
    native=subprocess.check_output([str(ENGINE),"runtime-check"])
    assert run_engine(ENGINE,pin,"runtime-check")["result"]==json.loads(native)
    path=ROOT/"fixtures/scene-graph/stage.json"
    native=subprocess.check_output([str(ENGINE),"scene-graph","resolve",str(path)])
    scene=json.loads(path.read_bytes())
    scene["embedded_metadata"]={"path":"/outside","content":"not sent"}
    assert run_engine(ENGINE,pin,"scene-graph-resolve",scene=scene)["result"]==json.loads(native)
    error("MR_BOUND_OPERATION",run_engine,ENGINE,pin,"--shell")
    error("MR_BOUND_PIN",run_engine,ENGINE,"0"*64,"version")
    error("MR_BOUND_POLICY",run_engine,ENGINE,pin,"version",limits=Limits(cpu_seconds=0))
    error("MR_BOUND_INPUT",run_engine,ENGINE,pin,"scene-graph-resolve",scene=b'{"version":1,"version":1,"nodes":[]}')
    error("MR_BOUND_ENGINE",run_engine,ENGINE,pin,"scene-graph-resolve",
          scene={"version":1,"nodes":[{"id":"a","parent":"absent"}]})
    with tempfile.TemporaryDirectory(prefix="mossrail-process-probe-") as temp:
        work=Path(temp)
        marker=work/"outside.txt"
        marker.write_text("ephemeral marker")
        c=work/"probe.c"
        c.write_text(PROBE)
        os.environ["MR_TEST_ENV_MARKER"]="not inherited"
        try:
            for job in range(5):
                target=work/f"probe-{job}"
                subprocess.run(["gcc","-O2","-static",f"-DJOB={job}",
                                '-DHOST_MARKER='+json.dumps(str(marker)),str(c),"-o",str(target)],
                               check=True,capture_output=True,timeout=20)
                trusted=digest(target) # Explicitly trusted test-only binary.
                if job==0:
                    result=run_engine(target,trusted,"version",limits=Limits(address_mib=96))
                    assert result["result"]["version"]=="9.9.9"
                    assert result["limits"]["address_mib"]==96
                elif job==1:
                    error("MR_BOUND_WALL",run_engine,target,trusted,"version",limits=Limits(wall_ms=400))
                elif job==2:
                    error("MR_BOUND_CPU",run_engine,target,trusted,"version",limits=Limits(wall_ms=5000,cpu_seconds=1))
                elif job==3:
                    error("MR_BOUND_OUTPUT",run_engine,target,trusted,"version",limits=Limits(output_bytes=512))
                else:
                    error("MR_BOUND_ENGINE",run_engine,target,trusted,"version")
        finally:
            os.environ.pop("MR_TEST_ENV_MARKER",None)
        assert marker.read_text()=="ephemeral marker"
        assert not (work/"probe-result").exists()
    print("Bounded native: real CLI, ELF pin, no mounted outside paths, read-only stage, no env/sockets/forks, address/CPU/wall/output caps, no stderr disclosure.")


if __name__=="__main__":
    main()

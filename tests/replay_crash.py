"""E2E for private crash receipts with real Mossrail and an inert local ELF fixture."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "demos/portable/ronda-neon"
PRIVATE = "PRIVATE_DIAGNOSTIC_DO_NOT_EXPORT"
FIXTURE = r'''
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/resource.h>
#include <sys/stat.h>
#include <unistd.h>

int main(int argc, char** argv) {
    const char *out = NULL;
    int frames=0;
    for(int i=1;i+1<argc;i+=2) {
        if(!strcmp(argv[i],"--out"))out=argv[i+1];
        if(!strcmp(argv[i],"--frames"))frames=atoi(argv[i+1]);
    }
    struct rlimit core, file;
    if(!out||getrlimit(RLIMIT_CORE,&core)||core.rlim_cur!=0||
       getrlimit(RLIMIT_FSIZE,&file)||file.rlim_cur>32*1024*1024)return 87;
    char dst[4096], raw[1024];
    if(mkdir(out,0700)||snprintf(dst,sizeof(dst),"%s/telemetry.json",out)>=(int)sizeof(dst))return 88;
    FILE* stream=fopen(dst,"wb");
    if(!stream)return 89;
    fprintf(stream,"{\"version\":1,\"frame_count\":%d,\"visual_diagnostics\":false,\"frames\":[\n",frames);
    fputs("{\"frame\":0,\"goal\":false,\"entities\":[],\"events\":[{\"private\":\"PRIVATE_DIAGNOSTIC_DO_NOT_EXPORT\"}],\"collisions\":[],\"warnings\":[]},\n",stream);
    fputs("{\"frame\":1,\"truncated\":",stream);
    fclose(stream);
    fprintf(stdout,"PRIVATE_DIAGNOSTIC_DO_NOT_EXPORT stdout %s\n",out);
    fprintf(stderr,"PRIVATE_DIAGNOSTIC_DO_NOT_EXPORT stderr %s\n",out);
    memset(raw,'x',sizeof(raw));
    for(int i=0;i<2048;i++) {
        fwrite(raw,sizeof(raw),1,stdout);
        fwrite(raw,sizeof(raw),1,stderr);
    }
    if(frames==13)return 37;
    if(frames==14){raise(SIGABRT);return 38;}
    if(frames==15){sleep(5);return 39;}
    return 90;
}
'''


def encoded(data):
    return (json.dumps(data, sort_keys=True, ensure_ascii=True, separators=(",", ":")) + "\n").encode()


def exercise(engine):
    with tempfile.TemporaryDirectory(prefix="mossrail-crash-test-") as temp:
        root = Path(temp)
        project = shutil.copytree(DEMO, root / "do-not-export-project")
        subprocess.run([ROOT / "mossrail", "--workspace", project, "project", "migrate", "--id", "local-crash"],
                       capture_output=True, check=True, timeout=20)
        source = root / "intentional.c"
        source.write_text(FIXTURE)
        fixture = root / "intentional"
        subprocess.run(["cc", "-O2", str(source), "-o", str(fixture)], capture_output=True, check=True, timeout=30)

        def call(action, output, *args, rc=0, binary=engine, local=project, error=None):
            proc = subprocess.run([sys.executable, ROOT / "tools/replay_crash.py", action,
                                   "--engine", binary, "--project", local, "--out", output, *map(str, args)],
                                  capture_output=True, check=False, timeout=45)
            assert proc.returncode == rc, (args, proc.returncode, proc.stdout, proc.stderr)
            assert PRIVATE.encode() not in proc.stdout and not proc.stderr
            assert str(root).encode() not in proc.stdout and b"do-not-export-project" not in proc.stdout
            report = json.loads(proc.stdout)
            if error:
                assert report.get("diagnostic", {}).get("code") == error, report
            return report

        real = root / "real.json"
        good = call("run", real, "--frames", 200, "--input", project / "input.json")
        assert good["outcome"] == {"kind": "completed", "exit_code": 0, "signal": None,
                                   "last_complete_tick": 199, "telemetry_complete": True}
        real_clone = root / "real-again.json"
        assert call("reproduce", real_clone, "--receipt", real)["matched"]
        assert real.read_bytes() == real_clone.read_bytes()

        changed = root / "bad-pin.json"
        for frames, kind, code, sig in ((13, "exit", 37, None),
                                        (14, "signal", None, signal.SIGABRT),
                                        (15, "timeout", None, None)):
            receipt = root / f"{kind}.json"
            result = call("run", receipt, "--frames", frames, "--timeout-ms", 750, binary=fixture, rc=1)
            assert result["outcome"] == {"kind": kind, "exit_code": code, "signal": sig,
                                         "last_complete_tick": 0, "telemetry_complete": False}
            receipt_bytes = receipt.read_bytes()
            assert len(receipt_bytes) < 1200 and PRIVATE.encode() not in receipt_bytes
            assert str(root).encode() not in receipt_bytes and b"do-not-export-project" not in receipt_bytes
            document = json.loads(receipt_bytes)
            payload = document["payload"]
            assert document["sha256"] == hashlib.sha256(encoded(payload)).hexdigest()
            assert payload["pins"]["engine_sha256"] == hashlib.sha256(fixture.read_bytes()).hexdigest()
            repeat = root / f"{kind}-again.json"
            assert call("reproduce", repeat, "--receipt", receipt, binary=fixture)["matched"]
            assert repeat.read_bytes() == receipt_bytes
            call("reproduce", changed, "--receipt", receipt, rc=2, error="MR_CAPSULE_ENGINE")
            assert not changed.exists()

        saved = json.loads(real.read_bytes())
        proof = deepcopy(saved)
        proof["payload"]["input"]["events"].clear()
        forged = root / "forged.json"
        forged.write_bytes(encoded(proof))
        call("reproduce", changed, "--receipt", forged, rc=2, error="MR_CRASH_PIN")
        proof = deepcopy(saved)
        proof["payload"]["path"] = "../outside"
        proof["sha256"] = hashlib.sha256(encoded(proof["payload"])).hexdigest()
        forged.write_bytes(encoded(proof))
        call("reproduce", changed, "--receipt", forged, rc=2, error="MR_CRASH_RECEIPT")
        link = root / "symbolic"
        link.symlink_to(real)
        call("reproduce", changed, "--receipt", link, rc=2, error="MR_CRASH_IO")
        dirty = shutil.copytree(project, root / "dirty")
        (dirty / "sprites/keeper.json").write_text("{}")
        call("reproduce", changed, "--receipt", real, rc=2, local=dirty, error="MR_CAPSULE_PROJECT")
        assert not changed.exists()
        before = real.read_bytes()
        call("run", real, "--frames", 10, rc=2, error="MR_CAPSULE_EXISTS")
        assert real.read_bytes() == before
    print("Native crash receipt: Ronda Neon completed 200 ticks and reproduced; deliberate exit/SIGABRT/timeout reproduced; safe progress, pins and redaction checked.")


if __name__ == "__main__":
    exercise(Path(sys.argv[1]).resolve())

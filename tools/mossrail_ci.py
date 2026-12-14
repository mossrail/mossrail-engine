#!/usr/bin/env python3
"""One local CI/CD transaction, used by the hosted workflow without deployment credentials."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path,PurePosixPath
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile

import source_release
from mossrail_build_artifacts import inspect_bytes
from mossrail_ci_cache import restore,store
from mossrail_ci_inventory import inventory
from mossrail_ci_release import package,verify,_version
from mossrail_ci_security import scan
from mossrail_ci_static import scan as static_scan
from mossrail_document import Fault,Workspace,encode,fail

ROOT=Path(__file__).resolve().parents[1]
PY=Path(sys.executable).resolve()
PREFIX="pixel-engine-oficina/"
COMPILERS={"gcc":"/usr/bin/g++","gcc-13":"/usr/bin/g++-13","gcc-14":"/usr/bin/g++-14"}
MAX_SNAPSHOT=128*1024**2
TEXT_EXT={".py",".sh",".bash",".cpp",".hpp",".cc",".h",".json",".toml",".yaml",".yml",".js",".mjs",".html",".md"}


def need(ok,code,message):
    if not ok:
        fail("MR_CI_"+code,message)


def pin(data):
    return sha256(data).hexdigest()


def file_pin(path):
    with path.open("rb") as src:
        return __import__("hashlib").file_digest(src,"sha256").hexdigest()


def extract(snapshot,stage):
    paths=[]
    total=0
    with tarfile.open(snapshot,"r:gz") as archive:
        for m in archive:
            need(m.name.startswith(PREFIX) and m.isfile() and len(paths)<4096 and
                 0<=m.size<=24*1024**2,"SOURCE","Source snapshot has an unsupported archive entry.")
            name=m.name[len(PREFIX):]
            q=PurePosixPath(name)
            need(q.parts and not q.is_absolute() and q.as_posix()==name and ".." not in q.parts
                 and "\\" not in name and not any(ord(c)<32 for c in name) and name not in paths,
                 "SOURCE","Source snapshot contains an unsafe or duplicate path.")
            total+=m.size
            need(total<=MAX_SNAPSHOT,"SOURCE","Source snapshot exceeds the expanded size budget.")
            target=stage.joinpath(*q.parts)
            target.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
            data=archive.extractfile(m).read(m.size+1)
            need(len(data)==m.size,"SOURCE","Source snapshot entry was truncated.")
            with target.open("xb") as f:
                f.write(data)
            target.chmod(0o700 if m.mode&0o100 else 0o600)
            paths.append(name)
    manifest=stage/"OFICINA-MANIFEST.sha256"
    need(manifest.is_file(),"SOURCE","Source snapshot has no checksum manifest.")
    listed={}
    for line in manifest.read_text().splitlines():
        digest,sep,name=line.partition("  ")
        need(sep and re.fullmatch(r"[a-f0-9]{64}",digest) and name not in listed,
             "SOURCE","Malformed source checksum row.")
        listed[name]=digest
    need(set(listed)==set(paths)-{"OFICINA-MANIFEST.sha256"} and
         all(file_pin(stage/name)==digest for name,digest in listed.items()),
         "SOURCE","Source checksums do not match the staged snapshot.")
    return sorted(listed)


def static_paths(paths):
    out=[p for p in paths if p=="tools/mossrail_ci.py" or p.startswith("tools/mossrail_ci_") and p.endswith(".py")]
    out.extend(p for p in ("fixtures/ci/dependencies.json","install.sh") if p in paths)
    return sorted(set(out))


def security_paths(paths):
    included=(".github/workflows/","tools/mossrail_ci_","core/","cli/")
    return [s for s in paths if s in ("Makefile","install.sh","mossrail","tools/mossrail_ci.py") or
            s.startswith(included) and Path(s).suffix in TEXT_EXT]


def transaction(args,out,data):
    def step(name,operation):
        row={"phase":name,"status":"running"}
        data["steps"].append(row)
        try:
            result=operation()
        except BaseException:
            row["status"]="failed"
            raise
        row["status"]="passed"
        return result

    with tempfile.TemporaryDirectory(prefix="mossrail-stage-",dir=out) as temp:
        base=Path(temp)
        snap=base/"source.tar.gz"
        work=base/"source"
        work.mkdir(mode=0o700)
        tmp=base/"private-tmp"; tmp.mkdir(mode=0o700)
        home=base/"private-home"; home.mkdir(mode=0o700)
        env={"PATH":"/usr/bin:/bin","HOME":str(home),"TMPDIR":str(tmp),"LC_ALL":"C",
             "TZ":"UTC","SOURCE_DATE_EPOCH":"1","PYTHONDONTWRITEBYTECODE":"1",
             "LIBGL_ALWAYS_SOFTWARE":"1","EGL_PLATFORM":"surfaceless","MESA_SHADER_CACHE_DISABLE":"true"}

        def invoke(name,argv,timeout,want_json=False):
            log=base/("step-"+name+".log")
            with log.open("w+b") as stream:
                proc=subprocess.run([str(PY),str(work/"tools/mossrail_ci_isolated.py"),*map(str,argv)],
                                    cwd=work,env=env,close_fds=True,stdin=subprocess.DEVNULL,
                                    stdout=stream,stderr=subprocess.STDOUT,timeout=timeout,check=False)
                stream.seek(0)
                blob=stream.read(32*1024**2+1)
            data["steps"][-1].update(exit=proc.returncode,output_sha256=pin(blob),output_bytes=len(blob))
            need(proc.returncode==0,"STEP",f"Command failed during {name}; report contains code and output digest.")
            if want_json:
                return json.loads(blob)
            return blob

        source_sha,count=step("snapshot",lambda:source_release.package(snap))
        paths=step("extract-and-verify",lambda:extract(snap,work))
        data["source"]={"sha256":source_sha,"files":count}
        data["isolation"]=step("isolation",lambda:invoke("isolation",["--probe"],10,True))
        need(data["isolation"]=={"network_socket_denied":True,"private_socketpair_available":True},
             "ISOLATION","The network restriction probe did not return the expected result.")
        with Workspace(work,work/"build/engine",read_only=True) as w:
            def style():
                r=static_scan(w,static_paths(paths))
                data["static"]=r
                need(r["ok"],"STATIC","CI source did not meet the scoped syntax or format rule.")
            step("static-and-format",style)
        def security():
            r=scan(work,security_paths(paths))
            data["security"]=r
            need(r["passed"],"SECURITY","Source or workflow security check failed.")
        step("credential-and-workflow-policy",security)
        def dependencies():
            selected=[s for s in paths if not s.startswith(".")]
            r=inventory(work,exported_paths=selected)
            data["inventory"]=r
            need(not r["export_policy"]["reference_entries_present"] and not r["export_policy"]["denied_components"],
                 "LICENSE","A prohibited export entry or declared license blocks candidate packaging.")
        step("dependency-and-license-inventory",dependencies)
        exe=Path(COMPILERS[args.compiler])
        need(exe.is_file(),"TOOLCHAIN","Selected compiler is not installed.")
        def toolchain():
            version=invoke("compiler",[exe,"--version"],10).splitlines()[0].decode("utf8")
            return {"compiler":exe.name,"version":version,"sha256":file_pin(exe),
                    "platform":platform.system()+"-"+platform.machine(),
                    "make_sha256":file_pin(Path("/usr/bin/make"))}
        data["toolchain"]=step("toolchain",toolchain)
        recipe=pin(b"\0".join((work/p).read_bytes() for p in
                               ("Makefile","tools/mossrail_ci.py","tools/mossrail_ci_isolated.py")))
        identity={"profile":"linux-release-"+args.compiler,"source_sha256":source_sha,
                  "toolchain_sha256":pin(encode(data["toolchain"])),"recipe_sha256":recipe}
        data["build_identity"]=identity
        builder=work/"build"; builder.mkdir(mode=0o700)
        engine=builder/"engine"
        data["cache"]={"status":"disabled"}
        if args.cache:
            data["cache"]=step("cache-restore",lambda:restore(args.cache,identity,engine))
        if not engine.is_file():
            step("compile",lambda:invoke("compile",["/usr/bin/make","-j3",f"CXX={exe}","build/engine"],1200))
            if args.cache:
                data["cache_store"]=step("cache-store",lambda:store(args.cache,identity,engine))
        data["artifact"]=step("inspect-binary",lambda:inspect_bytes(engine.read_bytes()))
        def benchmark():
            r=invoke("native-regression",[PY,work/"tools/native_benchmark.py","--engine",engine],45,True)
            data["benchmark"]=r
            need(r.get("ok") and r.get("passed_cases")==3,"REGRESSION","Native regression oracle failed.")
        step("benchmark-and-regression",benchmark)
        step("requirements-ledger",lambda:invoke("requirements-ledger",[PY,work/"tests/requirements_ledger.py"],15))
        if args.profile=="package":
            dest=base/"delivery";dest.mkdir(mode=0o700)
            inputs=[("Mossrail-source.tar.gz","source",snap),("engine-linux-"+platform.machine(),
                    "binary",engine)]
            for name,_,src in inputs:
                shutil.copyfile(src,dest/name)
            changelog=dest/"CHANGELOG.md"
            shutil.copyfile(work/"CHANGELOG.md",changelog)
            spec={"version":args.version,"changelog":{"path":"CHANGELOG.md","sha256":file_pin(changelog)},
                  "artifacts":[{"name":name,"kind":kind,"path":name,"sha256":file_pin(dest/name)}
                               for name,kind,_ in inputs]}
            if args.commit:spec["commit"]=args.commit
            name=f"Mossrail-{args.version}.tar.gz"
            with Workspace(dest,engine,read_only=False) as payload:
                result=step("assemble-candidate",lambda:package(payload,name,spec))
                step("verify-candidate",lambda:verify(payload,name,result["sha256"]))
            # Source and binary are local candidates; no GitHub release side effect.
            need(not (out/name).exists(),"OUTPUT","Candidate archive already exists.")
            os.rename(dest/name,out/name)
            data["release"]={**result,"promotion_review_required":not data["inventory"]["export_policy"]["release_ready"],
                             "distribution":"local-release-candidate-only"}
    data["status"]="passed"


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    sub=cli.add_subparsers(dest="command",required=True)
    run=sub.add_parser("run")
    run.add_argument("--profile",required=True,choices=("validate","package"))
    run.add_argument("--compiler",choices=tuple(COMPILERS),default="gcc")
    run.add_argument("--out",type=Path,required=True)
    run.add_argument("--cache",type=Path)
    run.add_argument("--version")
    run.add_argument("--commit")
    args=cli.parse_args()
    out=args.out
    if (not out.is_absolute() or out.resolve().is_relative_to(ROOT) or out.resolve()!=out
            or not out.parent.is_dir() or out.exists()):
        cli.error("Use a fresh absolute output directory outside the checkout.")
    if args.cache and (not args.cache.is_absolute() or args.cache.resolve().is_relative_to(ROOT)
                       or args.cache.resolve()!=args.cache or args.cache==out):
        cli.error("The cache must be an explicit separate absolute path outside the checkout.")
    if args.profile=="package":
        try: _version(args.version)
        except Fault: cli.error("Specify a SemVer --version for local candidates.")
    if args.commit and not re.fullmatch(r"[a-f0-9]{40}",args.commit):
        cli.error("Invalid Git commit pin.")
    out.mkdir(mode=0o700)
    receipt={"schema":"mossrail.ci/v1","profile":args.profile,"status":"failed","steps":[],"published":False}
    try:
        transaction(args,out,receipt)
    except Fault as exc:
        receipt["failure"]={k:exc.data[k] for k in ("code","message")}
    except (OSError,ValueError,subprocess.TimeoutExpired,tarfile.TarError) as exc:
        receipt["failure"]={"code":"MR_CI_PROCESS","message":type(exc).__name__}
    (out/"report.json").write_bytes(encode(receipt))
    print(json.dumps({"status":receipt["status"],"report":str(out/"report.json"),
                      **({"failure":receipt["failure"]} if "failure" in receipt else {})},ensure_ascii=False))
    return 0 if receipt["status"]=="passed" else 1


if __name__=="__main__":
    sys.exit(main())

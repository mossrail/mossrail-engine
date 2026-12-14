"""One CI/CD flow: checked source, isolated native build, cache and immutable release candidate."""
from hashlib import file_digest,sha256
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
from mossrail_ci_cache import restore
from mossrail_ci_release import verify
from mossrail_ci_security import audit_workflow,scan
from mossrail_document import Workspace


def scenario():
    with tempfile.TemporaryDirectory(prefix="accept-mossrail-ci-") as label:
        root=Path(label)
        out,cache=root/"release",root/"cache"
        cache.mkdir(mode=0o700)
        cmd=[sys.executable,str(ROOT/"tools/mossrail_ci.py"),"run","--profile","package",
             "--out",str(out),"--cache",str(cache),"--version","0.1.0-ci"]
        process=subprocess.run(cmd,cwd=ROOT,capture_output=True,text=True,timeout=1260)
        receipt=json.loads((out/"report.json").read_bytes())
        if process.returncode or receipt.get("status")!="passed":
            print(json.dumps(receipt,ensure_ascii=False,indent=2),file=sys.stderr)
            raise AssertionError("CI candidate did not pass")
        assert receipt["isolation"]=={"network_socket_denied":True,"private_socketpair_available":True}
        assert receipt["security"]["passed"] and receipt["static"]["ok"]
        assert receipt["benchmark"]["passed_cases"]==3 and receipt["benchmark"]["native_invocations_succeeded"]==9
        assert not receipt["published"] and not receipt["release"]["published"]
        assert [e["phase"] for e in receipt["steps"] if e["status"]!="passed"]==[]
        assert receipt["cache"]["status"]=="miss" and receipt["cache_store"]["status"]=="stored"
        name=receipt["release"]["path"]
        candidate=verify(out,name,receipt["release"]["sha256"])
        assert len(candidate["manifest"]["artifacts"])==2 and (out/name).is_file()
        target=root/"fetch"
        target.mkdir(mode=0o700)
        identity=receipt["build_identity"]
        restored=restore(cache,identity,target/"engine")
        with (target/"engine").open("rb") as f:
            assert file_digest(f,"sha256").hexdigest()==receipt["artifact"]["sha256"]
        assert restored["status"]=="hit" and restore(cache,dict(identity,recipe_sha256="0"*64),
                                                       target/"wrong-engine")["status"]=="miss"
        assert not (target/"wrong-engine").exists()

        # Safe negative controls: reject a deliberately insecure workflow declaration,
        # a placeholder private-key marker, and an absent destination binding.
        draft="on: [pull_request_target]\njobs:\n  sample:\n    steps:\n      - uses: actions/checkout@v4\n"
        assert {x["code"] for x in audit_workflow(draft,"policy.yml")}=={
            "MR_CI_SECURITY_PR_TARGET","MR_CI_SECURITY_PR_PERMISSIONS_MISSING",
            "MR_CI_SECURITY_ACTION_PIN","MR_CI_SECURITY_CHECKOUT_CREDENTIALS"}
        indicator="-----BEGIN "+"PRIVATE KEY"+"-----"
        (target/"credentials.txt").write_text(indicator+"\n")
        security=scan(target,["credentials.txt"])
        assert not security["passed"] and indicator not in json.dumps(security)
        assert receipt["inventory"]["export_policy"]["reference_entries_present"]==[]
        return {"ok":True,"scenario":"mossrail-build-to-release-candidate",
                "compiler":receipt["toolchain"]["version"],"binary_sha256":receipt["artifact"]["sha256"],
                "source_files":receipt["source"]["files"],"stages":[s["phase"] for s in receipt["steps"]],
                "benchmark_cases":receipt["benchmark"]["passed_cases"],"cache_after_build":restored["status"],
                "release_candidate_sha256":receipt["release"]["sha256"],
                "review_before_distribution":receipt["release"]["promotion_review_required"],
                "checks_redacted":True,"hosted_runs":0,"published":False}


if __name__=="__main__":
    print(json.dumps(scenario(),ensure_ascii=False,separators=(",",":")))

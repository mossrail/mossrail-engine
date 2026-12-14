#!/usr/bin/env python3
"""Verify a reviewed whole-file resolution without updating Git."""
import hashlib
import json
import subprocess

from test_mossrail_collab_merge import BRANCH, MergePlanCLI, PRIVATE, ROOT


def main():
    fixture = MergePlanCLI()
    fixture.setUp()
    try:
        conflict = "rooms/local.json"
        independent = "rooms/incoming.json"
        gone = "rooms/remove.json"
        incoming_files = {**fixture.incoming_files, conflict: b"new incoming position"}
        incoming = fixture.commit(incoming_files, "divergence", fixture.base)
        paths = [conflict, independent, gone, "rooms/mode.json"]
        plan = fixture.plan(paths, incoming=incoming)
        assert plan["conflicts"] == 1
        chosen = {**fixture.local_files, conflict: incoming_files[conflict], independent: incoming_files[independent],
                  "outside-unreviewed.txt": PRIVATE}
        del chosen[gone]
        good = fixture.commit(chosen, "explicit merge", fixture.local, incoming)
        wrong = fixture.commit({**chosen, conflict: b"not chosen"}, "wrong conflict", fixture.local, incoming)
        wrong_independent = fixture.commit({**chosen, independent:b"lost unrelated edit"},
                                          "wrong side", fixture.local,incoming)
        wrong_order = fixture.commit(chosen, "wrong ancestry", incoming, fixture.local)
        base = [str(ROOT/"mossrail"),"--workspace",str(fixture.bare),"collab","merge-verify",
                "--branch",BRANCH,"--base",fixture.base,"--local",fixture.local,"--incoming",incoming,
                *(x for path in paths for x in ("--path",path))]
        snapshot=fixture.snapshot()
        def call(candidate, *choices, digest=plan["plan_sha256"], error=None):
            args=[*base,"--candidate",candidate,"--plan",digest,
                  *(x for choice in choices for x in ("--resolve",choice))]
            p=subprocess.run(args,cwd=ROOT,capture_output=True,text=True,timeout=15)
            assert PRIVATE.decode() not in p.stdout+p.stderr
            assert fixture.snapshot()==snapshot
            if error:
                assert p.returncode and not p.stdout,(error,p)
                assert json.loads(p.stderr)["diagnostics"][0]["code"]==error,p.stderr
                return
            assert p.returncode==0 and not p.stderr,p.stderr
            receipt=json.loads(p.stdout)
            claim=receipt.pop("verification_sha256")
            assert claim==hashlib.sha256(json.dumps(receipt,sort_keys=True,ensure_ascii=True,
                                                   separators=(",",":")).encode("ascii")).hexdigest()
            return receipt
        receipt=call(good,conflict+"=incoming")
        assert receipt["schema"]=="mossrail.collab-merge-verification/v1"
        assert receipt["scope"]=="explicit-paths-only" and receipt["candidate_oid"]==good
        result={row["path"]:row for row in receipt["rows"]}
        assert result[conflict]["selected"]=="incoming" and result[conflict]["decision"]=="conflict"
        assert result[gone]["kind"]=="absent" and result["rooms/mode.json"]["kind"]=="executable"
        assert "outside-unreviewed.txt" not in result
        call(good,error="MR_COLLAB_MERGE_CHOICE")
        call(good,conflict+"=incoming",independent+"=local",error="MR_COLLAB_MERGE_CHOICE")
        call(good,conflict+"=incoming",digest="0"*64,error="MR_COLLAB_MERGE_PLAN")
        call(wrong,conflict+"=incoming",error="MR_COLLAB_MERGE_RESOLUTION")
        call(wrong_independent,conflict+"=incoming",error="MR_COLLAB_MERGE_RESOLUTION")
        call(wrong_order,conflict+"=incoming",error="MR_COLLAB_MERGE_PARENTS")
        assert fixture.git("rev-parse","refs/heads/mossrail/"+BRANCH)==fixture.local
    finally:
        fixture.doCleanups()
    print("Merge verification: exact parents, approved whole-file side, independent edits and explicit scope; bare repo unchanged.")


if __name__=="__main__":
    main()

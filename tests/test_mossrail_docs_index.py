#!/usr/bin/env python3
"""Verify documentation coverage, revision pins and stale-detection from the public CLI."""
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[1]
INDEX = "docs/agent-docs.v1.json"
TOOL = "tools/mossrail_docs_index.py"
LINK = re.compile(r"\[[^\]\n]+\]\(([^\s\n)]+)\)")

def run(root, *args, code=0):
    p = subprocess.run([sys.executable, root/TOOL, *args],
                       cwd=root, capture_output=True, text=True, timeout=12)
    assert p.returncode == code, (p.stdout, p.stderr, args)
    return p

def main():
    run(ROOT, "--check")
    official=subprocess.run([ROOT/"mossrail","docs","index"],cwd=ROOT,check=True,capture_output=True,timeout=8).stdout
    assert official==(ROOT/INDEX).read_bytes()
    assert subprocess.run([ROOT/"mossrail","docs","index","--check"],cwd=ROOT,timeout=8).returncode==0
    d = json.loads((ROOT/INDEX).read_bytes())
    m = json.loads((ROOT/"engine.layout.json").read_bytes())
    namespaces = {x["namespace"] for x in m["modules"]}
    guides = d["module_guides"]
    schema=json.loads((ROOT/"schemas/agent-docs.v1.schema.json").read_bytes())
    Draft202012Validator.check_schema(schema)
    Draft202012Validator(schema).validate(d)
    assert d["schema"] == "mossrail.agent-docs/v1"
    assert d["canonical_module_count"] == len(namespaces) == 20
    assert d["operating_directory_count"] + len(namespaces) == len(guides)
    assert namespaces <= set(guides)
    assets = [d["specification"], *guides.values(), *(e for files in d["sections"].values() for e in files)]
    for row in assets:
        raw = (ROOT/row["path"]).read_bytes()
        assert row["sha256"] == hashlib.sha256(raw).hexdigest() and row["bytes"] == len(raw)
    pinned = [*guides.values(), *d["sections"]["instructions"]]
    checked = 0
    for row in pinned:
        source = ROOT/row["path"]
        for target in LINK.findall(source.read_text()):
            if "://" in target or target.startswith(("#","mailto:")):
                continue
            path = (source.parent / target.split("#",1)[0]).resolve()
            assert path.is_relative_to(ROOT) and path.is_file(), (row["path"], target)
            checked += 1
    caps = json.loads(subprocess.run([ROOT/"mossrail","capabilities"],cwd=ROOT,check=True,
                                    capture_output=True,timeout=8).stdout)
    for name, item in caps["modules"].items():
        if "docs" in item:
            assert (ROOT/item["docs"]).is_file(), (name, item)
    with tempfile.TemporaryDirectory(prefix="mossrail-doc-index-test-") as dir:
        tmp = Path(dir)
        for path in {TOOL,INDEX,"engine.layout.json",*(e["path"] for e in assets)}:
            (tmp/path).parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(ROOT/path,tmp/path)
        before=(tmp/INDEX).read_bytes()
        run(tmp,"--write")
        assert (tmp/INDEX).read_bytes()==before
        with (tmp/"llms.txt").open("a") as f:
            f.write("\n! stale sentinel\n")
        assert "stale" in run(tmp,"--check",code=2).stderr
        assert (tmp/INDEX).read_bytes()==before
        run(tmp,"--write")
        assert (tmp/INDEX).read_bytes()!=before
        run(tmp,"--check")
        (tmp/"agent/AGENTS.md").unlink()
        assert "Missing indexed resource" in run(tmp,"--check",code=2).stderr
        (tmp/"agent/AGENTS.md").symlink_to(ROOT/"agent/AGENTS.md")
        assert "Symlinks not allowed" in run(tmp,"--check",code=2).stderr
    print(json.dumps({"canonical_modules":len(namespaces),"module_guides":len(guides),"internal_links":checked,
                      "capabilities_docs":len(caps["modules"]),"deterministic":True,"stale_readonly_failure":True,
                      "missing_and_symlink_rejected":True}))
if __name__ == "__main__":
    main()

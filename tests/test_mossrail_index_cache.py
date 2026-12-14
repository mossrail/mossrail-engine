"""Exercise actual opt-in project index reuse across independent CLI processes."""
from hashlib import sha256
import fcntl
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
from mossrail_index_cache import HEADER, KEY, LEAF, LOCK, MAX_DISK_BYTES, SNAPSHOT

CLI = ROOT / "tools/mossrail_project_index.py"
SECRET = "RAW_PAYLOAD_MUST_NEVER_APPEAR_IN_THE_CACHE"


def write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def case():
    with tempfile.TemporaryDirectory(prefix="mossrail-index-cache-test-") as folder:
        root = Path(folder)
        game = root / "game"
        game.mkdir()
        scene = game / "scene.json"
        config = game / "project.json"
        asset = game / "ambient.json"
        write(scene, {"version": 1, "nodes": [{"id": "EntradaA", "opaque_field": SECRET}],
                      "visual": {"sprites": {"EntradaA": {"data": "data:image/png;base64,"+SECRET}}}})
        write(config, {"version": 1, "genre": "topdown-rpg", "sfx": {"step": "ambient.json"},
                       "player": {"id": "Jogador", "dialogue": SECRET}, "secret_value": SECRET})
        asset.write_text("{}")
        data = game / ".mossrail" / LEAF / SNAPSHOT
        key, lock = data.with_name(KEY), data.with_name(LOCK)

        def call(*args, cwd=game, cache=True, rc=0):
            invocation = [sys.executable, CLI, cwd,"--source","scene.json","--source","project.json",*args]
            if cache:
                invocation.append("--cache")
            p = subprocess.run(invocation, capture_output=True, check=False, timeout=20)
            assert p.returncode == rc, (args, p.returncode, p.stdout, p.stderr)
            observed = p.stdout or p.stderr
            assert SECRET.encode() not in observed
            return json.loads(observed)

        plain = call(cache=False)
        assert "persistent_cache" not in plain["index"] and not data.parent.parent.exists()
        cold = call()
        assert cold["index"]["persistent_cache"] == {"status":"cold","hits":0,"saved":True}
        snapshot = data.read_bytes()
        assert stat.S_IMODE(data.parent.stat().st_mode) == 0o700
        assert stat.S_IMODE(data.stat().st_mode) == stat.S_IMODE(key.stat().st_mode) == 0o600
        assert 0 < len(snapshot) < MAX_DISK_BYTES and SECRET.encode() not in snapshot
        assert str(game).encode() not in snapshot and key.read_bytes() not in snapshot
        mtime = data.stat().st_mtime_ns
        warm = call()
        assert warm["index"]["persistent_cache"] == {"status":"loaded","hits":2,"saved":False}
        assert warm["index"]["reused_sources"] == 2 and data.stat().st_mtime_ns == mtime
        assert warm["rows"] == cold["rows"] == plain["rows"]
        assert len({warm["revision"], cold["revision"], plain["revision"]}) == 1

        # Fail if the parser is actually called in a fresh Python process.
        spy = """
import sys
import mossrail_project_index as m
def missed(*args):
    raise AssertionError("parser unexpectedly called")
m.parse = missed
x = m.ProjectIndex(sys.argv[1],persistent_cache=True)
assert x.refresh(["scene.json","project.json"])["persistent_cache"]["hits"] == 2
"""
        p = subprocess.run([sys.executable,"-c",spy,game],env={**os.environ,"PYTHONPATH":str(ROOT/"tools")},
                           capture_output=True,timeout=20)
        assert p.returncode == 0, p.stderr

        original_mtime = scene.stat().st_mtime_ns
        scene.write_bytes(scene.read_bytes().replace(b"EntradaA",b"EntradaB"))
        os.utime(scene, ns=(scene.stat().st_atime_ns,original_mtime))
        changed = call()
        assert changed["index"]["persistent_cache"]["hits"] == 1 and changed["revision"] != warm["revision"]
        assert any(row["name"]=="EntradaB" for row in changed["rows"])
        rejected = call("--expected-revision",warm["revision"],rc=2)
        assert rejected["error"]["code"]=="MR_INDEX_REVISION"

        # Asset references are resolved/stamped live even with a warm parse.
        asset.unlink()
        missing = call("--diagnostics")
        assert missing["index"]["persistent_cache"]["hits"]==2
        assert missing["revision"] != changed["revision"]
        assert any(row["code"] == "MR_INDEX_DANGLING" for row in missing["rows"])
        asset.write_text("{}")

        # A tamperer without the private key cannot forge a verified payload,
        # even if replacing the tag with a plain SHA-256 of the altered bytes.
        stored = data.read_bytes()
        payload = stored[len(HEADER)+32:].replace(b"EntradaB",b"FakeNode")
        tamper = HEADER + sha256(payload).digest() + payload
        assert tamper != stored
        data.write_bytes(tamper)
        call(cache=False)
        assert data.read_bytes()==tamper
        repaired = call()
        assert repaired["index"]["persistent_cache"]=={"status":"invalid","hits":0,"saved":True}
        assert any(row["name"]=="EntradaB" for row in repaired["rows"])
        assert not any(row["name"]=="FakeNode" for row in repaired["rows"])
        assert call()["index"]["persistent_cache"]["hits"]==2
        safe = data.read_bytes()

        with lock.open("rb") as handle:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            busy = call()
            assert busy["index"]["persistent_cache"] == {"status":"busy","hits":0,"saved":False}
            assert data.read_bytes()==safe
        data.write_bytes(b"x"*(MAX_DISK_BYTES+1))
        bound=call()
        assert bound["index"]["persistent_cache"]["status"]=="invalid" and data.stat().st_size<=MAX_DISK_BYTES

        other = shutil.copytree(game,root/"other")
        drift = call(cwd=other)
        assert drift["index"]["persistent_cache"]["status"]=="invalid"
        assert drift["index"]["persistent_cache"]["hits"]==0
        assert call(cwd=other)["index"]["persistent_cache"]["hits"]==2

        outside = root/"outside"
        outside.write_text(SECRET)
        data.unlink()
        data.symlink_to(outside)
        unsafe=call()
        assert unsafe["index"]["persistent_cache"]=={"status":"unavailable","hits":0,"saved":False}
        assert data.is_symlink() and outside.read_text()==SECRET
        data.unlink()
        os.mkfifo(data,0o600)
        assert call()["index"]["persistent_cache"]["status"]=="unavailable"
        assert stat.S_ISFIFO(data.lstat().st_mode)
        data.unlink()
        data.write_bytes(safe)
        data.chmod(0o644)
        assert call()["index"]["persistent_cache"]["status"]=="unavailable"
        assert data.read_bytes()==safe
    print("Project index cache: verified parser skip across processes, opt-in, exact-byte revisions, live assets, HMAC tampering, owner modes, quota, locks and unsafe paths.")


if __name__=="__main__":
    case()

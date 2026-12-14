"""A fixed defensive CAS exercise over separate local managed stdio sessions."""

from concurrent.futures import ThreadPoolExecutor, TimeoutError as RaceTimeout
from contextlib import ExitStack
from hashlib import sha256
import os
from pathlib import Path
import selectors
import signal
import subprocess
from tempfile import TemporaryDirectory
from threading import Barrier, BrokenBarrierError
from time import monotonic

from mossrail_document import Fault, decode, encode

BASE = Path(__file__).resolve().parents[1]
SPEC = "mossrail.governance-concurrency/v1"
REPORT = "mossrail.governance-concurrency-report/v1"
PROJECT = "concurrency-check"
SCENE = "rooms/test.json"
ORIGINAL = b'{"version":1,"nodes":[{"id":"Marker"}]}'
POSITIONS = {"alice": [2, 4], "bob": [6, 8]}
REVIEWER = "reviewer"
LIMIT = 512 * 1024
WAIT = 12


def need(ok, message):
    if not ok:
        raise Fault("MR_GOVERNANCE_CONCURRENCY", message)


def fixed_edit(revision, position, *, dry=False):
    return {"path": SCENE, "expected_revision": revision, "dry_run": dry,
            "operations": [{"op": "set_local", "id": "Marker",
                            "local": {"position": list(position)}}]}


def _digest(path):
    from mossrail_build_identity import file_identity
    return file_identity(path)["sha256"]


class Session:
    def __init__(self, project, policy, actor, engine, pin, write):
        self.buffer = bytearray()
        self.next_id = 0
        argv = [str(BASE / "mossrail"), "--workspace", str(project), "--engine", str(engine),
                "--engine-sha256", pin, "--access-policy", str(policy), "--project-id", PROJECT,
                "--session-actor", actor, "rpc"]
        if write:
            argv.append("--allow-write")
        self.process = subprocess.Popen(
            argv, cwd=BASE, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            start_new_session=True, env={"PATH": "/usr/local/bin:/usr/bin:/bin", "LC_ALL": "C.UTF-8",
                                          "PYTHONDONTWRITEBYTECODE": "1"},
        )

    def close(self):
        proc = self.process
        try:
            proc.stdin.close()
            proc.wait(timeout=2)
        except (OSError, subprocess.TimeoutExpired):
            if proc.poll() is None:
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            proc.wait(timeout=5)
        finally:
            proc.stdout.close()

    def call(self, method, params):
        self.next_id += 1
        seq = self.next_id
        self.process.stdin.write(encode({"jsonrpc": "2.0", "id": seq, "method": method, "params": params}))
        self.process.stdin.flush()
        deadline = monotonic()+WAIT
        with selectors.DefaultSelector() as select:
            select.register(self.process.stdout, selectors.EVENT_READ)
            while b"\n" not in self.buffer:
                left = deadline-monotonic()
                need(left > 0 and select.select(left), "Managed session did not respond before deadline.")
                part = os.read(self.process.stdout.fileno(), 8192)
                need(part and len(self.buffer)+len(part) <= LIMIT, "Managed session ended or exceeded its reply cap.")
                self.buffer.extend(part)
        end = self.buffer.index(10)
        reply = decode(bytes(self.buffer[:end]))
        del self.buffer[:end+1]
        need(type(reply) is dict and reply.get("jsonrpc") == "2.0" and reply.get("id") == seq
             and ("result" in reply) != ("error" in reply), "Invalid managed session reply.")
        return reply


def result(reply):
    value = reply.get("result")
    need(type(value) is dict, "Managed session refused a fixed positive probe.")
    return value


def code(reply):
    failure = reply.get("error", {})
    diagnostic = failure.get("data", {})
    return diagnostic.get("code")


def _round(host, engine, pin, number):
    project = host / "project"
    (project / "rooms").mkdir(parents=True)
    scene = project / SCENE
    scene.write_bytes(ORIGINAL)
    policy = host / "policy.json"
    actors = [*POSITIONS, REVIEWER]
    policy.write_bytes(encode({"schema": "mossrail.access-policy/v1", "rules": [
        {"project": PROJECT, "actor": actor, "directories": ["rooms"],
         "tools": ["scene.inspect", "scene.apply", "scene.history", "scene.audit"],
         "operations": ["set_local"]} for actor in actors]}))
    policy.chmod(0o600)
    initial = sha256(ORIGINAL).hexdigest()
    with ExitStack() as stack:
        sessions = {}
        for actor in actors:
            session = Session(project, policy, actor, engine, pin, actor != REVIEWER)
            stack.callback(session.close)
            sessions[actor] = session
            start = result(session.call("scene.inspect", {"path": SCENE}))
            need(start.get("revision") == initial, "Independent lanes did not observe the same base revision.")
        reviewer = sessions[REVIEWER]
        preview = result(reviewer.call("scene.apply", fixed_edit(initial, [12, 10], dry=True)))
        need(preview.get("dry_run") is True and preview.get("changed") is True and
             preview.get("before") == initial and preview.get("after") != initial and
             scene.read_bytes() == ORIGINAL and not (project / ".mossrail").exists(),
             "Read-only review changed the fixture or produced no distinct candidate.")

        barrier = Barrier(2, timeout=WAIT)

        def apply(actor):
            barrier.wait()
            return sessions[actor].call("scene.apply", fixed_edit(initial, POSITIONS[actor]))

        with ThreadPoolExecutor(max_workers=2) as pool:
            pending = {actor: pool.submit(apply, actor) for actor in POSITIONS}
            replies = {actor: f.result(timeout=2*WAIT+2) for actor, f in pending.items()}
        winners = [actor for actor, reply in replies.items() if "result" in reply]
        need(len(winners) == 1, "Expected exactly one committed transaction.")
        winner = winners[0]
        loser = next(actor for actor in POSITIONS if actor != winner)
        rejected = code(replies[loser])
        need(rejected in ("MR_BUSY", "MR_CONFLICT"), "Losing lane was not refused by lock or stale revision.")
        receipt = result(replies[winner])
        observed_raw = scene.read_bytes()
        observed = sha256(observed_raw).hexdigest()
        doc = decode(observed_raw)
        need(receipt.get("actor") == winner and receipt.get("before") == initial
             and receipt.get("after") == observed and observed != initial
             and doc["nodes"][0]["local"]["position"] == POSITIONS[winner],
             "Committed bytes or attribution do not belong to the winning lane.")
        retry = sessions[loser].call("scene.apply", fixed_edit(initial, POSITIONS[loser]))
        need(code(retry) == "MR_CONFLICT" and scene.read_bytes() == observed_raw,
             "A stale retry affected the winning revision.")
        audit = result(reviewer.call("scene.audit", {"path": SCENE, "expected_revision": observed}))
        history = result(reviewer.call("scene.history", {"path": SCENE}))
        need(history.get("pending") is False and history.get("total") == 1
             and history.get("rows") == [receipt] and audit.get("tip_matches") is True
             and audit.get("snapshots_verified") == 1 and audit.get("continuity_gap_count") == 0,
             "The journal did not attest a single durable winning transaction.")
    return {"round": number, "base_revision": initial, "final_revision": observed,
            "winner": winner, "winning_position": POSITIONS[winner][:],
            "lanes": [{"actor": actor, "outcome": "committed" if actor == winner else "refused",
                       "diagnostic": None if actor == winner else rejected} for actor in POSITIONS],
            "stale_retry": "MR_CONFLICT",
            "review": {"actor": REVIEWER, "candidate_revision": preview["after"], "wrote": False},
            "journal": {"commits": history["total"], "snapshots_verified": audit["snapshots_verified"],
                        "pending": history["pending"], "tip_matches": audit["tip_matches"]}}


def run(root, spec):
    if type(spec) is str:
        spec = decode(root.read(spec, 16384)[0])
    need(type(spec) is dict and spec.keys() == {"schema", "rounds"} and spec["schema"] == SPEC
         and type(spec["rounds"]) is int and 1 <= spec["rounds"] <= 4,
         "Expected one to four repetitions of the fixed concurrency fixture.")
    try:
        engine = Path(root.engine).resolve(strict=True)
        pin = _digest(engine)
        with TemporaryDirectory(prefix="mossrail-governance-race-") as scratch:
            rows = []
            for i in range(spec["rounds"]):
                step = Path(scratch) / str(i)
                step.mkdir(mode=0o700)
                rows.append(_round(step, engine, pin, i))
    except (OSError, BrokenBarrierError, RaceTimeout, subprocess.SubprocessError):
        raise Fault("MR_GOVERNANCE_CONCURRENCY", "Could not complete the isolated managed session exercise.") from None
    return {"schema": REPORT, "passed": True, "scope": "local-managed-stdio", "rounds": rows}

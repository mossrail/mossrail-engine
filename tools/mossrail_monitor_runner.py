"""Track one trusted native headless Mossrail run in a local monitor journal.

No arbitrary commands or imported flags are accepted. The operator chooses
the native engine and project. This is process monitoring, not a sandbox or
authorization system.
"""
import os
from pathlib import Path
import signal
import stat
import subprocess
import tempfile
import threading
import time

from asset_inventory import InventoryError, file_fd, project_root
from mossrail_document import Fault, address, decode, sha
import mossrail_monitor_store as store

OPERATION = "native-headless"
MAX_FRAMES = 3600
MAX_SECONDS = 60
TERM_SECONDS = 1
POLL_SECONDS = 0.025
MAX_PROJECT_BYTES = 8 * 1024 * 1024
MAX_TELEMETRY_BYTES = 16 * 1024 * 1024


def now_ms():
    return time.time_ns() // 1_000_000


def elapsed_ms(start):
    return max(0, (time.monotonic_ns() - start + 999_999) // 1_000_000)


def prepare(workspace, project, frames):
    if type(frames) is not int or not 1 <= frames <= MAX_FRAMES:
        raise Fault("MR_MONITOR_SCHEMA", "Headless monitoring expects 1 to 3600 frames.")
    pieces = address(project)
    if not pieces[-1].endswith((".json", ".toml")):
        raise Fault("MR_MONITOR_PROJECT", "Select a local native JSON or TOML project file.")
    if getattr(workspace, "native_pin", None) is not None:
        raise Fault("MR_MONITOR_ENGINE", "Monitoring accepts only an explicit trusted local engine launch.")
    path = workspace.path.joinpath(*pieces)
    raw, _ = workspace.read(project, MAX_PROJECT_BYTES)
    if not raw:
        raise Fault("MR_MONITOR_PROJECT", "The selected native project file is empty.")
    engine = Path(workspace.engine)
    try:
        info = engine.lstat()
        if not engine.is_absolute() or not stat.S_ISREG(info.st_mode) or not os.access(engine, os.X_OK):
            raise OSError
        with engine.open("rb") as executable:
            if executable.read(4) != b"\x7fELF":
                raise OSError
    except OSError as exc:
        raise Fault("MR_MONITOR_ENGINE", "Select an explicit trusted local native ELF executable.") from exc
    return path, engine, sha(raw)


def current(workspace, journal, session):
    return store.state(store.read(workspace, journal, session))


def telemetry(output, frames):
    """Summarize only the verified native artifact, not native logs or paths."""
    name = "telemetry.json"
    try:
        with project_root(output) as root, file_fd(root, name) as (fd, source):
            if not 0 < source.st_size <= MAX_TELEMETRY_BYTES:
                raise Fault("MR_MONITOR_TELEMETRY", "Expected one bounded native telemetry artifact.")
            with os.fdopen(os.dup(fd), "rb") as opened:
                raw = opened.read(source.st_size + 1)
            if len(raw) != source.st_size:
                raise Fault("MR_MONITOR_TELEMETRY", "Native telemetry changed or exceeds its byte budget.")
    except (OSError, InventoryError) as exc:
        raise Fault("MR_MONITOR_TELEMETRY", "Cannot read the native telemetry artifact safely.") from exc
    try:
        result = decode(raw)
    except Fault as exc:
        raise Fault("MR_MONITOR_TELEMETRY", "Expected valid native telemetry JSON.") from exc
    if (type(result) is not dict or type(result.get("version")) is not int or result["version"] != 1
            or type(result.get("frame_count")) is not int or result["frame_count"] != frames
            or result.get("visual_diagnostics") is not False or type(result.get("frames")) is not list
            or len(result["frames"]) != frames
            or any(type(row) is not dict or type(row.get("frame")) is not int or row["frame"] != index
                   for index, row in enumerate(result["frames"]))):
        raise Fault("MR_MONITOR_TELEMETRY", "Native telemetry does not confirm the requested headless frame sequence.")
    return {"name": name, "sha256": sha(raw), "bytes": len(raw)}


class Child:
    """Manage one fixed native process group with an independent time limit."""

    def __init__(self, engine, project, frames, output):
        sandbox = output.parent
        self.proc = subprocess.Popen(
            [str(engine), "--project", str(project), "--headless", "1", "--frames", str(frames),
             "--out", str(output)], cwd=sandbox, start_new_session=True,
            env={"PATH": os.defpath, "LANG": "C", "LC_ALL": "C", "HOME": str(sandbox), "TMPDIR": str(sandbox)},
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        self.lock = threading.Lock()
        self.timed_out = threading.Event()
        self.watchdog = threading.Timer(MAX_SECONDS, self.limit)
        self.watchdog.daemon = True
        try:
            self.watchdog.start()
        except RuntimeError as exc:
            self.send(signal.SIGKILL)
            self.proc.wait()
            raise OSError("Cannot start the native monitor watchdog.") from exc

    def send(self, sig):
        try:
            os.killpg(self.proc.pid, sig)
        except ProcessLookupError:
            pass

    def limit(self):
        # A waiting journal reader cannot let the child outlive this limit.
        with self.lock:
            if self.proc.poll() is None:
                self.timed_out.set()
                self.send(signal.SIGKILL)

    def poll(self):
        with self.lock:
            return self.proc.poll()

    def close(self):
        self.watchdog.cancel()
        self.watchdog.join()
        if self.proc.poll() is None:
            self.send(signal.SIGTERM)
            try:
                self.proc.wait(timeout=TERM_SECONDS)
            except subprocess.TimeoutExpired:
                self.send(signal.SIGKILL)
                self.proc.wait()


def execute(workspace, journal, session, engine, project, frames, source_digest, relative):
    """Compute a terminal event; always release the process and temp directory."""
    if current(workspace, journal, session) == "cancelling":
        return {"kind": "cancelled"}
    try:
        with tempfile.TemporaryDirectory(prefix="mossrail-monitor-") as tmp:
            output = Path(tmp) / "experiment"
            executable = Child(engine, project, frames, output)
            try:
                while True:
                    status = current(workspace, journal, session)
                    if status == "cancelling":
                        return {"kind": "cancelled"}
                    if status != "running":
                        raise Fault("MR_MONITOR_STATE", "The native session is no longer running.")
                    code = executable.poll()
                    if executable.timed_out.is_set():
                        return {"kind": "failed", "code": "MR_MONITOR_NATIVE_TIMEOUT"}
                    if code is not None:
                        break
                    time.sleep(POLL_SECONDS)
                if code:
                    return {"kind": "failed", "code": "MR_MONITOR_NATIVE_EXIT", "exit_code": code}
                try:
                    artifact = telemetry(output, frames)
                except (Fault, OSError):
                    return {"kind": "failed", "code": "MR_MONITOR_TELEMETRY"}
                try:
                    observed_source = sha(workspace.read(relative, MAX_PROJECT_BYTES)[0])
                except (Fault, OSError):
                    observed_source = None
                if observed_source != source_digest:
                    return {"kind": "failed", "code": "MR_MONITOR_PROJECT_CHANGED"}
                return {"kind": "finished", "frames": frames, "artifacts": [artifact]}
            finally:
                executable.close()
    except OSError:
        return {"kind": "failed", "code": "MR_MONITOR_NATIVE_IO"}


def finish(workspace, journal, session, result, started):
    common = {"operation": OPERATION, "at_ms": now_ms(), "duration_ms": elapsed_ms(started)}
    if result["kind"] != "cancelled":
        try:
            return store.append(workspace, journal, session, {**result, **common}, allowed_states={"running"})
        except Fault as exc:
            if exc.data.get("code") != "MR_MONITOR_STATE" or current(workspace, journal, session) != "cancelling":
                raise
    # Cancellation that raced with artifact verification always wins before
    # the atomic terminal append, and never publishes an artifact receipt.
    return store.append(workspace, journal, session, {"kind": "cancelled", **common},
                        allowed_states={"cancelling"})


def run(workspace, journal, session, project, frames):
    """Return the complete stored session record after native observation ends."""
    absolute, engine, source = prepare(workspace, project, frames)
    started = time.monotonic_ns()
    store.append(workspace, journal, session, {"kind": "started", "operation": OPERATION, "at_ms": now_ms(),
                                              "project": project, "project_sha256": source,
                                              "frames_requested": frames}, allowed_states={"ready"})
    try:
        result = execute(workspace, journal, session, engine, absolute, frames, source, project)
    except KeyboardInterrupt:
        # Child cleanup has completed. A separately requested journal
        # cancellation takes precedence over local operator interruption.
        finish(workspace, journal, session, {"kind": "failed", "code": "MR_MONITOR_NATIVE_INTERRUPTED"}, started)
        raise
    return finish(workspace, journal, session, result, started)

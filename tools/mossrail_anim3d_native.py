"""Bounded private adapter to the native 3D pose and skin sampling verbs."""
import json
import os
from pathlib import Path
import stat
import subprocess
import tempfile

from asset_inventory import InventoryError, project_root
from mossrail_document import Fault, decode, fail

CAP = 8 * 1024 * 1024
MAX_TIMES = 120
MAX_TIME = 10
PRLIMIT = "/usr/bin/prlimit"


def need(ok, code, message):
    if not ok:
        fail("MR_ANIM3D_NATIVE_" + code, message)


def arguments(times):
    need(type(times) in (list, tuple) and 1 <= len(times) <= MAX_TIMES
         and all(type(value) in (int, float) and -MAX_TIME <= value <= MAX_TIME for value in times),
         "TIMES", "Use one to 120 finite pose sample times within ten seconds of zero.")
    return [float(value) for value in times]


def encode_input(path, document):
    try:
        encoder = json.JSONEncoder(ensure_ascii=True, allow_nan=False, separators=(",", ":"))
        size = 0
        with path.open("xb") as stream:
            for chunk in encoder.iterencode(document):
                raw = chunk.encode("ascii")
                size += len(raw)
                need(size <= CAP, "LIMIT", "The native pose input exceeds 8 MiB.")
                stream.write(raw)
    except (TypeError, ValueError, RecursionError) as exc:
        raise Fault("MR_ANIM3D_NATIVE_INPUT", "Invalid native pose JSON data.") from exc


def native(engine, verb, document, times, scratch):
    need(type(document) is dict, "INPUT", "Expected a native pose or skin JSON object.")
    moments = arguments(times)
    try:
        exe = Path(engine).resolve(strict=True)
        details = exe.stat()
        need(stat.S_ISREG(details.st_mode) and os.access(exe, os.X_OK) and os.access(PRLIMIT, os.X_OK),
             "BACKEND", "The local executable native engine and prlimit are required.")
        scratch = Path(scratch).absolute()
        with project_root(scratch):
            with tempfile.TemporaryDirectory(prefix="anim3d-native-", dir=scratch) as folder:
                work = Path(folder)
                source = work / "input.json"
                encode_input(source, document)
                command = [PRLIMIT, f"--fsize={CAP}", "--cpu=10", "--as=1073741824", "--core=0",
                           "--", str(exe), "pose3d", verb, "--in", str(source)]
                for t in moments:
                    command.extend(("--time", repr(t)))
                command.append("--json")
                with (work / "receipt.json").open("x+b") as output:
                    result = subprocess.run(command, cwd=work, stdin=subprocess.DEVNULL,
                                            stdout=output, stderr=subprocess.DEVNULL, check=False,
                                            timeout=10, env={"PATH": os.defpath, "LC_ALL": "C"})
                    output.seek(0)
                    raw = output.read(CAP + 1)
        need(result.returncode == 0 and 0 < len(raw) <= CAP, "RESULT",
             "Native pose sampling was rejected or exceeded its output budget.")
        try:
            reply = decode(raw)
        except Fault as exc:
            raise Fault("MR_ANIM3D_NATIVE_RESULT", "Native pose sampling did not return a valid receipt.") from exc
        discriminator = ("matrix", "column-major") if verb == "sample" else ("method", "linear-blend-cpu")
        need(type(reply) is dict and type(reply.get("version")) is int and reply["version"] == 1
             and reply.get(discriminator[0]) == discriminator[1]
             and type(reply.get("samples")) is list and len(reply["samples"]) == len(moments)
             and all(type(row) is dict and type(row.get("requested_time")) in (float, int)
                     and row["requested_time"] == t for row, t in zip(reply["samples"], moments)),
             "RESULT", "Native pose receipt did not match the requested sample times.")
        return reply
    except subprocess.TimeoutExpired as exc:
        raise Fault("MR_ANIM3D_NATIVE_TIMEOUT", "Native pose sampling exceeded ten seconds.") from exc
    except (OSError, TypeError, ValueError, InventoryError) as exc:
        raise Fault("MR_ANIM3D_NATIVE_IO", "Could not run the native pose sampler in private staging.") from exc


def sample(engine, clip, times, scratch):
    return native(engine, "sample", clip, times, scratch)


def skin(engine, skin_doc, times, scratch):
    return native(engine, "skin", skin_doc, times, scratch)

"""Run a pinned Linux Mossrail binary with bounded, read-only native jobs.

The isolation policy deliberately accepts only fixed, side-effect-free engine
operations. Project bytes are projected to fixed scene-graph or rigid-probe schemas;
they never control filenames, executables, arguments, environment or mounts.
"""
from __future__ import annotations

import ctypes
from dataclasses import asdict, dataclass
import errno
import hashlib
import hmac
import json
import os
from pathlib import Path
import platform
import re
try:
    import resource
except ImportError:  # Windows callers receive the supported-platform diagnostic.
    resource=None
import selectors
import signal
import stat
import struct
import subprocess
import sys
import tempfile
import time

SCHEMA = "mossrail.bounded-native-process/v1"
BWRAP = Path("/usr/bin/bwrap")
HOSTS = {"x86_64": ("x86_64-linux-gnu", 62), "aarch64": ("aarch64-linux-gnu", 183)}
MAX_ENGINE = 64*1024*1024
MAX_INPUT = 1024*1024
ENGINE_ARGS = {
    "version": ("--version",),
    "runtime-check": ("runtime-check",),
    "scene-graph-resolve": ("scene-graph", "resolve", "/work/scene.json"),
    "rigid-2d-preview": ("rigid-2d", "/work/scene.json"),
}
# No socket or io_uring acquisition, process fanout, or namespace changes from
# inside the launched job. Do not claim this is a policy for executable uploads.
DENY = ("socket", "socketpair", "connect", "bind", "listen", "accept", "accept4",
        "io_uring_setup", "io_uring_enter", "io_uring_register",
        "fork", "vfork", "clone", "clone3", "unshare", "setns",
        "ptrace", "process_vm_readv", "process_vm_writev", "bpf")
PIN = re.compile(r"[a-f0-9]{64}\Z")
VERSION = re.compile(r"pixel-engine [0-9]+\.[0-9]+\.[0-9]+\n\Z")


class RunnerError(ValueError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
        self.diagnostic = {"code": code, "message": message}


def require(yes, code, message):
    if not yes:
        raise RunnerError(code, message)


@dataclass(frozen=True)
class Limits:
    wall_ms: int = 5000
    cpu_seconds: int = 2
    address_mib: int = 192
    output_bytes: int = 131072


def validate_limits(limits):
    require(type(limits) is Limits, "MR_BOUND_POLICY", "Expected a native resource policy.")
    for value, lo, hi in ((limits.wall_ms, 100, 30000), (limits.cpu_seconds, 1, 10),
                          (limits.address_mib, 64, 768), (limits.output_bytes, 128, 512*1024)):
        require(type(value) is int and lo <= value <= hi,
                "MR_BOUND_POLICY", "Invalid native resource limit.")


def trusted_system(path):
    try:
        st = path.resolve(strict=True).stat()
        return (stat.S_ISREG(st.st_mode) and st.st_uid in (0,65534) and not st.st_mode & 0o022
                and (os.geteuid()==0 or not os.access(path,os.W_OK)))
    except OSError:
        return False


def supported_platform():
    host = HOSTS.get(platform.machine()) if sys.platform == "linux" else None
    require(host is not None and resource is not None and hasattr(os, "memfd_create") and trusted_system(BWRAP),
            "MR_BOUND_UNSUPPORTED", "Requires Linux x86-64/AArch64, memfd and trusted system bubblewrap.")
    triplet, machine = host
    options = [Path(f"/usr/lib/{triplet}/libseccomp.so.2"), Path("/usr/lib64/libseccomp.so.2"),
               Path("/lib64/libseccomp.so.2"), Path("/usr/lib/libseccomp.so.2")]
    library = next((p for p in options if trusted_system(p)), None)
    require(library is not None, "MR_BOUND_UNSUPPORTED", "Trusted system libseccomp is not available.")
    return machine, library


def pin_bytes(path, expected, machine):
    require(type(expected) is str and PIN.fullmatch(expected), "MR_BOUND_PIN", "A trusted lowercase SHA-256 pin is required.")
    try:
        fd = os.open(os.fspath(path), os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
        with os.fdopen(fd, "rb") as f:
            info = os.fstat(f.fileno())
            require(stat.S_ISREG(info.st_mode) and 64 <= info.st_size <= MAX_ENGINE,
                    "MR_BOUND_PIN", "Engine must be a plain local ELF within the byte budget.")
            data = f.read(MAX_ENGINE+1)
    except OSError as e:
        raise RunnerError("MR_BOUND_PIN", "The trusted engine cannot be opened safely.") from e
    require(64 <= len(data) <= MAX_ENGINE and hmac.compare_digest(hashlib.sha256(data).hexdigest(), expected),
            "MR_BOUND_PIN", "Engine bytes do not match the trusted pin.")
    require(data[:7] == b"\x7fELF\x02\x01\x01", "MR_BOUND_ELF", "Expected a static Linux native ELF64.")
    etype, emachine = struct.unpack_from("<HH",data,16)
    start = struct.unpack_from("<Q",data,32)[0]
    stride, count = struct.unpack_from("<HH",data,54)
    require(etype in (2,3) and emachine == machine and 56 <= stride <= 256 and 1 <= count <= 256
            and start >= 64 and start+stride*count <= len(data),
            "MR_BOUND_ELF", "Native ELF header or architecture is unsupported.")
    require(all(struct.unpack_from("<I",data,start+stride*i)[0] != 3 for i in range(count)),
            "MR_BOUND_ELF", "Dynamic engine binaries are not mounted into this sandbox.")
    return data


def json_strict(data):
    def pairs(items):
        result={}
        for key,value in items:
            if key in result:
                raise ValueError("duplicate JSON key")
            result[key]=value
        return result

    def bad(_):
        raise ValueError("nonfinite JSON")

    return json.loads(data,object_pairs_hook=pairs,parse_constant=bad)


def compact(data, cap):
    out=bytearray()
    for segment in json.JSONEncoder(sort_keys=True,ensure_ascii=True,allow_nan=False,separators=(",", ":")).iterencode(data):
        require(len(out)+len(segment)<cap, "MR_BOUND_INPUT", "Prepared scene exceeds the native input byte budget.")
        out.extend(segment.encode("ascii"))
    out.append(10)
    return bytes(out)


def number(value, lower=-sys.float_info.max, upper=sys.float_info.max):
    return type(value) in (int, float) and lower <= value <= upper


def integer(value, lower=0, upper=0xffffffff):
    return type(value) is int and lower <= value <= upper


def vector(value, count, lower=-sys.float_info.max, upper=sys.float_info.max):
    return type(value) is list and len(value) == count and all(number(v, lower, upper) for v in value)


def node_id(value):
    if type(value) is not str:
        return False
    raw = value.encode("utf-8")
    return 1 <= len(raw) <= 128 and all(c >= 32 and c != 127 for c in raw)


def collider(value, *, resolved=False):
    required = {"box", "layer", "mask"} if resolved else {"box"}
    return (type(value) is dict and required <= value.keys() <= {"box", "layer", "mask"}
            and vector(value["box"], 4, -1e9, 1e9)
            and all(number(v, .001, 1e6) for v in value["box"][2:])
            and ("layer" not in value or integer(value["layer"], 1))
            and ("mask" not in value or integer(value["mask"])))


def decode_input(value):
    if type(value) is bytes:
        require(0 < len(value) <= MAX_INPUT, "MR_BOUND_INPUT", "Scene payload exceeds 1 MiB.")
        return json_strict(value.decode("utf-8"))
    return value


def prepare_scene(value):
    try:
        value = decode_input(value)
        require(type(value) is dict and type(value.get("version")) is int and value["version"]==1
                and type(value.get("nodes")) is list and len(value["nodes"])<=4096,
                "MR_BOUND_INPUT", "Expected scene graph v1 with up to 4096 nodes.")
        rows=[]
        for node in value["nodes"]:
            require(type(node) is dict and node_id(node.get("id"))
                    and (node.get("parent") is None or node_id(node["parent"])),
                    "MR_BOUND_INPUT", "Expected a scene node with a valid ID and parent.")
            if "local" in node:
                local = node["local"]
                require(type(local) is dict and local.keys() <= {"position", "scale", "rotation_degrees"}
                        and all(vector(local[k], 2, -1e9, 1e9) for k in ("position", "scale") if k in local)
                        and ("rotation_degrees" not in local or number(local["rotation_degrees"], -1e9, 1e9)),
                        "MR_BOUND_INPUT", "Invalid scene-local transform.")
            if "collider2d" in node:
                require(collider(node["collider2d"]), "MR_BOUND_INPUT", "Invalid scene-local collider.")
            # Do not pass unknown metadata, embedded media, or external references
            # into a native process that needs only transform and collider fields.
            rows.append({k:node[k] for k in ("id","parent","local","collider2d") if k in node})
        return compact({"version":1,"nodes":rows},MAX_INPUT)
    except RunnerError:
        raise
    except (ValueError, TypeError, RecursionError, UnicodeError) as e:
        raise RunnerError("MR_BOUND_INPUT", "Invalid strict scene JSON.") from e


def prepare_rigid_preview(value):
    """Accept only the inspection tool's fixed 2D probe, not generic physics jobs."""
    try:
        value = decode_input(value)
        require(type(value) is dict and set(value) == {"config", "bodies", "ticks", "sample_every"},
                "MR_BOUND_INPUT", "Expected an isolated rigid-2D preview with canonical fields.")
        cfg, bodies, ticks = value["config"], value["bodies"], value["ticks"]
        require(type(cfg) is dict and set(cfg) == {"gravity", "substeps", "hz", "speed_limit"}
                and vector(cfg["gravity"], 2, 0, 0) and integer(cfg["substeps"], 1, 1)
                and integer(cfg["hz"], 60, 60) and number(cfg["speed_limit"], 20000, 20000)
                and integer(ticks, 1, 120) and integer(value["sample_every"], 1, 1)
                and type(bodies) is list and 1 <= len(bodies) <= 64,
                "MR_BOUND_INPUT", "Rigid preview requires fixed zero-gravity settings, 1–120 ticks and at most 64 bodies.")
        static = {"id", "mass", "box", "layer", "mask"}
        for index, body in enumerate(bodies, 1):
            fields = static | {"velocity", "friction", "restitution"} if index == 1 else static
            require(type(body) is dict and body.keys() == fields and integer(body["id"], index, index)
                    and number(body["mass"], int(index == 1), int(index == 1))
                    and collider({k:body[k] for k in ("box", "layer", "mask")}, resolved=True)
                    and all(number(v, -1e7, 1e7) for v in body["box"][:2])
                    and (index != 1 or (vector(body["velocity"], 2, -10000, 10000)
                                       and number(body["friction"], 0, 0)
                                       and number(body["restitution"], 0, 0))),
                    "MR_BOUND_INPUT", "Expected one dynamic probe followed by sequential static AABBs.")
        return compact(value, MAX_INPUT)
    except RunnerError:
        raise
    except (ValueError, TypeError, RecursionError, UnicodeError) as e:
        raise RunnerError("MR_BOUND_INPUT", "Invalid strict rigid preview JSON.") from e


SCENE_PREPARERS = {"scene-graph-resolve": prepare_scene, "rigid-2d-preview": prepare_rigid_preview}


def seccomp_profile(library):
    fd = os.memfd_create("mossrail-filter", os.MFD_CLOEXEC)
    try:
        c = ctypes.CDLL(str(library))
        c.seccomp_init.argtypes=[ctypes.c_uint32]
        c.seccomp_init.restype=ctypes.c_void_p
        c.seccomp_syscall_resolve_name.argtypes=[ctypes.c_char_p]
        c.seccomp_syscall_resolve_name.restype=ctypes.c_int
        c.seccomp_rule_add.argtypes=[ctypes.c_void_p,ctypes.c_uint32,ctypes.c_int,ctypes.c_uint]
        c.seccomp_rule_add.restype=ctypes.c_int
        c.seccomp_export_bpf.argtypes=[ctypes.c_void_p,ctypes.c_int]
        c.seccomp_export_bpf.restype=ctypes.c_int
        c.seccomp_release.argtypes=[ctypes.c_void_p]
        ctx=c.seccomp_init(0x7fff0000)  # SCMP_ACT_ALLOW
        require(ctx, "MR_BOUND_UNSUPPORTED", "Cannot allocate a seccomp filter.")
        try:
            action=0x00050000 | errno.EPERM  # SCMP_ACT_ERRNO(EPERM)
            for name in DENY:
                num=c.seccomp_syscall_resolve_name(name.encode("ascii"))
                if num<0 and name in ("fork","vfork"):
                    continue # AArch64 may have no dedicated fork/vfork.
                require(num>=0 and c.seccomp_rule_add(ctx,action,num,0)==0,
                        "MR_BOUND_UNSUPPORTED", "Required seccomp operation is unavailable.")
            require(c.seccomp_export_bpf(ctx,fd)==0,
                    "MR_BOUND_UNSUPPORTED", "Cannot serialize the seccomp filter.")
            os.lseek(fd,0,os.SEEK_SET)
            return fd
        finally:
            c.seccomp_release(ctx)
    except (AttributeError,OSError,RunnerError) as e:
        os.close(fd)
        if isinstance(e,RunnerError):raise
        raise RunnerError("MR_BOUND_UNSUPPORTED","Cannot build the required seccomp filter.") from e


def worker(values):
    # Internal launcher only; no project input is interpreted by Python here.
    try:
        if len(values)!=6 or values[1] not in ENGINE_ARGS:
            return 121
        scratch,operation,bpf,status,cpu,mib=values
        for fd in (int(bpf),int(status)):
            os.set_inheritable(fd,True)
        cpu,mib=int(cpu),int(mib)
        if not 1<=cpu<=10 or not 64<=mib<=768:
            return 121
        address=mib*1024*1024
        resource.setrlimit(resource.RLIMIT_CPU,(cpu,cpu+1))
        resource.setrlimit(resource.RLIMIT_AS,(address,address))
        resource.setrlimit(resource.RLIMIT_FSIZE,(0,0))
        resource.setrlimit(resource.RLIMIT_CORE,(0,0))
        resource.setrlimit(resource.RLIMIT_NOFILE,(64,64))
        if hasattr(os,"sched_getaffinity"):
            os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})
        env={"LANG":"C","LC_ALL":"C"}
        args=[str(BWRAP),"--unshare-user","--unshare-pid","--unshare-ipc","--unshare-uts",
              "--disable-userns","--cap-drop","ALL","--die-with-parent","--clearenv",
              "--seccomp",bpf,"--json-status-fd",status,
              "--ro-bind",scratch,"/work","--chdir","/work","--","/work/engine",*ENGINE_ARGS[operation]]
        os.execve(BWRAP,args,env)
    except (OSError,ValueError,TypeError):
        pass
    return 121


def kill(p):
    try:
        os.killpg(p.pid,signal.SIGKILL)
    except ProcessLookupError:
        pass
    try:
        p.wait(timeout=2)
    except subprocess.TimeoutExpired:
        p.kill()
        p.wait(timeout=2)


def communicate(scratch, operation, fd, limits):
    rstatus,wstatus=os.pipe2(os.O_CLOEXEC|os.O_NONBLOCK)
    try:
        config=[str(scratch),operation,str(fd),str(wstatus),str(limits.cpu_seconds),str(limits.address_mib)]
        cmd=(sys.executable,"-I","-S",str(Path(__file__).resolve()),"__worker",*config)
        try:
            process=subprocess.Popen(cmd,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                                     pass_fds=(fd,wstatus),cwd=scratch,start_new_session=True,
                                     env={"LANG":"C","LC_ALL":"C"})
        finally:
            os.close(wstatus)
        deadline=time.monotonic()+limits.wall_ms/1000
        raw=bytearray()
        status=bytearray()
        emitted=0
        try:
            with selectors.DefaultSelector() as selector:
                for stream,key in ((process.stdout,"out"),(process.stderr,"err"),(rstatus,"status")):
                    descriptor=stream if isinstance(stream,int) else stream.fileno()
                    os.set_blocking(descriptor,False)
                    selector.register(descriptor,selectors.EVENT_READ,key)
                while selector.get_map():
                    remaining=deadline-time.monotonic()
                    require(remaining>0,"MR_BOUND_WALL","Native wall-clock budget exceeded.")
                    for event,_ in selector.select(remaining):
                        try:
                            part=os.read(event.fd,65536)
                        except BlockingIOError:
                            continue
                        if not part:
                            selector.unregister(event.fd)
                            continue
                        if event.data=="status":
                            require(len(status)+len(part)<=4096,"MR_BOUND_SANDBOX","Invalid sandbox status envelope.")
                            status.extend(part)
                            continue
                        emitted+=len(part)
                        require(emitted<=limits.output_bytes,"MR_BOUND_OUTPUT","Native output budget exceeded.")
                        if event.data=="out":
                            raw.extend(part)
                remaining=deadline-time.monotonic()
                require(remaining>0,"MR_BOUND_WALL","Native wall-clock budget exceeded.")
                try:
                    code=process.wait(timeout=remaining)
                except subprocess.TimeoutExpired as e:
                    raise RunnerError("MR_BOUND_WALL","Native wall-clock budget exceeded.") from e
        finally:
            if process.poll() is None:
                kill(process)
            process.stdout.close()
            process.stderr.close()
        try:
            state=[json_strict(line) for line in status.splitlines() if line.strip()]
        except (ValueError, TypeError, UnicodeError, RecursionError) as e:
            raise RunnerError("MR_BOUND_SANDBOX","Cannot verify isolation startup.") from e
        require(state and type(state[0]) is dict and all(type(state[0].get(k)) is int for k in
                ("child-pid","mnt-namespace","pid-namespace","ipc-namespace","uts-namespace")),
                "MR_BOUND_SANDBOX","Bubblewrap isolation is unavailable or did not start.")
        if code in (-signal.SIGXCPU,128+signal.SIGXCPU):
            raise RunnerError("MR_BOUND_CPU","Native CPU-time budget exceeded.")
        require(code==0,"MR_BOUND_ENGINE","Native operation failed inside the isolated process.")
        require(len(state)==2 and state[1]=={"exit-code":0},"MR_BOUND_SANDBOX","Sandbox could not prove clean termination.")
        return bytes(raw)

    except OSError as e:
        raise RunnerError("MR_BOUND_SANDBOX","Could not start or monitor the native sandbox.") from e
    finally:
        os.close(rstatus)


def check_rigid_result(value, request):
    bodies, ticks = len(request["bodies"]), request["ticks"]
    require(type(value) is dict and set(value) == {"hz", "samples"} and integer(value["hz"], 60, 60)
            and type(value["samples"]) is list and len(value["samples"]) == ticks,
            "MR_BOUND_RESULT", "Invalid native rigid preview envelope.")
    for tick, frame in enumerate(value["samples"], 1):
        require(type(frame) is dict and set(frame) == {"tick", "bodies", "contacts", "saturated"}
                and integer(frame["tick"], tick, tick) and type(frame["saturated"]) is bool
                and type(frame["bodies"]) is list and len(frame["bodies"]) == bodies
                and type(frame["contacts"]) is list,
                "MR_BOUND_RESULT", "Invalid native rigid preview sample.")
        for body_id, body in enumerate(frame["bodies"], 1):
            require(type(body) is dict and set(body) == {"id", "box", "velocity"}
                    and integer(body["id"], body_id, body_id)
                    and vector(body["box"], 4) and all(v > 0 for v in body["box"][2:])
                    and vector(body["velocity"], 2),
                    "MR_BOUND_RESULT", "Invalid native rigid preview body.")
        for contact in frame["contacts"]:
            require(type(contact) is dict and set(contact) == {"a", "b", "normal", "normal_impulse"}
                    and integer(contact["a"], 1, bodies) and integer(contact["b"], 1, bodies)
                    and contact["a"] != contact["b"] and vector(contact["normal"], 2, -1, 1)
                    and number(contact["normal_impulse"], 0),
                    "MR_BOUND_RESULT", "Invalid native rigid preview contact.")


def native_value(operation, output, request=None):
    try:
        if operation=="version":
            version=output.decode("ascii")
            require(VERSION.fullmatch(version),"MR_BOUND_RESULT","Invalid native version response.")
            return {"version":version.strip().split()[-1]}
        value=json_strict(output.decode("utf-8"))
        if operation=="scene-graph-resolve":
            shape=(type(value) is dict and set(value)=={"version","nodes"} and integer(value["version"], 1, 1)
                   and type(value["nodes"]) is list and len(value["nodes"]) == len(request["nodes"]))
            require(shape,"MR_BOUND_RESULT","Invalid native scene response.")
            for row, source in zip(value["nodes"], request["nodes"]):
                fields = {"id", "parent", "world"} | ({"collider2d_world"} if "collider2d" in source else set())
                require(type(row) is dict and row.keys() == fields
                        and row["id"] == source["id"] and row["parent"] == source.get("parent")
                        and vector(row["world"], 6)
                        and ("collider2d_world" not in row or collider(row["collider2d_world"], resolved=True)),
                        "MR_BOUND_RESULT","Invalid native scene node response.")
        elif operation == "rigid-2d-preview":
            check_rigid_result(value, request)
        else:
            require(type(value) is list and len(value)<=64,"MR_BOUND_RESULT","Invalid native diagnostic response.")
            for item in value:
                require(type(item) is dict and set(item)=={"enter","exit","overlap","markers","world"} and
                        all(type(item[k]) is bool for k in ("enter","exit","overlap")),
                        "MR_BOUND_RESULT","Unexpected native diagnostic field.")
        # Detect overflows such as 1e999 in a malicious/unexpected response.
        json.dumps(value,allow_nan=False)
        return value
    except RunnerError:
        raise
    except (UnicodeError, ValueError, TypeError, RecursionError) as e:
        raise RunnerError("MR_BOUND_RESULT","Could not verify native result envelope.") from e


def run_engine(engine, expected_sha256, operation, *, scene=None, limits=Limits()):
    """Execute one allowlisted native operation. No fallback runs without isolation."""
    require(type(operation) is str and operation in ENGINE_ARGS,"MR_BOUND_OPERATION","Native operation is not approved.")
    require((operation in SCENE_PREPARERS) == (scene is not None),
            "MR_BOUND_INPUT","Scene graph and rigid preview require a scene payload; other operations do not accept it.")
    validate_limits(limits)
    payload = SCENE_PREPARERS[operation](scene) if scene is not None else None
    machine,library=supported_platform()
    data=pin_bytes(engine,expected_sha256,machine)
    try:
        with tempfile.TemporaryDirectory(prefix="mossrail-native-job-") as here:
            scratch=Path(here)
            binary=scratch/"engine"
            binary.write_bytes(data);binary.chmod(0o500)
            if payload is not None:
                document=scratch/"scene.json"
                document.write_bytes(payload);document.chmod(0o400)
            fd=seccomp_profile(library)
            try:
                output=communicate(scratch,operation,fd,limits)
            finally:
                os.close(fd)
    except OSError as e:
        raise RunnerError("MR_BOUND_STAGE","Could not stage the private native job.") from e
    return {"schema":SCHEMA,"operation":operation,"engine_sha256":expected_sha256,"limits":asdict(limits),
            "isolation":{"filesystem":"private-ro-bubblewrap","network":"seccomp-socket-deny",
                         "fanout":"seccomp-process-deny","inherited_environment":False,"stderr_exposed":False},
            "result":native_value(operation,output,json_strict(payload) if payload else None)}


if __name__=="__main__":
    # A private Python launcher avoids subprocess preexec hooks in threaded clients.
    raise SystemExit(worker(sys.argv[2:]) if len(sys.argv)>1 and sys.argv[1]=="__worker" else 121)

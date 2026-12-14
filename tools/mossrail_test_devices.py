"""Passive local platform disclosure and opt-in, read-only USB Android evidence."""
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import re
import stat
import subprocess

from mossrail_document import Fault, Workspace

_PIN = re.compile(r"[0-9a-f]{64}\Z")
_SERIAL = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}\Z")
_CHECK = re.compile(r"[a-z][a-z0-9_.-]{0,63}\Z")
_ENV = {"PATH": "/usr/bin:/bin", "LC_ALL": "C", "HOME": "/nonexistent"}
_HINTS = ("kvm", "qemu", "virtualbox", "vmware", "bhyve", "xen", "hyper-v",
          "hyperv", "virtual machine", "amazon ec2", "google compute engine",
          "openstack", "digitalocean", "bochs", "parallels", "firecracker")


def _require(condition, message):
    if not condition:
        raise Fault("MR_TEST_DEVICE", message)


def _pin(value):
    return type(value) is str and _PIN.fullmatch(value) is not None


def _sys_text(path):
    try:
        with open(path, encoding="ascii", errors="ignore") as src:
            return src.read(512).lower()
    except OSError:
        return ""


def _host():
    system, architecture = platform.system(), platform.machine()
    signals = []
    if system == "Linux":
        dmi = " ".join(_sys_text("/sys/class/dmi/id/" + p) for p in
                       ("sys_vendor", "product_name", "board_vendor"))
        if any(hint in dmi for hint in _HINTS):
            signals.append("virtual-dmi")
        if _sys_text("/sys/hypervisor/type").strip():
            signals.append("hypervisor-sysfs")
        if Path("/.dockerenv").is_file() or Path("/run/.containerenv").is_file():
            signals.append("container-marker")
    return {"os": system, "architecture": architecture,
            "execution": "virtualized" if signals else "unknown", "signals": signals,
            "physical_hardware_verified": False,
            "matrix_scope": "local observed host only; other hosts require separate execution"}


def run(root, engine, temp):
    """Default topic runner. No ADB, connection, SDK discovery or device execution."""
    return {"schema": "mossrail.test-devices/v1", "host": _host(),
            "android": {"status": "absent", "reason": "no-explicitly-authorized-usb-observation"},
            "physical_device_tested": False}


def _adb_argv(args):
    # Bounded fixed argv; no inherited ADB_REMOTE/ANDROID_SERIAL configuration.
    try:
        result = subprocess.run(args, env=_ENV, stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                check=False, timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        raise Fault("MR_TEST_DEVICE", "ADB observation unavailable.") from None
    _require(result.returncode == 0 and len(result.stdout) <= 65536, "ADB observation failed.")
    try:
        return result.stdout.decode("ascii").strip()
    except UnicodeError:
        raise Fault("MR_TEST_DEVICE", "Unexpected ADB response encoding.") from None


def observe_android(adb, serial, *, adb_sha256, authorized=False):
    """Inspect only the named, already-authorized local USB device on explicit opt-in.

    The caller supplies a trusted official platform-tools binary identity; the
    OS does not prove that the fingerprint came from the SDK distributor.
    """
    _require(authorized is True and type(serial) is str and _SERIAL.fullmatch(serial),
             "Select the already-authorized USB serial explicitly.")
    _require(_pin(adb_sha256), "Pass the trusted local platform-tools binary SHA-256.")
    try:
        p = Path(adb)
        _require(p.is_absolute() and p.name == "adb" and p.resolve(strict=True) == p,
                 "ADB must be the absolute, unaliased installed platform-tools binary.")
        fd = os.open(p, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
        with os.fdopen(fd, "rb") as exe:
            info = os.fstat(exe.fileno())
            _require(stat.S_ISREG(info.st_mode) and info.st_uid in (0, os.geteuid()) and
                     not info.st_mode & 0o022 and 0 < info.st_size <= 64 * 1024**2 and
                     os.access(p, os.X_OK) and sha256(exe.read()).hexdigest() == adb_sha256,
                     "ADB identity does not match the configured trusted platform-tools binary.")
    except (OSError, TypeError, RuntimeError):
        raise Fault("MR_TEST_DEVICE", "Could not read the explicitly configured ADB binary.") from None
    base = [str(p), "-H", "127.0.0.1", "-P", "5037"]
    # Filter the result immediately: other devices, if listed, are not returned
    # or queried. No host discovery happens through the default run().
    output = _adb_argv([*base, "devices", "-l"])
    selected = [line.split() for line in output.splitlines()
                if line.split() and line.split()[0] == serial]
    if not selected:
        return {"status": "absent", "reason": "selected-usb-serial-not-listed"}
    _require(len(selected) == 1 and len(selected[0]) >= 2, "ADB returned an ambiguous serial.")
    row = selected[0]
    if serial.startswith("emulator-"):
        return {"status": "emulator", "reason": "adb-emulator-serial"}
    if row[1] != "device" or not any(word.startswith("usb:") for word in row[2:]):
        return {"status": "unknown", "reason": "device-not-ready-or-not-usb"}
    # Bind checks to the selected transport ID as well as the serial listing; a
    # disconnect/replacement must not silently select a new transport.
    ids = [word[len("transport_id:"):] for word in row[2:] if word.startswith("transport_id:")]
    if len(ids) != 1 or not re.fullmatch(r"[1-9][0-9]{0,11}", ids[0]):
        return {"status": "unknown", "reason": "transport-identity-unavailable"}
    command = [*base, "-t", ids[0]]
    if _adb_argv([*command, "get-serialno"]) != serial:
        return {"status": "unknown", "reason": "transport-changed"}
    def prop(key):
        return _adb_argv([*command, "shell", "getprop", key])
    markers = [prop(key) for key in ("ro.kernel.qemu", "ro.boot.qemu", "ro.hardware",
                                     "ro.build.fingerprint", "ro.product.model")]
    sdk = prop("ro.build.version.sdk")
    if (_adb_argv([*command, "get-serialno"]) != serial):
        return {"status": "unknown", "reason": "transport-changed"}
    text = " ".join(markers[2:]).lower()
    if any(x == "1" for x in markers[:2]) or any(x in text for x in
            ("goldfish", "ranchu", "sdk_gphone", "generic_x86", "emulator", "virtualbox", "cuttlefish")):
        return {"status": "emulator", "reason": "android-emulator-properties"}
    if not (markers[2] and markers[3] and markers[4] and re.fullmatch(r"[1-9][0-9]{0,2}", sdk)):
        return {"status": "unknown", "reason": "insufficient-hardware-observation"}
    digest = sha256(b"mossrail-adb-device/v1\0" + serial.encode("ascii")).hexdigest()
    return {"status": "observed-real", "transport": "usb", "device_sha256": digest, "sdk": int(sdk),
            "evidence": "explicit authorized USB transport and Android hardware properties; not hardware attestation"}


def _strict(raw):
    def pairs(rows):
        obj = dict(rows)
        if len(obj) != len(rows):
            raise ValueError("duplicate key")
        return obj
    return json.loads(raw, object_pairs_hook=pairs)


def verify_receipt(root, receipt, *, expected_sha256, artifact, instrumentation_sha256, device):
    """Verify externally instrumented evidence against host-controlled exact pins.

    Receipts are untrusted data unless the externally observed device and SHA
    pins provided by the caller are authentic. No device code is run here.
    """
    _require(_pin(expected_sha256) and _pin(instrumentation_sha256) and type(device) is dict and
             device.get("status") == "observed-real" and device.get("transport") == "usb" and
             _pin(device.get("device_sha256")) and type(device.get("sdk")) is int,
             "Physical test evidence requires an explicitly observed USB device and trusted pins.")
    try:
        with Workspace(root, Path(__file__), read_only=True) as w:
            raw, _ = w.read(receipt, 32 * 1024)
            artifact_raw, _ = w.read(artifact, 64 * 1024**2)
        _require(sha256(raw).hexdigest() == expected_sha256, "Physical receipt does not match the trusted pin.")
        doc = _strict(raw)
    except (UnicodeError, ValueError, RecursionError, OSError):
        raise Fault("MR_TEST_DEVICE", "Could not read the bounded Android evidence.") from None
    digest = sha256(artifact_raw).hexdigest()
    _require(type(doc) is dict and doc.keys() == {"schema", "artifact_sha256", "instrumentation_sha256",
             "device_sha256", "sdk", "checks"} and doc["schema"] == "mossrail.android-physical-test/v1"
             and doc["device_sha256"] == device["device_sha256"] and doc["sdk"] == device["sdk"]
             and type(doc["sdk"]) is int and doc["artifact_sha256"] == digest
             and doc["instrumentation_sha256"] == instrumentation_sha256,
             "Physical receipt identity does not match the artifact, instrumentation or device.")
    _require(type(doc["checks"]) is list and 1 <= len(doc["checks"]) <= 64, "Invalid physical test check list.")
    known = set()
    for row in doc["checks"]:
        _require(type(row) is dict and row.keys() == {"id", "status", "elapsed_ms"}
                 and type(row["id"]) is str and _CHECK.fullmatch(row["id"]) and row["id"] not in known
                 and row["status"] in ("passed", "failed")
                 and type(row["elapsed_ms"]) is int and 0 <= row["elapsed_ms"] <= 3_600_000,
                 "Invalid physical check.")
        known.add(row["id"])
    return {"schema": "mossrail.android-physical-receipt/v1", "artifact_sha256": digest,
            "receipt_sha256": expected_sha256, "checks": doc["checks"],
            "physical_device_tested": True,
            "passed": all(row["status"] == "passed" for row in doc["checks"]),
            "evidence": "externally pinned instrumented receipt; no test replay by this tool"}

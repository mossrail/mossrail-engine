"""Linux Vulkan loader and one real transfer/readback; no renderer or desktop surface."""
import ctypes as C
from hashlib import sha256
import json
from pathlib import Path
import platform
import struct
import subprocess
import sys

U, I, U64, P, S = C.c_uint32, C.c_int32, C.c_uint64, C.c_void_p, C.c_char_p


def record(name, *fields):
    return type(name, (C.Structure,), {"_fields_": list(fields)})


App = record("ApplicationInfo", ("s", I), ("next", P), ("app", S), ("av", U), ("engine", S), ("ev", U), ("api", U))
Instance = record("InstanceCreateInfo", ("s", I), ("next", P), ("flags", U), ("app", C.POINTER(App)),
                  ("layers", U), ("layerNames", P), ("extensions", U), ("extensionNames", P))
QueueProp = record("QueueFamilyProperties", ("flags", U), ("count", U), ("t", U), ("grain", U * 3))
QueueCI = record("DeviceQueueCreateInfo", ("s", I), ("next", P), ("flags", U), ("family", U), ("count", U),
                 ("priorities", C.POINTER(C.c_float)))
DeviceCI = record("DeviceCreateInfo", ("s", I), ("next", P), ("flags", U), ("count", U),
                  ("queues", C.POINTER(QueueCI)), ("layers", U), ("layernames", P),
                  ("extensions", U), ("extensionnames", P), ("features", P))
BufferCI = record("BufferCreateInfo", ("s", I), ("next", P), ("flags", U), ("size", U64), ("usage", U),
                  ("sharing", I), ("count", U), ("indices", P))
Requirements = record("MemoryRequirements", ("size", U64), ("alignment", U64), ("types", U))
MemoryType = record("MemoryType", ("flags", U), ("heap", U))
MemoryHeap = record("MemoryHeap", ("size", U64), ("flags", U))
MemoryProp = record("MemoryProperties", ("count", U), ("types", MemoryType * 32), ("heaps", U),
                    ("sizes", MemoryHeap * 16))
MemoryCI = record("MemoryAllocateInfo", ("s", I), ("next", P), ("size", U64), ("type", U))
PoolCI = record("CommandPoolCreateInfo", ("s", I), ("next", P), ("flags", U), ("family", U))
CommandAlloc = record("CommandBufferAllocateInfo", ("s", I), ("next", P), ("pool", P), ("level", I), ("count", U))
BeginCI = record("CommandBufferBeginInfo", ("s", I), ("next", P), ("flags", U), ("inherit", P))
MemBarrier = record("MemoryBarrier", ("s", I), ("next", P), ("before", U), ("after", U))
Submit = record("SubmitInfo", ("s", I), ("next", P), ("waitCount", U), ("wait", P), ("stage", P),
                ("cmdCount", U), ("commands", C.POINTER(P)), ("signalCount", U), ("signal", P))
FenceCI = record("FenceCreateInfo", ("s", I), ("next", P), ("flags", U))
PP = C.POINTER(P)
PU = C.POINTER(U)
_DEVICE_TYPES = {0: "other", 1: "integrated-gpu", 2: "discrete-gpu", 3: "virtual-gpu", 4: "cpu"}
_BYTES = 64
_PATTERNS = (0x1624C059, 0x9927E3A1)


class VulkanError(Exception):
    def __init__(self, stage, result=None):
        self.stage, self.result = stage, result


class API:
    def __init__(self, library):
        self.library = library

    def fn(self, name, rt, *args):
        function = getattr(self.library, name)
        function.argtypes, function.restype = args, rt
        return function

    def rc(self, name, types, *args):
        value = self.fn(name, I, *types)(*args)
        if value != 0:
            raise VulkanError(name, value)

    def void(self, name, types, *args):
        self.fn(name, None, *types)(*args)


def _address(value):
    return C.byref(value)


def _version(value):
    return f"{(value >> 22) & 127}.{(value >> 12) & 1023}.{value & 4095}"


def _transmit(api, physical, family, dev, queue):
    buf, mem, pool, cb, fence = (P() for _ in range(5))
    mapped = submitted = finished = False
    try:
        # VK_BUFFER_USAGE_TRANSFER_DST_BIT, exclusive sharing.
        api.rc("vkCreateBuffer", (P, P, P, PP), dev, _address(BufferCI(12, None, 0, _BYTES, 2, 0, 0, None)),
               None, _address(buf))
        wants = Requirements()
        api.void("vkGetBufferMemoryRequirements", (P, P, P), dev, buf, _address(wants))
        props = MemoryProp()
        api.void("vkGetPhysicalDeviceMemoryProperties", (P, P), physical, _address(props))
        memory_type = next((kind for kind in range(min(props.count, 32))
                            if wants.types & (1 << kind) and props.types[kind].flags & 6 == 6), None)
        if memory_type is None or not _BYTES <= wants.size <= 1024 * 1024:
            raise VulkanError("host-visible-coherent-memory")
        api.rc("vkAllocateMemory", (P, P, P, PP), dev, _address(MemoryCI(5, None, wants.size, memory_type)),
               None, _address(mem))
        api.rc("vkBindBufferMemory", (P, P, P, U64), dev, buf, mem, 0)
        api.rc("vkCreateCommandPool", (P, P, P, PP), dev, _address(PoolCI(39, None, 0, family)),
               None, _address(pool))
        api.rc("vkAllocateCommandBuffers", (P, P, PP), dev, _address(CommandAlloc(40, None, pool, 0, 1)),
               _address(cb))
        api.rc("vkBeginCommandBuffer", (P, P), cb, _address(BeginCI(42, None, 1, None)))
        for i, pattern in enumerate(_PATTERNS):
            api.void("vkCmdFillBuffer", (P, P, U64, U64, U), cb, buf, i * (_BYTES // 2), _BYTES // 2, pattern)
        # TRANSFER_WRITE -> HOST_READ; a fence confirms the submission is done.
        api.void("vkCmdPipelineBarrier", (P, U, U, U, U, P, U, P, U, P), cb, 0x1000, 0x4000, 0, 1,
                 _address(MemBarrier(46, None, 0x1000, 0x2000)), 0, None, 0, None)
        api.rc("vkEndCommandBuffer", (P,), cb)
        api.rc("vkCreateFence", (P, P, P, PP), dev, _address(FenceCI(8, None, 0)), None, _address(fence))
        api.rc("vkQueueSubmit", (P, U, P, P), queue, 1,
               _address(Submit(4, None, 0, None, None, 1, C.pointer(cb), 0, None)), fence)
        submitted = True
        api.rc("vkWaitForFences", (P, U, PP, U, U64), dev, 1, _address(fence), 1, 3_000_000_000)
        finished = True
        address = P()
        api.rc("vkMapMemory", (P, P, U64, U64, U, PP), dev, mem, 0, _BYTES, 0, _address(address))
        mapped = True
        data = C.string_at(address, _BYTES)
        expected = b"".join(struct.pack("=I", part) * (_BYTES // 8) for part in _PATTERNS)
        if data != expected:
            raise VulkanError("transfer-readback-mismatch")
        return {"operation": "vkCmdFillBuffer", "bytes": len(data), "readback_sha256": sha256(data).hexdigest(),
                "distinct_patterns": len(_PATTERNS), "verified": True}
    finally:
        # Never destroy resources still in use after a wait failure. If the
        # driver remains stuck, the bounded parent terminates this worker.
        if submitted and not finished:
            vk_wait_idle = api.fn("vkDeviceWaitIdle", I, P)
            vk_wait_idle(dev)
        if mapped:
            api.void("vkUnmapMemory", (P, P), dev, mem)
        if fence:
            api.void("vkDestroyFence", (P, P, P), dev, fence, None)
        if pool:
            api.void("vkDestroyCommandPool", (P, P, P), dev, pool, None)
        if buf:
            api.void("vkDestroyBuffer", (P, P, P), dev, buf, None)
        if mem:
            api.void("vkFreeMemory", (P, P, P), dev, mem, None)


def _base(status="unavailable"):
    return {"schema": "mossrail.platform-vulkan/v1", "status": status, "loader": None,
            "instance_created": False, "devices": [], "selected": None, "transfer": None,
            "renderer_verified": False}


def _worker():
    d = _base()
    if platform.system() != "Linux" or C.sizeof(P) != 8:
        return {**d, "reason": "probe supports 64-bit Linux only"}
    try:
        vk = API(C.CDLL("libvulkan.so.1"))
    except OSError:
        return {**d, "reason": "system Vulkan loader unavailable"}
    d["loader"] = "libvulkan.so.1"
    instance, dev = P(), P()
    try:
        app = App(0, None, b"Mossrail probe", 1, b"Mossrail", 1, 1 << 22)
        info = Instance(1, None, 0, C.pointer(app), 0, None, 0, None)
        vk.rc("vkCreateInstance", (P, P, PP), _address(info), None, _address(instance))
        d["instance_created"] = True
        total = U()
        vk.rc("vkEnumeratePhysicalDevices", (P, PU, P), instance, _address(total), None)
        if not 0 < total.value <= 64:
            return {**d, "reason": "no bounded physical-device enumeration"}
        handles = (P * total.value)()
        vk.rc("vkEnumeratePhysicalDevices", (P, PU, P), instance, _address(total), handles)
        candidates = []
        for idx in range(total.value):
            physical = handles[idx]
            # Vulkan's fixed 1.0 property prefix followed by limits/sparse
            # structures. Pad well beyond sizeof(VkPhysicalDeviceProperties).
            raw = (U64 * 512)()
            vk.void("vkGetPhysicalDeviceProperties", (P, P), physical, raw)
            v, _, vendor, device, kind = struct.unpack_from("=5I", raw)
            name = bytes(raw)[20:276].split(b"\0", 1)[0].decode("utf-8", "replace")
            count = U()
            vk.void("vkGetPhysicalDeviceQueueFamilyProperties", (P, PU, P), physical, _address(count), None)
            queue = None
            if 0 < count.value <= 256:
                props = (QueueProp * count.value)()
                vk.void("vkGetPhysicalDeviceQueueFamilyProperties", (P, PU, P), physical, _address(count), props)
                queue = next((j for j, q in enumerate(props[:count.value]) if q.count and q.flags & 7), None)
            row = {"name": name, "kind": _DEVICE_TYPES.get(kind, "unknown"), "api_version": _version(v),
                   "vendor_id": vendor, "device_id": device, "transfer_queue": queue}
            d["devices"].append(row)
            if queue is not None:
                candidates.append((kind != 4, idx, queue))
        if not candidates:
            return {**d, "reason": "no transfer-capable device and queue"}
        _, idx, family = min(candidates)
        physical = handles[idx]
        d["selected"] = d["devices"][idx]
        priority = C.c_float(1)
        qci = QueueCI(2, None, 0, family, 1, C.pointer(priority))
        create = DeviceCI(3, None, 0, 1, C.pointer(qci), 0, None, 0, None, None)
        vk.rc("vkCreateDevice", (P, P, P, PP), physical, _address(create), None, _address(dev))
        queue = P()
        vk.void("vkGetDeviceQueue", (P, U, U, PP), dev, family, 0, _address(queue))
        if not queue:
            raise VulkanError("vkGetDeviceQueue")
        d["transfer"] = _transmit(vk, physical, family, dev, queue)
        d["status"] = "passed"
    except (VulkanError, AttributeError) as exc:
        stage, result = (exc.stage, exc.result) if isinstance(exc, VulkanError) else ("loader-entrypoint", None)
        d.update(status="unavailable" if stage == "vkCreateInstance" and result == -9 else "failed",
                 stage=stage, vk_result=result)
    finally:
        if dev:
            vk.void("vkDestroyDevice", (P, P), dev, None)
        if instance:
            vk.void("vkDestroyInstance", (P, P), instance, None)
    return d


def probe():
    """Run in a bounded child, so a broken loader does not crash the caller."""
    try:
        run = subprocess.run([sys.executable, "-B", str(Path(__file__).resolve()), "--worker"],
                             capture_output=True, timeout=15, check=False)
        if run.returncode != 0 or len(run.stdout) > 128 * 1024:
            return {**_base("failed"), "reason": "Vulkan worker failed", "worker_exit": run.returncode}
        return json.loads(run.stdout)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return {**_base("failed"), "reason": "Vulkan worker unavailable or reached the deadline"}


if __name__ == "__main__":
    if sys.argv[1:] != ["--worker"]:
        raise SystemExit("The Vulkan probe is used through probe().")
    print(json.dumps(_worker(), sort_keys=True))

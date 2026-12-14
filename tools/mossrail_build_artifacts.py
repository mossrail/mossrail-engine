"""Read ELF/WebAssembly build artifacts without executing them; separate ELF symbols."""
import hashlib
import os
from pathlib import Path
import re
import stat
import struct
import subprocess
import tempfile
import zlib

from asset_inventory import InventoryError, file_fd, project_root
from mossrail_document import Fault, fail

CAP = 128 * 1024 * 1024
MAX_SECTIONS = 4096
MAX_IMPORTS = 4096
MAX_NAME = 512
MACHINES = {3: "x86", 8: "mips", 20: "powerpc", 21: "powerpc64", 22: "s390",
            40: "arm", 62: "x86_64", 183: "aarch64", 243: "riscv", 258: "loongarch"}
OBJCOPY = ("/usr/bin/llvm-objcopy", "/usr/bin/llvm-objcopy-19", "/usr/bin/objcopy")
OUTPUT_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,95}\Z")


def require(ok, kind, text):
    if not ok:
        fail("MR_BUILD_ARTIFACT_" + kind, text)


def read(path):
    item = Path(path)
    try:
        with project_root(item.parent) as folder, file_fd(folder, item.name) as (fd, info):
            require(0 < info.st_size <= CAP, "LIMIT", "Build artifact exceeds its byte limit or is empty.")
            with os.fdopen(os.dup(fd), "rb") as source:
                raw = source.read(info.st_size + 1)
            require(len(raw) == info.st_size, "IO", "Build artifact changed during reading.")
            return raw
    except (OSError, InventoryError) as exc:
        raise Fault("MR_BUILD_ARTIFACT_IO", "Cannot safely read the selected build artifact.") from exc


def string(raw):
    require(len(raw) <= MAX_NAME, "FORMAT", "Artifact metadata string exceeds its limit.")
    try:
        value = raw.decode("utf-8")
    except UnicodeError as exc:
        raise Fault("MR_BUILD_ARTIFACT_FORMAT", "Invalid artifact metadata text.") from exc
    require(all(c.isprintable() for c in value), "FORMAT", "Invalid artifact metadata characters.")
    return value


def cstring(raw, start):
    require(0 <= start < len(raw), "FORMAT", "Artifact string table offset is invalid.")
    end = raw.find(b"\0", start, start + MAX_NAME + 1)
    require(end != -1, "FORMAT", "Artifact string table record is unterminated.")
    return string(raw[start:end])


def span(raw, offset, size):
    require(0 <= offset <= len(raw) and 0 <= size <= len(raw)-offset, "FORMAT",
            "Artifact range lies outside the file.")
    return raw[offset:offset+size]


def words(raw, label, offset):
    size = struct.calcsize(label)
    require(0 <= offset <= len(raw)-size, "FORMAT", "Artifact header is truncated.")
    return struct.unpack_from(label, raw, offset)


def note_ids(data, endian):
    pos, values = 0, set()
    for _ in range(MAX_SECTIONS):
        if len(data)-pos < 12:
            require(not any(data[pos:]), "FORMAT", "Truncated ELF note.")
            return values
        count, size, kind = words(data, endian+"III", pos)
        name = span(data, pos+12, count)
        begin = pos+12+((count+3)&~3)
        end = begin+((size+3)&~3)
        require(end <= len(data), "FORMAT", "ELF note descriptor exceeds its segment.")
        if kind == 3 and name == b"GNU\0":
            require(1 <= size <= 64, "FORMAT", "Invalid GNU build ID size.")
            values.add(data[begin:begin+size].hex())
        pos = end
    require(False, "LIMIT", "ELF note count exceeds its budget.")


def elf(raw):
    require(len(raw) >= 16 and raw[4] in (1, 2) and raw[5] in (1, 2) and raw[6] == 1,
            "FORMAT", "Invalid ELF class, byte order or version.")
    wide = raw[4] == 2
    endian = "<" if raw[5] == 1 else ">"
    typ, machine, version, _, phoff, shoff, _, hdrsize, phsize, phnum, shsize, shnum, shnames = words(
        raw, endian+("HHIQQQIHHHHHH" if wide else "HHIIIIIHHHHHH"), 16)
    require(version == 1 and hdrsize == (64 if wide else 52), "FORMAT", "Invalid ELF header size or version.")
    shfmt = endian+("IIQQQQIIQQ" if wide else "IIIIIIIIII")
    phfmt = endian+("IIQQQQQQ" if wide else "IIIIIIII")
    sections = []
    if shoff:
        require(shsize == struct.calcsize(shfmt), "FORMAT", "Invalid ELF section entry size.")
        first = words(raw, shfmt, shoff)
        shnum = shnum or first[5]
        shnames = first[6] if shnames == 0xffff else shnames
        phnum = first[7] if phnum == 0xffff else phnum
        require(0 < shnum <= MAX_SECTIONS and shnames < shnum, "LIMIT", "Invalid ELF section count or names index.")
        sections = [words(raw, shfmt, shoff+i*shsize) for i in range(shnum)]
    else:
        require(not shnum and not shnames, "FORMAT", "Invalid absent ELF section table.")
    require(phnum <= MAX_SECTIONS and (not phnum or phoff and phsize == struct.calcsize(phfmt)),
            "LIMIT", "Invalid ELF program header count or entry size.")
    notes, debug, loads, dynamic = [], [], [], []
    interpreter = debuglink = None
    has_symbols = False
    for i in range(phnum):
        values = words(raw, phfmt, phoff+i*phsize)
        kind, offset, virtual, length = (tuple(values[x] for x in (0, 2, 3, 5)) if wide else
                                          tuple(values[x] for x in (0, 1, 2, 4)))
        if length:
            require(offset <= len(raw) and length <= len(raw)-offset, "FORMAT", "ELF segment exceeds the file.")
        if kind == 1:
            loads.append((virtual, offset, length))
        elif kind == 2 and length:
            dynamic.append((offset, length))
        elif kind == 3 and length:
            require(length <= MAX_NAME, "FORMAT", "ELF interpreter name exceeds its budget.")
            interpreter = cstring(span(raw, offset, length), 0)
        elif kind == 4 and length:
            notes.append((offset, length))
    strtab = span(raw, sections[shnames][4], sections[shnames][5]) if sections and shnames else b""
    section_dynamic = []
    for record in sections:
        namepos, kind, _, _, offset, length, link, _, _, _ = record
        name = cstring(strtab, namepos) if strtab else ""
        if name.startswith((".debug_", ".zdebug_")) and length:
            debug.append(name)
        has_symbols |= kind == 2 and length > 0  # SHT_SYMTAB
        if kind == 7 and length:  # SHT_NOTE
            notes.append((offset, length))
        if kind == 6 and length:
            require(link < len(sections), "FORMAT", "ELF dynamic section string table is invalid.")
            section_dynamic.append((offset, length, sections[link][4], sections[link][5]))
        if name == ".gnu_debuglink" and length:
            require(length <= MAX_NAME+8, "FORMAT", "ELF debug link exceeds its limit.")
            link_data = span(raw, offset, length)
            filename = cstring(link_data, 0)
            start = (len(filename.encode("utf-8"))+4)&~3
            crc, = words(link_data, endian+"I", start)
            debuglink = {"file": filename, "crc32": f"{crc:08x}"}

    numbers = endian+("qQ" if wide else "iI")
    def dependencies(offset, length, section_table=None):
        out, table, table_size = [], None, None
        size = struct.calcsize(numbers)
        require(length % size == 0 and length // size <= MAX_SECTIONS,
                "LIMIT", "ELF dynamic entry budget exceeded.")
        for where in range(offset, offset+length, size):
            tag, value = words(raw, numbers, where)
            if not tag:
                break
            if tag == 1:
                out.append(value)
            elif tag == 5:
                table = value
            elif tag == 10:
                table_size = value
        if not out:
            return []
        if section_table is not None:
            string_end = span(raw, *section_table)
        else:
            require(table is not None and table_size is not None, "FORMAT", "Missing ELF dynamic string table.")
            reference = next(((offset_+table-begin, table_size) for begin, offset_, count in loads
                              if begin <= table < begin+count and table_size <= begin+count-table), None)
            require(reference is not None, "FORMAT", "ELF dynamic string table is not file-backed.")
            string_end = span(raw, *reference)
        return [cstring(string_end, value) for value in out]

    needed = []
    for offset, length in set(dynamic):
        needed.extend(dependencies(offset, length))
    if not dynamic:
        for offset, length, name_offset, name_length in section_dynamic:
            needed.extend(dependencies(offset, length, (name_offset, name_length)))
    ids = set()
    for offset, length in sorted(set(notes)):
        require(length <= 1024*1024, "LIMIT", "ELF note segment exceeds its budget.")
        ids.update(note_ids(span(raw, offset, length), endian))
    require(len(ids) <= 1, "FORMAT", "Conflicting ELF GNU build IDs.")
    return {"format": "elf", "machine": MACHINES.get(machine, f"elf-machine-{machine}"),
            "machine_id": machine, "bits": 64 if wide else 32,
            "endian": "little" if endian == "<" else "big",
            "elf_type": typ, "dependencies": sorted(set(needed)), "interpreter": interpreter,
            "build_id": next(iter(ids), None), "debug_sections": sorted(set(debug)),
            "has_symbols": has_symbols, "debuglink": debuglink}


class WasmReader:
    def __init__(self, raw):
        self.raw, self.at = raw, 0

    def take(self, size):
        result = span(self.raw, self.at, size)
        self.at += size
        return result

    def uint(self, bits=32):
        value = 0
        for shift in range(0, bits, 7):
            byte = self.take(1)[0]
            value |= (byte & 127) << shift
            if byte < 128:
                require(value < 1<<bits, "FORMAT", "WASM integer exceeds its bit width.")
                return value
        require(False, "FORMAT", "WASM integer is not terminated.")

    def text(self):
        size = self.uint()
        require(size <= MAX_NAME, "LIMIT", "WASM metadata name exceeds limits.")
        return string(self.take(size))

    def limits(self, memory=False):
        mode = self.uint()
        require(mode <= (7 if memory else 1) and (not mode & 2 or mode & 1),
                "FORMAT", "Unsupported WASM table or memory limits.")
        bits = 64 if mode & 4 else 32
        bottom = self.uint(bits)
        if mode & 1:
            require(self.uint(bits) >= bottom, "FORMAT", "WASM limits are reversed.")
        return bits


def wasm(raw):
    require(raw.startswith(b"\0asm\x01\0\0\0"), "FORMAT", "Expected a version-one WASM module.")
    stream = WasmReader(raw)
    stream.at = 8
    seen, custom, imports, ids, memory_bits = set(), set(), [], set(), set()
    number = 0
    kinds = ("function", "table", "memory", "global", "tag")
    while stream.at < len(raw):
        number += 1
        require(number <= MAX_SECTIONS, "LIMIT", "WASM section count limit exceeded.")
        kind = stream.take(1)[0]
        length = stream.uint()
        require(kind <= 13 and (not kind or kind not in seen), "FORMAT", "Invalid or repeated WASM section.")
        seen.add(kind)
        if kind not in (0, 2, 5):
            require(length <= len(raw)-stream.at, "FORMAT", "WASM section exceeds the file.")
            stream.at += length
            continue
        section = WasmReader(stream.take(length))
        if kind == 0:
            custom_name = section.text()
            custom.add(custom_name)
            if custom_name == "build_id":
                rest = section.raw[section.at:]
                require(1 <= len(rest) <= 64, "FORMAT", "Invalid WASM build ID size.")
                ids.add(rest.hex())
        elif kind == 5:
            count = section.uint()
            require(count <= 128, "LIMIT", "WASM memory table exceeds its limit.")
            for _ in range(count):
                memory_bits.add(section.limits(memory=True))
            require(section.at == len(section.raw), "FORMAT", "WASM memory section has trailing data.")
        else:
            count = section.uint()
            require(count <= MAX_IMPORTS, "LIMIT", "WASM import count limit exceeded.")
            for _ in range(count):
                module, name = section.text(), section.text()
                tag = section.take(1)[0]
                require(tag < len(kinds), "FORMAT", "Unsupported WASM import kind.")
                if tag == 0:
                    section.uint()
                elif tag == 1:
                    require(section.take(1)[0] in (0x70, 0x6f), "FORMAT", "Unsupported WASM import reference type.")
                    section.limits()
                elif tag == 2:
                    memory_bits.add(section.limits(memory=True))
                elif tag == 3:
                    value, mutable = section.take(2)
                    require(value in (0x7f, 0x7e, 0x7d, 0x7c, 0x7b, 0x70, 0x6f)
                            and mutable in (0, 1), "FORMAT", "Unsupported WASM global signature.")
                else:
                    require(section.uint() == 0, "FORMAT", "Unsupported WASM tag attribute.")
                    section.uint()
                imports.append({"module": module, "name": name, "kind": kinds[tag]})
            require(section.at == len(section.raw), "FORMAT", "WASM import section has trailing data.")
    require(len(ids) <= 1, "FORMAT", "Conflicting WASM build IDs.")
    return {"format": "wasm", "machine": "+".join(f"wasm{n}" for n in sorted(memory_bits)) or "wasm",
            "memory_bits": sorted(memory_bits), "dependencies": sorted({row["module"] for row in imports}),
            "imports": imports, "build_id": next(iter(ids), None), "interpreter": None,
            "debug_sections": sorted(item for item in custom if item.startswith((".debug_", ".zdebug_"))),
            "has_symbols": "name" in custom, "debuglink": None}


def inspect_bytes(raw):
    require(type(raw) is bytes and 0 < len(raw) <= CAP, "LIMIT", "Expected bounded binary artifact bytes.")
    if raw.startswith(b"\x7fELF"):
        details = elf(raw)
    elif raw.startswith(b"\0asm"):
        details = wasm(raw)
    else:
        require(False, "FORMAT", "Only ELF and WebAssembly binaries are supported.")
    return {**details, "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}


def inspect(path):
    return inspect_bytes(read(path))


def split_debug(source, stripped_path, debug_path):
    """Isolate symbol files with fixed host objcopy arguments; never load binary code."""
    raw = read(source)
    binary = inspect_bytes(raw)
    stripped_mode = 0o755 if os.access(source, os.X_OK) else 0o644
    if binary["format"] != "elf":
        return {"supported": False, "reason": "not-elf", "binary": binary, "debug": None}
    if not (binary["debug_sections"] or binary["has_symbols"]):
        return {"supported": False, "reason": "no-debug-or-symbol-table", "binary": binary, "debug": None}
    tool = next((name for name in OBJCOPY if os.access(name, os.X_OK)), None)
    if tool is None or not os.access("/usr/bin/prlimit", os.X_OK):
        return {"supported": False, "reason": "host-objcopy-unavailable", "binary": binary, "debug": None}
    stripped, debug = (Path(path).absolute() for path in (stripped_path, debug_path))
    require(stripped.parent == debug.parent and stripped.name != debug.name and
            all(OUTPUT_NAME.fullmatch(item.name) for item in (stripped, debug)), "OUTPUT",
            "Specify two distinct new simple filenames in one output directory.")
    try:
        with project_root(stripped.parent) as directory:
            for item in (stripped, debug):
                try:
                    os.stat(item.name, dir_fd=directory, follow_symlinks=False)
                except FileNotFoundError:
                    pass
                else:
                    require(False, "OUTPUT", "Debug separation never overwrites an existing output.")
            with tempfile.TemporaryDirectory(prefix=".mr-debug-", dir=stripped.parent) as staging:
                work = Path(staging)
                original = work / ".original"
                original.write_bytes(raw)
                for action in (
                    ["--only-keep-debug", original.name, debug.name],
                    ["--strip-debug", "--add-gnu-debuglink="+debug.name, original.name, stripped.name],
                ):
                    completed = subprocess.run(["/usr/bin/prlimit", f"--fsize={CAP}", "--cpu=10",
                                                "--as=1073741824", "--core=0", "--", tool, *action],
                                               cwd=work, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                               stderr=subprocess.DEVNULL, timeout=10,
                                               env={"PATH":os.defpath,"LC_ALL":"C"}, check=False)
                    if completed.returncode:
                        return {"supported": False, "reason": "host-objcopy-rejected-format",
                                "binary": binary, "debug": None}
                stripped_raw, debug_raw = read(work/stripped.name), read(work/debug.name)
                stripped_report, debug_report = inspect_bytes(stripped_raw), inspect_bytes(debug_raw)
                require(not stripped_report["debug_sections"] and stripped_report["build_id"] == binary["build_id"]
                        and debug_report["build_id"] == binary["build_id"]
                        and stripped_report["dependencies"] == binary["dependencies"]
                        and stripped_report["debuglink"] == {"file":debug.name,"crc32":f"{zlib.crc32(debug_raw):08x}"},
                        "OUTPUT", "Separated ELF debug link, identity or dependencies failed verification.")
                published = []
                try:
                    with project_root(work) as child:
                        for item, mode in ((debug, 0o644), (stripped, stripped_mode)):
                            os.chmod(item.name, mode, dir_fd=child)
                            info = os.stat(item.name, dir_fd=child, follow_symlinks=False)
                            os.link(item.name, item.name, src_dir_fd=child, dst_dir_fd=directory,
                                    follow_symlinks=False)
                            published.append((item.name, info))
                    os.fsync(directory)
                except OSError:
                    for name, prior in reversed(published):
                        try:
                            live = os.stat(name, dir_fd=directory, follow_symlinks=False)
                            if (prior.st_dev, prior.st_ino) == (live.st_dev, live.st_ino):
                                os.unlink(name, dir_fd=directory)
                        except FileNotFoundError:
                            pass
                    raise
                return {"supported": True, "binary": stripped_report, "debug": debug_report}
    except subprocess.TimeoutExpired as exc:
        raise Fault("MR_BUILD_ARTIFACT_TIMEOUT", "Host objcopy exceeded its bounded processing time.") from exc
    except (OSError, InventoryError) as exc:
        raise Fault("MR_BUILD_ARTIFACT_OUTPUT", "Could not safely separate ELF debug artifacts.") from exc

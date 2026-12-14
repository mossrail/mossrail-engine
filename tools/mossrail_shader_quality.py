#!/usr/bin/env python3
"""Compile and link an offline GLSL ES 3.00 pair without drawing."""
import argparse
import ctypes as c
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

from asset_inventory import InventoryError, project_root
from mossrail_art_check import read

SCHEMA = "mossrail.shader-quality/v1"
MAX_SHADER = 32 * 1024
MAX_LOG = 4096
TIMEOUT = 15
VERSION = re.compile(r"^[ \t]*#[ \t]*version[ \t]+300[ \t]+es[ \t]*$", re.ASCII)


def load_source(root, path):
    raw = read(root, path, MAX_SHADER)
    try:
        source = raw.decode("utf-8")
    except UnicodeError as exc:
        raise InventoryError("MR_SHADER_SOURCE", "Expected UTF-8 shader source.", path) from exc
    if not source.strip() or "\0" in source:
        raise InventoryError("MR_SHADER_SOURCE", "Expected nonempty source without NUL bytes.", path)
    first = next((line for line in source.splitlines() if line.strip()), "")
    if not VERSION.fullmatch(first):
        raise InventoryError("MR_SHADER_VERSION", "First nonempty line must be '#version 300 es'.", path)
    return source, {"path": path, "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw)}


def bindings(lib, signatures):
    bound = {}
    for name, (restype, *argtypes) in signatures.items():
        fn = getattr(lib, name)
        fn.restype = restype
        fn.argtypes = argtypes
        bound[name] = fn
    return bound


def run_egl(sources):
    """Worker-only: use a surfaceless EGL pbuffer and compile/link, without commands to draw."""
    p, i, u, s = c.c_void_p, c.c_int, c.c_uint, c.c_char_p
    pi, ps = c.POINTER(i), c.POINTER(s)
    # Khronos EGL / OpenGL ES constants.
    end, pbuffer, renderable_type, es3_bit = 0x3038, 0x0001, 0x3040, 0x0040
    surface_type, client_version, es_api = 0x3033, 0x3098, 0x30A0
    width, height = 0x3057, 0x3056
    vertex_shader, fragment_shader = 0x8B31, 0x8B30
    compile_status, link_status = 0x8B81, 0x8B82
    gl_vendor, gl_renderer, gl_version, glsl_version = 0x1F00, 0x1F01, 0x1F02, 0x8B8C
    try:
        egl = bindings(c.CDLL("libEGL.so.1"), {
            "eglGetDisplay": (p, p), "eglInitialize": (u, p, pi, pi),
            "eglBindAPI": (u, u), "eglChooseConfig": (u, p, pi, c.POINTER(p), i, pi),
            "eglCreatePbufferSurface": (p, p, p, pi), "eglCreateContext": (p, p, p, p, pi),
            "eglMakeCurrent": (u, p, p, p, p), "eglDestroySurface": (u, p, p),
            "eglDestroyContext": (u, p, p), "eglTerminate": (u, p), "eglGetError": (i,),
        })
        gl = bindings(c.CDLL("libGLESv2.so.2"), {
            "glGetString": (s, u), "glCreateShader": (u, u), "glShaderSource": (None, u, i, ps, pi),
            "glCompileShader": (None, u), "glGetShaderiv": (None, u, u, pi),
            "glGetShaderInfoLog": (None, u, i, pi, p), "glDeleteShader": (None, u),
            "glCreateProgram": (u,), "glAttachShader": (None, u, u), "glLinkProgram": (None, u),
            "glGetProgramiv": (None, u, u, pi), "glGetProgramInfoLog": (None, u, i, pi, p),
            "glDeleteProgram": (None, u),
        })
    except (OSError, AttributeError) as exc:
        raise InventoryError("MR_SHADER_BACKEND", "Mesa EGL/GLES shared libraries are unavailable.") from exc

    def checked(value, stage):
        if not value:
            raise InventoryError("MR_SHADER_CONTEXT", f"{stage} failed (EGL 0x{egl['eglGetError']():04x}).")
        return value

    display = checked(egl["eglGetDisplay"](None), "eglGetDisplay")
    major, minor = i(), i()
    checked(egl["eglInitialize"](display, c.byref(major), c.byref(minor)), "eglInitialize")
    surf = ctx = program = None
    shaders = []
    try:
        checked(egl["eglBindAPI"](es_api), "eglBindAPI")
        cfg, count = p(), i()
        cfg_attrs = (i * 5)(renderable_type, es3_bit, surface_type, pbuffer, end)
        checked(egl["eglChooseConfig"](display, cfg_attrs, c.byref(cfg), 1, c.byref(count)),
                "eglChooseConfig")
        if not count.value:
            raise InventoryError("MR_SHADER_CONTEXT", "No EGL pbuffer config for OpenGL ES 3.")
        surf = checked(egl["eglCreatePbufferSurface"](display, cfg, (i * 5)(width, 1, height, 1, end)),
                       "eglCreatePbufferSurface")
        ctx = checked(egl["eglCreateContext"](display, cfg, None, (i * 3)(client_version, 3, end)),
                      "eglCreateContext")
        checked(egl["eglMakeCurrent"](display, surf, surf, ctx), "eglMakeCurrent")
        backend = {"kind": "egl-gles", "egl_version": f"{major.value}.{minor.value}"}
        for key, enum in (("vendor", gl_vendor), ("renderer", gl_renderer), ("gl_version", gl_version),
                          ("shading_language_version", glsl_version)):
            backend[key] = (gl["glGetString"](enum) or b"").decode("utf-8", errors="replace")[:256]
        if not backend["gl_version"].startswith("OpenGL ES 3."):
            raise InventoryError("MR_SHADER_CONTEXT", "Expected an OpenGL ES 3.x context.")

        status, buf = i(), c.create_string_buffer(MAX_LOG+1)
        stages, diagnostics = {}, []

        def status_and_log(obj, kind):
            field = compile_status if kind == "Shader" else link_status
            gl[f"glGet{kind}iv"](obj, field, c.byref(status))
            length = i()
            gl[f"glGet{kind}InfoLog"](obj, len(buf), c.byref(length), buf)
            log = buf.raw[:min(max(0, length.value), MAX_LOG)].decode("utf-8", errors="replace")
            return bool(status.value), log

        for name, stage_type in (("vertex", vertex_shader), ("fragment", fragment_shader)):
            shader = gl["glCreateShader"](stage_type)
            if not shader:
                raise InventoryError("MR_SHADER_CONTEXT", "OpenGL ES could not allocate a shader object.")
            shaders.append(shader)
            data = sources[name].encode("utf-8")
            text, length = s(data), i(len(data))
            gl["glShaderSource"](shader, 1, c.byref(text), c.byref(length))
            gl["glCompileShader"](shader)
            ok, log = status_and_log(shader, "Shader")
            stages[name] = {"ok": ok, "log": log}
            if not ok:
                diagnostics.append({"code": "MR_SHADER_COMPILE", "stage": name, "log": log})
        linked = None
        if not diagnostics:
            program = gl["glCreateProgram"]()
            if not program:
                raise InventoryError("MR_SHADER_CONTEXT", "OpenGL ES could not allocate a program object.")
            for shader in shaders:
                gl["glAttachShader"](program, shader)
            gl["glLinkProgram"](program)
            ok, log = status_and_log(program, "Program")
            linked = {"ok": ok, "log": log}
            if not ok:
                diagnostics.append({"code": "MR_SHADER_LINK", "stage": "program", "log": log})
        return {"backend": backend, "stages": stages, "link": linked, "diagnostics": diagnostics}
    finally:
        if program:
            gl["glDeleteProgram"](program)
        for shader in shaders:
            gl["glDeleteShader"](shader)
        if ctx:
            egl["eglMakeCurrent"](display, None, None, None)
            egl["eglDestroyContext"](display, ctx)
        if surf:
            egl["eglDestroySurface"](display, surf)
        egl["eglTerminate"](display)


def failure(exc):
    return {"schema": SCHEMA, "ok": False, "diagnostics": [{
        "code": exc.code, "path": exc.path, "message": str(exc)}]}


def check(root, vertex, fragment):
    """Read two bounded project-relative sources and call the compiler in a timed subprocess."""
    with project_root(root) as fd:
        v, vm = load_source(fd, vertex)
        f, fm = load_source(fd, fragment)
    # Force Mesa software (no display/GPU requirement); do not pass GL override variables.
    env = {"PATH": os.defpath, "EGL_PLATFORM": "surfaceless", "LIBGL_ALWAYS_SOFTWARE": "1",
           "LANG": "C.UTF-8", "MESA_SHADER_CACHE_DISABLE": "true"}
    try:
        cmd = [sys.executable, str(Path(__file__).resolve()), "--egl-worker"]
        proc = subprocess.run(cmd, input=json.dumps({"vertex": v, "fragment": f}),
                              timeout=TIMEOUT, capture_output=True, text=True, env=env)
        if proc.returncode == 2:
            response = json.loads(proc.stdout)
            e = response["diagnostics"][0]
            raise InventoryError(e["code"], e["message"])
        if proc.returncode != 0:
            raise InventoryError("MR_SHADER_BACKEND", f"EGL compiler worker failed ({proc.returncode}).")
        result = json.loads(proc.stdout)
    except subprocess.TimeoutExpired as exc:
        raise InventoryError("MR_SHADER_TIMEOUT", "EGL compiler exceeded 15 seconds.") from exc
    except (OSError, ValueError, KeyError, IndexError) as exc:
        raise InventoryError("MR_SHADER_BACKEND", "EGL compiler worker produced no valid result.") from exc
    return dict(result, schema=SCHEMA, ok=not result["diagnostics"], sources={"vertex": vm, "fragment": fm})


def worker():
    try:
        raw = sys.stdin.buffer.read(16 * MAX_SHADER + 1)
        if len(raw) > 16 * MAX_SHADER:
            raise InventoryError("MR_SHADER_SOURCE", "Worker request exceeds limits.")
        sources = json.loads(raw)
        if not isinstance(sources, dict) or set(sources) != {"vertex", "fragment"} or any(
                not isinstance(s, str) or len(s.encode("utf-8")) > MAX_SHADER or "\0" in s
                for s in sources.values()):
            raise InventoryError("MR_SHADER_SOURCE", "Invalid internal worker request.")
        result = run_egl(sources)
    except (ValueError, InventoryError) as exc:
        err = exc if isinstance(exc, InventoryError) else InventoryError(
            "MR_SHADER_SOURCE", "Invalid internal worker request.")
        print(json.dumps(failure(err), ensure_ascii=True))
        return 2
    print(json.dumps(result, ensure_ascii=True))
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", required=True)
    p.add_argument("--vertex", required=True)
    p.add_argument("--fragment", required=True)
    try:
        result = check(**vars(p.parse_args(argv)))
    except InventoryError as exc:
        print(json.dumps(failure(exc), ensure_ascii=True, sort_keys=True))
        return 2
    print(json.dumps(result, ensure_ascii=True, sort_keys=True))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(worker() if sys.argv[1:] == ["--egl-worker"] else main())

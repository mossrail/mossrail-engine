"""Fixed-source compute dispatch through offscreen Mesa EGL, no GPU needed."""
from contextlib import contextmanager
import ctypes as c

from mossrail_document import fail

P, I, U, B, S = c.c_void_p, c.c_int, c.c_uint, c.c_ubyte, c.c_char_p
PI, PS = c.POINTER(I), c.POINTER(S)
TARGETS = {"gles": (0x30A0, 0x0040, "libGLESv2.so.2", 3, 1, "egl-gles"),
           "desktop": (0x30A2, 0x0008, "libGL.so.1", 4, 3, "egl-opengl")}
GROUP = 8
SSBO = 0x90D2
BUFFER_UPDATE_BARRIER_BIT = 0x0200
SHADER_STORAGE_BARRIER_BIT = 0x2000
MAP_READ_BIT = 0x0001


def required(ok, code, message):
    if not ok:
        fail("MR_SHADER_COMPUTE_" + code, message)


def bindings(library, spec):
    result = {}
    for name, (output, *args) in spec.items():
        symbol = getattr(library, name)
        symbol.restype, symbol.argtypes = output, args
        result[name] = symbol
    return result


@contextmanager
def egl_context(target):
    """Open a private surfaceless EGL context in the calling bounded worker."""
    required(type(target) is str and target in TARGETS, "TARGET", "Expected GLES or desktop OpenGL target.")
    api, kind, lib, version_major, version_minor, label = TARGETS[target]
    try:
        egl = bindings(c.CDLL("libEGL.so.1"), {
            "eglGetPlatformDisplay": (P, U, P, P),
            "eglInitialize": (U, P, PI, PI), "eglBindAPI": (U, U),
            "eglChooseConfig": (U, P, PI, c.POINTER(P), I, PI),
            "eglCreatePbufferSurface": (P, P, P, PI), "eglCreateContext": (P, P, P, P, PI),
            "eglMakeCurrent": (U, P, P, P, P), "eglDestroySurface": (U, P, P),
            "eglDestroyContext": (U, P, P), "eglTerminate": (U, P),
            "eglGetError": (I,),
        })
        library = c.CDLL(lib)
        gl = bindings(library, {"glGetString": (S, U)})
    except (OSError, AttributeError):
        fail("MR_SHADER_COMPUTE_BACKEND", "Required local EGL/OpenGL libraries are unavailable.")

    def check(value, label):
        required(value, "CONTEXT", f"{label} failed (EGL 0x{egl['eglGetError']():04x}).")
        return value

    # EGL_PLATFORM_SURFACELESS_MESA: no rendering window or display service.
    display = check(egl["eglGetPlatformDisplay"](0x31DD, None, None), "Surfaceless EGL display")
    major, minor = I(), I()
    check(egl["eglInitialize"](display, c.byref(major), c.byref(minor)), "EGL initialize")
    surface = context = None
    try:
        check(egl["eglBindAPI"](api), "EGL bind API")
        config, count = P(), I()
        check(egl["eglChooseConfig"](display, (I * 5)(0x3040, kind, 0x3033, 0x0001, 0x3038),
                                      c.byref(config), 1, c.byref(count)), "EGL choose config")
        required(count.value == 1, "CONTEXT", "No local EGL pbuffer configuration for this target.")
        attrs = (0x3098, version_major, 0x30FB, version_minor)
        if target == "desktop":
            attrs += (0x30FD, 0x00000001)  # context profile: core
        attrs += (0x3038,)
        surface = check(egl["eglCreatePbufferSurface"](display, config, (I * 5)(0x3057, 1, 0x3056, 1, 0x3038)),
                        "EGL pbuffer")
        context = check(egl["eglCreateContext"](display, config, None, (I * len(attrs))(*attrs)),
                        "EGL context")
        check(egl["eglMakeCurrent"](display, surface, surface, context), "EGL make current")
        backend = {"kind": label, "egl_version": f"{major.value}.{minor.value}"}
        for key, token in (("vendor", 0x1F00), ("renderer", 0x1F01), ("gl_version", 0x1F02),
                           ("shading_language_version", 0x8B8C)):
            backend[key] = (gl["glGetString"](token) or b"").decode("utf-8", errors="replace")[:128]
        render = backend["renderer"].lower()
        required(any(name in render for name in ("llvmpipe", "softpipe", "swrast")), "BACKEND",
                 "Expected a Mesa software renderer, not hardware or an unknown provider.")
        yield library, backend
    finally:
        if context:
            egl["eglMakeCurrent"](display, None, None, None)
            egl["eglDestroyContext"](display, context)
        if surface:
            egl["eglDestroySurface"](display, surface)
        egl["eglTerminate"](display)


def source(target):
    version = "#version 310 es\nprecision highp int;\n" if target == "gles" else "#version 430 core\n"
    return (version + """
layout(local_size_x = 8) in;
layout(std430, binding = 0) buffer Samples { uint values[]; };
uniform uint count_in;
uniform uint scale_in;
uniform uint bias_in;
void main() {
    uint i = gl_GlobalInvocationID.x;
    if (i < count_in) {
        values[i] = values[i] * scale_in + bias_in;
    }
}
""").encode("ascii")


def u16(value):
    return type(value) is int and 0 <= value <= 65535


def compute(target, samples, scale, bias):
    """Execute fixed unsigned compute over between one and 64 scoped inputs."""
    required(type(samples) in (list, tuple) and 1 <= len(samples) <= 64
             and all(u16(value) for value in samples) and u16(scale) and u16(bias), "INPUT",
             "Compute inputs require 1 to 64 unsigned 16-bit samples and unsigned scale and bias.")
    with egl_context(target) as (library, backend):
        try:
            gl = bindings(library, {
                "glGetError": (U,), "glCreateShader": (U, U), "glShaderSource": (None, U, I, PS, PI),
                "glCompileShader": (None, U), "glGetShaderiv": (None, U, U, PI),
                "glDeleteShader": (None, U), "glCreateProgram": (U,), "glAttachShader": (None, U, U),
                "glLinkProgram": (None, U), "glGetProgramiv": (None, U, U, PI),
                "glDeleteProgram": (None, U), "glUseProgram": (None, U),
                "glGetUniformLocation": (I, U, S), "glUniform1ui": (None, I, U),
                "glGenBuffers": (None, I, c.POINTER(U)), "glDeleteBuffers": (None, I, c.POINTER(U)),
                "glBindBuffer": (None, U, U), "glBufferData": (None, U, c.c_ssize_t, P, U),
                "glBindBufferBase": (None, U, U, U), "glDispatchCompute": (None, U, U, U),
                "glMemoryBarrier": (None, U), "glMapBufferRange": (P, U, c.c_ssize_t, c.c_ssize_t, U),
                "glUnmapBuffer": (B, U),
            })
        except AttributeError:
            fail("MR_SHADER_COMPUTE_BACKEND", "The selected OpenGL library lacks the compute entrypoints.")

        def check_gl(phase):
            result = gl["glGetError"]()
            required(result == 0, "GL", f"Compute {phase} failed (GL 0x{result:04x}).")

        shader = gl["glCreateShader"](0x91B9)
        required(shader != 0, "GL", "Could not allocate the compute shader.")
        program, buffer = 0, U()
        try:
            data = source(target)
            text, source_size = S(data), I(len(data))
            gl["glShaderSource"](shader, 1, c.byref(text), c.byref(source_size))
            gl["glCompileShader"](shader)
            status = I()
            gl["glGetShaderiv"](shader, 0x8B81, c.byref(status))
            required(status.value == 1, "COMPILE", "Fixed compute shader did not compile.")
            program = gl["glCreateProgram"]()
            required(program != 0, "GL", "Could not allocate the compute program.")
            gl["glAttachShader"](program, shader)
            gl["glLinkProgram"](program)
            gl["glGetProgramiv"](program, 0x8B82, c.byref(status))
            required(status.value == 1, "LINK", "Fixed compute shader did not link.")
            gl["glUseProgram"](program)
            count = len(samples)
            for param, value in ((b"count_in", count), (b"scale_in", scale), (b"bias_in", bias)):
                location = gl["glGetUniformLocation"](program, param)
                required(location >= 0, "GL", "Expected compute uniform is inactive.")
                gl["glUniform1ui"](location, value)
            view = (c.c_uint32 * count)(*samples)
            size = c.sizeof(view)
            gl["glGenBuffers"](1, c.byref(buffer))
            required(buffer.value != 0, "GL", "Could not allocate the shader-storage buffer.")
            gl["glBindBuffer"](SSBO, buffer.value)
            gl["glBufferData"](SSBO, size, c.cast(view, P), 0x88EA)  # dynamic copy
            gl["glBindBufferBase"](SSBO, 0, buffer.value)
            check_gl("setup")
            groups = (count + GROUP - 1) // GROUP
            gl["glDispatchCompute"](groups, 1, 1)
            gl["glMemoryBarrier"](SHADER_STORAGE_BARRIER_BIT | BUFFER_UPDATE_BARRIER_BIT)
            check_gl("dispatch")
            address = gl["glMapBufferRange"](SSBO, 0, size, MAP_READ_BIT)
            required(address, "READBACK", "Could not map the computed shader-storage buffer.")
            try:
                actual = list((c.c_uint32 * count).from_address(address))
            finally:
                unmapped = gl["glUnmapBuffer"](SSBO)
            required(unmapped, "READBACK", "The computed shader-storage buffer became invalid.")
            check_gl("readback")
            return {"backend": backend, "values": actual, "dispatch_groups": groups}
        finally:
            if buffer.value:
                gl["glDeleteBuffers"](1, c.byref(buffer))
            if program:
                gl["glDeleteProgram"](program)
            gl["glDeleteShader"](shader)

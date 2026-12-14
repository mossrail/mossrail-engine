"""Install a defensive Linux process filter before running a local CI build step."""
import ctypes as C
import errno
import os
import resource
import socket
import sys


class Argument(C.Structure):
    _fields_=[("arg",C.c_uint),("op",C.c_int),("datum_a",C.c_uint64),("datum_b",C.c_uint64)]


def isolate():
    # libseccomp ABI: https://github.com/seccomp/libseccomp/blob/main/include/seccomp.h.in
    lib=C.CDLL("libseccomp.so.2",use_errno=True)
    ptr=C.c_void_p
    lib.seccomp_init.argtypes=[C.c_uint32]; lib.seccomp_init.restype=ptr
    lib.seccomp_syscall_resolve_name.argtypes=[C.c_char_p]
    lib.seccomp_rule_add_array.argtypes=[ptr,C.c_uint32,C.c_int,C.c_uint,C.POINTER(Argument)]
    lib.seccomp_load.argtypes=[ptr]; lib.seccomp_release.argtypes=[ptr]
    allow=0x7fff0000
    deny=0x00050000 | errno.EPERM
    ctx=lib.seccomp_init(allow)
    if not ctx:
        raise RuntimeError("seccomp_init failed")
    try:
        def rule(name,arg=None):
            n=lib.seccomp_syscall_resolve_name(name.encode("ascii"))
            if n<0 or lib.seccomp_rule_add_array(ctx,deny,n,1 if arg is not None else 0,
                                                 C.byref(arg) if arg is not None else None):
                raise RuntimeError("required process filter rule unavailable")
        for name in ("socket","socketpair"):
            rule(name,Argument(0,1,socket.AF_UNIX,0))  # SCMP_CMP_NE
        # Neither inherited host agent sockets nor existing local listeners are needed.
        for name in ("connect","bind","listen","accept","accept4","io_uring_setup"):
            rule(name)
        if lib.seccomp_load(ctx):
            raise RuntimeError("could not load process filter")
    finally:
        lib.seccomp_release(ctx)


def main():
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    resource.setrlimit(resource.RLIMIT_FSIZE,(32*1024**2,32*1024**2))
    os.umask(0o077)
    isolate()
    if sys.argv[1:]==["--probe"]:
        for family in (socket.AF_INET,socket.AF_INET6):
            try:
                with socket.socket(family,socket.SOCK_STREAM):
                    pass
            except PermissionError:
                continue
            raise RuntimeError("network socket was unexpectedly allowed")
        first,second=socket.socketpair()
        with first,second:
            first.sendall(b"ci")
            assert second.recv(2)==b"ci"
        print('{"network_socket_denied":true,"private_socketpair_available":true}')
        return
    points=sys.argv[1:]
    if not points or not os.path.isabs(points[0]):
        raise RuntimeError("CI step must name an absolute executable")
    os.execv(points[0],points)


if __name__=="__main__":
    main()

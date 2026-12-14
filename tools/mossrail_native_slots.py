"""Cooperative Linux admission for two native jobs per configured project.

Only the host provisions a private external slot namespace. Sessions never
create, truncate, rename, or remove its files. All cooperating callers must
use the same namespace; this is not a limit on other processes or cgroups.
"""
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
import errno
import fcntl
import os
from pathlib import Path
import stat
import sys

from asset_inventory import InventoryError, file_fd, inode, project_root as plain_directory, snapshot
from mossrail_access_policy import identifier
from mossrail_document import Fault, decode

SCHEMA = "mossrail.native-slots/v1"
BINDING = "project.json"
LOCKS = ("slot-0.lock", "slot-1.lock")
EXPECTED = frozenset((BINDING, *LOCKS))
MAX_BINDING_BYTES = 4096
_CONFIG_MESSAGE = "Expected one stable, private external native slot directory bound to this project and workspace."


def config_fault():
    return Fault("MR_BUDGET_CONFIG", _CONFIG_MESSAGE)


def must(condition):
    if not condition:
        raise config_fault()


def private(info, *, directory=False):
    must(info.st_uid == os.geteuid())
    if directory:
        must(stat.S_ISDIR(info.st_mode) and stat.S_IMODE(info.st_mode) == 0o700)
    else:
        must(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and stat.S_IMODE(info.st_mode) == 0o600)


def contains_ancestor(child, parent):
    target = inode(os.fstat(parent))
    current = os.dup(child)
    try:
        for _ in range(256):
            here = inode(os.fstat(current))
            if here == target:
                return True
            upper = os.open("..", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
                            dir_fd=current)
            os.close(current)
            current = upper
            if inode(os.fstat(current)) == here:
                return False
        raise config_fault()
    finally:
        os.close(current)


def normalize(path):
    # Linux treats a double-slash anchor identically to a single slash.
    return Path("/" + os.path.abspath(path).lstrip("/"))


def normalized_paths(path, workspace):
    requested, project_path = Path(path), Path(workspace)
    must(requested.is_absolute() and ".." not in requested.parts and ".." not in project_path.parts)
    requested, project_path = normalize(requested), normalize(project_path)
    must(not requested.is_relative_to(project_path) and not project_path.is_relative_to(requested))
    return requested, project_path


def exact_names(directory):
    names = set()
    with os.scandir(directory) as listing:
        for entry in listing:
            must(entry.name in EXPECTED and entry.name not in names)
            names.add(entry.name)
    must(names == EXPECTED)


def named_info(directory, name):
    return os.stat(name, dir_fd=directory, follow_symlinks=False)


def read_binding(fd, info, project, workspace_identity):
    must(0 < info.st_size <= MAX_BINDING_BYTES)
    raw = bytearray()
    while len(raw) < info.st_size:
        piece = os.read(fd, info.st_size - len(raw))
        must(piece)
        raw.extend(piece)
    try:
        value = decode(raw)
    except Fault as exc:
        raise config_fault() from exc
    dev, ino = workspace_identity
    must(type(value) is dict and set(value) == {"schema", "project", "workspace_device", "workspace_inode"}
         and value["schema"] == SCHEMA and value["project"] == project
         and type(value["workspace_device"]) is int and value["workspace_device"] == dev
         and type(value["workspace_inode"]) is int and value["workspace_inode"] == ino)


def inspect(stack, directory, workspace_identity, project):
    exact_names(directory)
    metadata, slot_fds = [], []
    for name in (BINDING, *LOCKS):
        fd, info = stack.enter_context(file_fd(directory, name))
        private(info)
        metadata.append(snapshot(info))
        if name == BINDING:
            read_binding(fd, info, project, workspace_identity)
        else:
            must(info.st_size == 0)
            slot_fds.append(fd)
    return tuple(metadata), tuple(slot_fds)


def check_current(path, workspace, directory_id, workspace_id, metadata):
    # Reopen the operator-selected paths before granting admission. An
    # existing process never follows or silently accepts replacement locks.
    with plain_directory(path) as current, plain_directory(workspace) as current_project:
        current_info = os.fstat(current)
        private(current_info, directory=True)
        must(inode(current_info) == directory_id and inode(os.fstat(current_project)) == workspace_id)
        exact_names(current)
        for name, expected in zip((BINDING, *LOCKS), metadata):
            observed = named_info(current, name)
            private(observed)
            must(snapshot(observed) == expected)


@dataclass(frozen=True)
class NativeSlots:
    path: Path
    workspace: Path
    project_id: str
    _directory_id: tuple[int, int]
    _workspace_id: tuple[int, int]
    _metadata: tuple

    @classmethod
    def open(cls, path, project_root, project_id):
        """Read the exact host-provisioned binding without changing the filesystem."""
        must(sys.platform == "linux" and identifier(project_id))
        try:
            target, workspace = normalized_paths(path, project_root)
            with plain_directory(target) as directory, plain_directory(workspace) as project:
                info = os.fstat(directory)
                private(info, directory=True)
                must(not contains_ancestor(directory, project) and not contains_ancestor(project, directory))
                workspace_id = inode(os.fstat(project))
                directory_id = inode(info)
                with ExitStack() as files:
                    metadata, _ = inspect(files, directory, workspace_id, project_id)
                check_current(target, workspace, directory_id, workspace_id, metadata)
        except (OSError, InventoryError, TypeError, ValueError) as exc:
            raise config_fault() from exc
        return cls(target, workspace, project_id, directory_id, workspace_id, metadata)

    def bind_workspace(self, fd):
        """Refuse a workspace descriptor different from the provisioned project."""
        try:
            info = os.fstat(fd)
            must(stat.S_ISDIR(info.st_mode) and inode(info) == self._workspace_id)
        except OSError as exc:
            raise config_fault() from exc

    def _admit(self):
        held = None
        try:
            with plain_directory(self.path) as directory, plain_directory(self.workspace) as project:
                info = os.fstat(directory)
                private(info, directory=True)
                must(inode(info) == self._directory_id and inode(os.fstat(project)) == self._workspace_id)
                with ExitStack() as files:
                    metadata, fds = inspect(files, directory, self._workspace_id, self.project_id)
                    must(metadata == self._metadata)
                    for index, fd in enumerate(fds):
                        try:
                            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                        except OSError as exc:
                            if exc.errno in (errno.EAGAIN, errno.EWOULDBLOCK):
                                continue
                            raise
                        # Keep this open-file description alive after the
                        # defensive named-file context finishes validating.
                        held = os.dup(fd)
                        break
                check_current(self.path, self.workspace, self._directory_id, self._workspace_id, self._metadata)
                if held is None:
                    raise Fault("MR_BUDGET_NATIVE_BUSY", "Both cooperative native job slots are occupied.")
                return held, index
        except BaseException as exc:
            if held is not None:
                os.close(held)
            if isinstance(exc, (OSError, InventoryError, TypeError, ValueError)):
                raise config_fault() from exc
            raise

    @contextmanager
    def acquire(self):
        """Hold one shared nonblocking slot for the native call, then release it."""
        fd, index = self._admit()
        try:
            yield index
        finally:
            os.close(fd)

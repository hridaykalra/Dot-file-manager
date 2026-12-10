"""Descriptor-relative filesystem access for profile and live configuration files."""
import errno
import hashlib
import os
import stat
import uuid
from contextlib import contextmanager
from pathlib import Path

MAX_FILE = 32 * 1024 * 1024


def parts(path):
    if not isinstance(path, str) or any(
        p in ("", ".", "..") or "\\" in p or any(ord(c) < 32 for c in p)
        for p in path.split("/")
    ):
        raise ValueError(f"Invalid relative path: {path!r}")
    return path.split("/")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def sync_dir(path):
    fd = os.open(path, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


class Tree:
    def __init__(self, root):
        self.root = Path(root)

    @contextmanager
    def parent(self, path, create=False):
        *parents, leaf = parts(path)
        fd = os.open(self.root, os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            for segment in parents:
                try:
                    child = os.open(segment, os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
                except FileNotFoundError:
                    if not create:
                        raise
                    os.mkdir(segment, mode=0o700, dir_fd=fd)
                    os.fsync(fd)
                    child = os.open(segment, os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
                os.close(fd)
                fd = child
            yield fd, leaf
        finally:
            os.close(fd)

    def kind(self, path):
        try:
            with self.parent(path) as (fd, leaf):
                mode = os.stat(leaf, dir_fd=fd, follow_symlinks=False).st_mode
        except FileNotFoundError:
            return "missing"
        if stat.S_ISREG(mode):
            return "file"
        if stat.S_ISDIR(mode):
            return "directory"
        if stat.S_ISLNK(mode):
            return "symlink"
        return "special file"

    def file_size(self, path):
        try:
            with self.parent(path) as (fd, leaf):
                info = os.stat(leaf, dir_fd=fd, follow_symlinks=False)
        except FileNotFoundError:
            return None
        return info.st_size if stat.S_ISREG(info.st_mode) else None

    def read(self, path):
        try:
            with self.parent(path) as (fd, leaf):
                file_fd = os.open(leaf, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
                with os.fdopen(file_fd, "rb") as file:
                    info = os.fstat(file.fileno())
                    if not stat.S_ISREG(info.st_mode):
                        raise ValueError(f"Expected a regular file: {path}")
                    if info.st_size > MAX_FILE:
                        raise ValueError(f"File exceeds 32 MiB: {path}")
                    data = file.read(MAX_FILE + 1)
                    if len(data) > MAX_FILE:
                        raise ValueError(f"File exceeds 32 MiB: {path}")
                    return data, info.st_mode & 0o777
        except FileNotFoundError:
            return None, 0

    def fingerprint(self, path):
        data, mode = self.read(path)
        return {"hash": digest(data), "mode": mode} if data is not None else None

    def check_write(self, path):
        *parents, _ = parts(path)
        fd = os.open(self.root, os.O_DIRECTORY | os.O_NOFOLLOW)
        missing = []
        try:
            for i, segment in enumerate(parents):
                try:
                    child = os.open(segment, os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
                except FileNotFoundError:
                    missing = ["/".join(parents[:j + 1]) for j in range(i, len(parents))]
                    break
                os.close(fd)
                fd = child
            if not os.access(".", os.W_OK | os.X_OK, dir_fd=fd, effective_ids=True):
                raise PermissionError(f"Cannot write the parent of {path}")
            return missing
        finally:
            os.close(fd)

    def write(self, path, data, mode=0o600, temporary=None):
        with self.parent(path, create=data is not None) as (fd, leaf):
            if data is None:
                os.unlink(leaf, dir_fd=fd)
            else:
                temp = temporary or ".dot-file-manager-" + uuid.uuid4().hex
                if len(parts(temp)) != 1:
                    raise ValueError("Invalid temporary filename")
                target = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=fd)
                try:
                    with os.fdopen(target, "wb") as file:
                        file.write(data)
                        file.flush()
                        os.fchmod(file.fileno(), mode)
                        os.fsync(file.fileno())
                    os.replace(temp, leaf, src_dir_fd=fd, dst_dir_fd=fd)
                finally:
                    try:
                        os.unlink(temp, dir_fd=fd)
                    except FileNotFoundError:
                        pass
            os.fsync(fd)

    def unlink_if_present(self, path):
        try:
            with self.parent(path) as (fd, leaf):
                os.unlink(leaf, dir_fd=fd)
                os.fsync(fd)
        except FileNotFoundError:
            pass

    def remove_empty(self, path):
        try:
            with self.parent(path) as (fd, leaf):
                os.rmdir(leaf, dir_fd=fd)
                os.fsync(fd)
        except OSError as error:
            if error.errno not in (errno.ENOENT, errno.ENOTEMPTY):
                raise

    def entries(self, path=""):
        with self.parent((path + "/" if path else "") + "_") as (fd, _):
            with os.scandir(fd) as items:
                return sorted((item.name, item.is_dir(follow_symlinks=False),
                               item.is_file(follow_symlinks=False)) for item in items)

    def walk(self, path="", descend=lambda _: True, include_special=False):
        for name, directory, regular in self.entries(path):
            current = f"{path}/{name}" if path else name
            if not descend(current):
                continue
            if directory:
                yield from self.walk(current, descend, include_special)
            elif regular or include_special:
                yield current

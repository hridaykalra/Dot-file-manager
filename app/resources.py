"""Lightweight file size and desktop memory samples for Home."""
import os
from pathlib import Path

from files import MAX_FILE, Tree


DESKTOP_SERVICES = {
    "hyprland", "quickshell", "qs", "waybar", "hypridle", "hyprpaper",
    "mako", "sway", "swaync", "swww-daemon",
}
SESSION_KEYS = ("HYPRLAND_INSTANCE_SIGNATURE", "WAYLAND_DISPLAY", "XDG_SESSION_ID", "DISPLAY")


def mapped_storage(profile, candidates, disabled, object_root):
    source, objects = Tree(profile["folder"]), Tree(object_root)
    total = 0
    for path, candidate in candidates.items():
        if candidate["reason"] or path in disabled:
            continue
        if "edit" in candidate:
            size = objects.file_size(candidate["edit"]["hash"])
        else:
            size = source.file_size(candidate["source"])
        if size is not None and size <= MAX_FILE:
            total += size
    return total


def same_session(task, session):
    try:
        variables = dict(pair.split(b"=", 1) for pair in (task / "environ").read_bytes().split(b"\0") if b"=" in pair)
    except OSError:
        return False
    for key, value in session:
        if key in variables:
            return variables[key] == value
    return False


def memory_field(path, field):
    try:
        with path.open("rb") as stream:
            for line in stream:
                key, separator, value = line.partition(b":")
                if separator and key == field:
                    return int(value.split()[0]) * 1024
    except (OSError, ValueError, IndexError):
        pass
    return None


def desktop_memory(proc=Path("/proc"), environ=None):
    """Sample desktop services in the current user's session, using one metric throughout."""
    environ = os.environ if environ is None else environ
    session = [(key.encode(), environ[key].encode()) for key in SESSION_KEYS if environ.get(key)]
    if not session:
        return None
    tasks = []
    try:
        for task in proc.iterdir():
            if not task.name.isdecimal():
                continue
            try:
                if task.stat().st_uid != os.getuid():
                    continue
                name = (task / "comm").read_text(errors="replace").strip()
                if name.lower() in DESKTOP_SERVICES and same_session(task, session):
                    tasks.append((task, name))
            except OSError:
                continue
    except OSError:
        return None
    if not tasks:
        return None
    pss = [memory_field(task / "smaps_rollup", b"Pss") for task, _ in tasks]
    if all(size is not None for size in pss):
        return dict(bytes=sum(pss), method="PSS", processes=sorted({name for _, name in tasks}))
    rss = [(name, memory_field(task / "status", b"VmRSS")) for task, name in tasks]
    measured = [(name, size) for name, size in rss if size is not None]
    if not measured:
        return None
    return dict(bytes=sum(size for _, size in measured), method="RSS",
                processes=sorted({name for name, _ in measured}))

"""Atomic catalog and deduplicated, verified backup storage."""
import json
import os
from datetime import datetime
from pathlib import Path
from uuid import uuid4

from files import Tree, digest, parts, sync_dir

AUTOMATIC_BACKUP_LIMIT = 3


def now():
    return datetime.now().astimezone().isoformat(timespec="milliseconds")


def read_json(path, default=None):
    path = Path(path)
    data, _ = Tree(path.parent).read(path.name)
    return default if data is None else json.loads(data)


def write_json(path, value):
    path = Path(path)
    Tree(path.parent).write(path.name, json.dumps(value, ensure_ascii=True, indent=2).encode())


class Storage:
    def __init__(self, root, legacy):
        self.root = Path(root)
        self.legacy = tuple(dict.fromkeys(Path(p) for p in legacy if Path(p) != self.root))
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        for name in ("profiles", "backups", "objects"):
            path = self.root / name
            path.mkdir(mode=0o700, exist_ok=True)
            if path.is_symlink():
                raise ValueError(f"Storage directory is a symlink: {path}")
        self.catalog = self.root / "catalog.json"
        self.journal = self.root / "transaction.json"

    def state(self):
        state = read_json(self.catalog)
        if not self.catalog.exists():
            state = {}
            for root in self.legacy:
                legacy = read_json(root / "state.json", {})
                if legacy.get("last_profile"):
                    state["active"] = legacy["last_profile"]
                    break
        return dict(settings={}, activity=[], hidden=[], overrides={}, disabled={}, tracked={}, owners={}, originals={},
                    file_edits={}, plugin_placements={}) | state

    def commit(self, state, message):
        state["activity"] = [{"message": message, "created": now()}, *state["activity"]][:40]
        write_json(self.catalog, state)

    def put(self, data, mode):
        if data is None:
            return None
        key = digest(data)
        bucket = Tree(self.root / "objects")
        existing, _ = bucket.read(key)
        if existing is None:
            bucket.write(key, data)
        elif existing != data:
            raise ValueError(f"Corrupt backup object: {key}")
        return {"hash": key, "mode": mode}

    def blob(self, record):
        if record is None:
            return None, 0
        key = record["hash"]
        if len(key) != 64 or any(c not in "0123456789abcdef" for c in key):
            raise ValueError("Invalid backup checksum")
        data, _ = Tree(self.root / "objects").read(key)
        if data is None or digest(data) != key:
            raise ValueError(f"Backup object failed verification: {key}")
        mode = record["mode"]
        if not isinstance(mode, int) or not 0 <= mode <= 0o777:
            raise ValueError(f"Invalid mode for backup object: {key}")
        return data, mode

    def snapshot(self, label, entries, active=None, tracked=None, owners=None, automatic=False, theme=None, originals=None):
        sid = uuid4().hex[:12]
        meta = dict(id=sid, name=label, created=now(), entries=entries, active=active,
                    tracked=tracked, owners=owners, automatic=automatic, legacy=False)
        if automatic:
            meta["rolling"] = True
        if theme:
            meta["theme"] = theme
        if originals is not None:
            meta["originals"] = originals
        write_json(self.root / "backups" / (sid + ".json"), meta)
        return meta

    def backup(self, sid):
        if len(parts(sid)) != 1:
            raise ValueError("Invalid backup ID")
        meta = read_json(self.root / "backups" / (sid + ".json"))
        if meta is not None:
            return meta
        for root in self.legacy:
            folder = root / "snapshots" / sid
            manifest = read_json(folder / "snapshot.json")
            if manifest is not None:
                return self.legacy_backup(sid, folder, manifest)
        raise ValueError("Backup could not be found")

    def legacy_backup(self, sid, folder, manifest):
        from profiles import ROOTS, directory_scope, protection

        entries = {}
        tree = Tree(folder)
        for item in manifest["entries"]:
            dst = item["destination"]
            parts(dst)
            if not item["existed"]:
                # Older snapshots did not distinguish a missing directory from a file.
                continue
            source = item["backup"]
            if not directory_scope(dst) and protection(dst, {}):
                continue
            kind = tree.kind(source)
            if kind == "directory":
                def descend(child):
                    target = dst + child[len(source):]
                    if dst == ".config" and target.split("/")[1] not in ROOTS:
                        return False
                    return not protection(target, {})
                for child in tree.walk(source, descend):
                    entries[dst + child[len(source):]] = {"source": child}
            elif kind == "file":
                entries[dst] = {"source": source}
        return dict(id=sid, name=manifest.get("label", sid), created=manifest.get("created", ""),
                    entries=entries, legacy=True, folder=str(folder))

    def summaries(self):
        summaries = []
        for path in (self.root / "backups").glob("*.json"):
            meta = read_json(path)
            summaries.append({k: v for k, v in meta.items() if k not in ("entries", "tracked", "owners", "originals", "rolling")} |
                             {"count": len(meta["entries"])})
        for root in self.legacy:
            for path in (root / "snapshots").glob("*/snapshot.json"):
                meta = read_json(path)
                summaries.append(dict(id=path.parent.name, name=meta.get("label", path.parent.name),
                                      created=meta.get("created", ""), count=len(meta["entries"]), legacy=True))
        return sorted(summaries, key=lambda item: item["created"], reverse=True)

    def record_automatic_backup(self, state, sid):
        history = state.get("automatic_history")
        directory = self.root / "backups"
        if history is None:
            # Import the old recovery points once. New snapshots join the history only at commit.
            previous = []
            for path in directory.glob("*.json"):
                meta = read_json(path)
                if meta.get("automatic") and not meta.get("rolling"):
                    created = datetime.fromisoformat(meta["created"]).timestamp()
                    previous.append((created, path.stat().st_mtime_ns, path.stem))
            history = [key for _, _, key in sorted(previous, reverse=True)]
        if not isinstance(history, list) or any(len(parts(key)) != 1 for key in history):
            raise ValueError("Invalid automatic backup history")
        available = [key for key in history if (directory / (key + ".json")).is_file()]
        state["automatic_history"] = [sid, *available[:AUTOMATIC_BACKUP_LIMIT - 1]]

    def prune_automatic_backups(self):
        history = self.state().get("automatic_history")
        if history is None:
            return
        if self.journal.exists():
            raise ValueError("A file transaction still needs its recovery backup")
        backups = {path: read_json(path) for path in (self.root / "backups").glob("*.json")}
        keep = set(history)
        expired = {path for path, meta in backups.items() if meta.get("automatic") and path.stem not in keep}
        self.remove_native_backups(backups, expired)

    def delete_backup(self, sid):
        meta = self.backup(sid)
        if meta["legacy"]:
            raise ValueError("Legacy backups are kept in their original location")
        directory = self.root / "backups"
        backups = {path: read_json(path) for path in directory.glob("*.json")}
        self.remove_native_backups(backups, {directory / (sid + ".json")})

    def remove_native_backups(self, backups, expired):
        if not expired:
            return
        if self.journal.exists():
            raise ValueError("A file transaction still needs its recovery backup")
        used = set()
        state = self.state()
        used.update(record["hash"] for record in state["originals"].values() if record)
        for edits in state["file_edits"].values():
            used.update(edit["object"]["hash"] for edit in edits.values())
        for path, meta in backups.items():
            if path not in expired:
                used.update(record["hash"] for record in meta["entries"].values() if record)
                used.update(record["hash"] for record in meta.get("originals", {}).values() if record)
        for path in expired:
            path.unlink()
        # Persist manifest removal before reclaiming content shared by backup or profile records.
        sync_dir(self.root / "backups")
        for path in (self.root / "objects").iterdir():
            if path.name not in used and len(path.name) == 64 and all(c in "0123456789abcdef" for c in path.name):
                path.unlink()
        sync_dir(self.root / "objects")

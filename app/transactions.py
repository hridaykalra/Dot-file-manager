"""Recoverable file transactions, with a durable undo record before every write."""
from files import Tree, sync_dir
from profiles import protection
from storage import read_json, write_json


class Transactions:
    def __init__(self, storage, home):
        self.storage = storage
        self.live = Tree(home)

    @staticmethod
    def temporary(journal, ordinal):
        return f".dot-file-manager-{journal['id']}-{ordinal}"

    def recover(self):
        journal = read_json(self.storage.journal)
        if journal is None:
            return
        for ordinal, path in enumerate(journal["started"]):
            parent = path.rsplit("/", 1)[0]
            temporary = self.temporary(journal, ordinal)
            if not protection(path, {}):
                self.live.unlink_if_present(parent + "/" + temporary)
                self.live.unlink_if_present(parent + "/" + temporary + "-undo")
        committed = self.storage.state().get("committed") == journal["id"]
        if not committed:
            snapshot = self.storage.backup(journal["id"])
            problems = []
            for ordinal in reversed(range(len(journal["started"]))):
                path = journal["started"][ordinal]
                try:
                    if protection(path, {}):
                        raise ValueError("Protected destination")
                    current = self.live.fingerprint(path)
                    before = snapshot["entries"][path]
                    if current == before:
                        continue
                    if current != journal["after"][path]:
                        raise ValueError("File changed outside the transaction")
                    self.live.write(path, *self.storage.blob(before), self.temporary(journal, ordinal) + "-undo")
                    if self.live.fingerprint(path) != before:
                        raise ValueError("Rollback verification failed")
                except (OSError, ValueError) as error:
                    problems.append(f"{path}: {error}")
            if problems:
                raise ValueError("Recovery requires attention. Backup " + journal["id"] +
                                 " remains available.\n" + "\n".join(problems))
            for path in sorted(journal["directories"], key=lambda path: path.count("/"), reverse=True):
                self.live.remove_empty(path)
        self.clear()
        if committed:
            self.prune_after_commit()

    def clear(self):
        self.storage.journal.unlink(missing_ok=True)
        sync_dir(self.storage.root)

    def prune_after_commit(self):
        try:
            self.storage.prune_automatic_backups()
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
            return f"Older automatic backups could not be removed: {error}"
        return ""

    def apply(self, state, writes, active, tracked, owners, label, message):
        """Each entry contains the reviewed fingerprint and a frozen desired object."""
        if not writes:
            raise ValueError("Select at least one file to change")
        before = {}
        after = {}
        directories = set()
        for path, (expected, desired) in writes.items():
            reason = protection(path, state["settings"])
            if reason:
                raise ValueError(f"{path}: {reason}")
            directories.update(self.live.check_write(path))
            current = self.storage.put(*self.live.read(path))
            if current != expected:
                raise ValueError(f"File changed after preview: {path}. Review the plan again.")
            self.storage.blob(desired)
            before[path] = current
            after[path] = desired
        snapshot = self.storage.snapshot(label, before, state.get("active"), state["tracked"],
                                         state["owners"], automatic=True)
        self.storage.record_automatic_backup(state, snapshot["id"])
        journal = dict(id=snapshot["id"], after=after, started=[], directories=sorted(directories))
        write_json(self.storage.journal, journal)
        try:
            for ordinal, path in enumerate(writes):
                if self.live.fingerprint(path) != before[path]:
                    raise ValueError(f"File changed while switching: {path}")
                data, mode = self.storage.blob(after[path])
                journal["started"].append(path)
                write_json(self.storage.journal, journal)
                self.live.write(path, data, mode, self.temporary(journal, ordinal))
                if self.live.fingerprint(path) != after[path]:
                    raise ValueError(f"Write verification failed: {path}")
            for path, expected in after.items():
                if self.live.fingerprint(path) != expected:
                    raise ValueError(f"File changed before commit: {path}")
            state.update(committed=snapshot["id"], active=active, tracked=tracked, owners=owners)
            self.storage.commit(state, message)
        except Exception:
            self.recover()
            raise
        self.clear()
        return self.prune_after_commit()

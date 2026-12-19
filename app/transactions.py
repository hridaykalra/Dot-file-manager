"""Recoverable file transactions, with a durable undo record before every write."""
from fnmatch import fnmatchcase
import subprocess

from desktop import THEMES, THEME_ID
from files import Tree, sync_dir
from profiles import protection, inside
from storage import read_json, write_json


def destination_issue(path, settings, theme=None):
    slug = theme.get("slug", "") if theme else ""
    if (THEME_ID.fullmatch(slug) and path.startswith(f"{THEMES}/{slug}/")
            and not protection(path.replace(f"{THEMES}/{slug}", ".config/omarchy", 1), {})):
        if any(inside(path, rule) or fnmatchcase(path, rule) for rule in settings.get("exclusions", [])):
            return "Excluded by your protection rules"
        return ""
    return protection(path, settings)


class Transactions:
    def __init__(self, storage, home, desktop=None):
        self.storage = storage
        self.live = Tree(home)
        self.desktop = desktop

    @staticmethod
    def temporary(journal, ordinal):
        return f".dot-file-manager-{journal['id']}-{ordinal}"

    def recover(self):
        journal = read_json(self.storage.journal)
        if journal is None:
            return
        theme = journal.get("theme")
        desktop_started = journal.get("desktop_started", False)
        for ordinal, path in enumerate(journal["started"]):
            parent = path.rsplit("/", 1)[0]
            temporary = self.temporary(journal, ordinal)
            if not destination_issue(path, {}, theme):
                self.live.unlink_if_present(parent + "/" + temporary)
                self.live.unlink_if_present(parent + "/" + temporary + "-undo")
        committed = self.storage.state().get("committed") == journal["id"]
        if not committed:
            snapshot = self.storage.backup(journal["id"])
            problems = []
            for ordinal in reversed(range(len(journal["started"]))):
                path = journal["started"][ordinal]
                try:
                    if destination_issue(path, {}, theme):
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
            if self.desktop and desktop_started:
                try:
                    if theme and self.desktop.current_theme() in {theme["before"], theme["after"], ""}:
                        if not theme.get("barOnly"):
                            self.desktop.activate_theme(theme["before"])
                    elif not theme:
                        self.desktop.reload(journal["started"], verify=False)
                except (OSError, ValueError, subprocess.SubprocessError) as error:
                    raise ValueError(f"Backup {journal['id']} restored the files, but desktop recovery failed. {error}") from error
        elif theme:
            self.clean_theme(theme)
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

    def clean_theme(self, theme):
        slug = theme["slug"]
        if THEME_ID.fullmatch(slug):
            root = f"{THEMES}/{slug}"
            try:
                self.live.remove_empty(root + "/backgrounds")
                self.live.remove_empty(root)
            except OSError as error:
                return f"Could not clean up empty theme folders: {error}"
        return ""

    def apply(self, state, writes, active, tracked, owners, label, message, theme=None, originals=None):
        """Each entry contains the reviewed fingerprint and a frozen desired object."""
        if not writes and not theme:
            raise ValueError("Select at least one file to change")
        before = {}
        after = {}
        directories = set()
        for path, (expected, desired) in writes.items():
            reason = destination_issue(path, state["settings"], theme)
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
                                         state["owners"], automatic=True, theme=theme, originals=state["originals"])
        self.storage.record_automatic_backup(state, snapshot["id"])
        journal = dict(id=snapshot["id"], after=after, started=[], directories=sorted(directories), theme=theme)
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
            warning = ""
            if self.desktop:
                if theme and self.desktop.current_theme() != theme["before"]:
                    raise ValueError("Omarchy's current theme changed. Open a fresh preview.")
                journal["desktop_started"] = True
                write_json(self.storage.journal, journal)
                if theme:
                    warning = "" if theme.get("barOnly") else self.desktop.activate_theme(theme["after"])
                else:
                    warning = self.desktop.reload(writes)
            for path, expected in after.items():
                if self.live.fingerprint(path) != expected:
                    raise ValueError(f"File changed before commit: {path}")
            state.update(committed=snapshot["id"], active=active, tracked=tracked, owners=owners)
            if originals is not None:
                state["originals"] = originals
            if ".config/omarchy/shell.json" in writes:
                state["native_bar_overlay"] = theme.get("barTo") if theme else None
            self.storage.commit(state, message)
        except Exception:
            self.recover()
            raise
        cleanup = self.clean_theme(theme) if theme else ""
        self.clear()
        return " · ".join(filter(None, (warning, cleanup, self.prune_after_commit())))

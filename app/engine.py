"""JSON command interface used by the Qt desktop and isolated tests."""
import difflib
import fcntl
import html
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
import tomllib
from uuid import uuid4

from dependencies import declared, profile_mappings, project_mappings
from desktop import Desktop, STANDALONE, THEMES, classify, omarchy_entrypoint, palette, theme_files, theme_slug
from files import Tree, digest, parts
from plugins import (BUILTIN_ROOT, PLUGIN_ROOT, SHELL_PATH, ShellComponents, bundled_manifests,
                     installed_manifests)
from profiles import (Profiles, PROTECTED, allowed, category, complete_layout, directory_scope, discover,
                      mappings, protection, scoped_live_files)
from resources import desktop_memory, mapped_storage
from storage import Storage
from transactions import Transactions, destination_issue

EDIT_LIMIT = 1024 * 1024
UNEDITABLE_TEXT = re.compile(r"[\x00-\x08\x0b-\x1f\x7f\u2028\u2029]")


def legacy_roots(data):
    if "DOT_MANAGER_LEGACY" in os.environ:
        return [Path(path) for path in os.environ["DOT_MANAGER_LEGACY"].split(os.pathsep) if path]
    return [data.parent / "omarchy-dotfiles-manager", Path.home() / ".local/share/omarchy-dotfiles-manager",
            Path(__file__).resolve().parent.parent, Path.home() / "Projects/Dot file manager"]


def file_count(count):
    return f"{count} {'file' if count == 1 else 'files'}"


def fdiff(left, right):
    def decode(data):
        if data is None:
            return []
        if b"\0" in data[:150000]:
            return ["Binary file"]
        text = data[:150000].decode("utf-8", errors="replace").splitlines(keepends=True)
        if len(data) > 150000 or len(text) > 3000:
            return text[:3000] + ["… Preview truncated"]
        return text
    a, b = decode(left), decode(right)
    sides = [[], []]
    for tag, ac, ae, bc, be in difflib.SequenceMatcher(None, a, b).get_opcodes():
        for offset in range(max(ae - ac, be - bc)):
            for index, (lines, start, end) in enumerate(((a, ac, ae), (b, bc, be))):
                line = start + offset
                color = "#bbc6d8" if tag == "equal" else ("#ff9db0" if index == 0 else "#80e2ba")
                if line >= end:
                    sides[index].append('<span style="color:#647087">·</span>')
                    continue
                shown = html.escape(lines[line].rstrip("\n")).replace(" ", "&nbsp;").replace("\t", "&nbsp;" * 4)
                sides[index].append(f'<span style="color:#647087">{line + 1:4d}</span>  '
                                    f'<span style="color:{color}">{shown}</span>')
    return dict(left="<pre>" + "\n".join(sides[0]) + "</pre>", right="<pre>" + "\n".join(sides[1]) + "</pre>")


class Engine:
    def __init__(self, storage, home):
        self.store = storage
        self.profiles = Profiles(storage)
        self.desktop = Desktop(home)
        self.transaction = Transactions(storage, home, self.desktop)
        self.live = self.transaction.live

    def profile(self, pid):
        profile = self.profiles.all(self.state).get(pid)
        if not profile:
            raise ValueError("Profile could not be found")
        if profile["kind"] == "invalid":
            raise ValueError(profile["caution"])
        return profile

    def index(self):
        profiles = self.profiles.all(self.state)
        rows = []
        active_id = self.state.get("active")
        for item in profiles.values():
            caution = item["caution"]
            count, ready, installed, theme_active = 0, False, False, False
            content = ""
            if item["kind"] != "invalid":
                try:
                    content, detail = self.content(item)
                    if content == "omarchy-theme":
                        plan = self.plan("switch", item["id"], profile=item, content=(content, detail))
                        count = sum(row["status"] not in {"Blocked", "Protected"} for row in plan["files"])
                        caution = plan["issue"] or plan["notice"]
                        ready = not plan["issue"]
                        slug = plan["theme"]["slug"]
                        installed = self.live.kind(f"{THEMES}/{slug}/colors.toml") == "file"
                        theme_active = installed and self.desktop.current_theme() == slug
                    else:
                        candidates, caution = self.switch_candidates(item, content, detail, complete=True)
                        first_problem = ""
                        for path, info in candidates.items():
                            if info["reason"]:
                                first_problem = first_problem or info["reason"]
                                continue
                            try:
                                if self.live.kind(path) not in {"file", "missing"}:
                                    raise ValueError(f"{path} needs a regular destination. Review the mapping.")
                                self.live.check_write(path)
                                count += 1
                            except (OSError, ValueError) as error:
                                first_problem = first_problem or str(error)
                        ready = count > 0
                        if not ready:
                            caution = caution or first_problem or "No configuration files are mapped. Add a mapping or import a folder containing supported configuration."
                except (OSError, ValueError, TypeError, KeyError) as error:
                    caution = str(error)
            rows.append({k: v for k, v in item.items() if k in (
                "id", "name", "kind", "description", "created", "source", "version", "legacy"
            )} | dict(count=count, caution=caution, ready=ready, content=content, installed=installed,
                      active=theme_active if content == "omarchy-theme" else item["id"] == active_id,
                      default=item["id"] == self.state["settings"].get("default")))
        rows.sort(key=lambda row: (row["kind"] != "stock", row["name"].casefold(), row["id"]))
        hidden = self.profiles.all(self.state | {"hidden": []}) if self.state["hidden"] else {}
        removed = [dict(id=pid, name=hidden[pid]["name"]) for pid in self.state["hidden"] if pid in hidden]
        return dict(profiles=rows, active=active_id, backups=self.store.summaries(), protected=PROTECTED, removed=removed,
                    settings=self.state["settings"], activity=self.state["activity"],
                    tracked=len(self.state["tracked"]))

    def disabled(self, profile):
        return self.state["disabled"].get(profile["id"], profile.get("disabled", []))

    def recover_originals(self):
        """Reuse a pre-switch copy from retained backups for profiles applied by older builds."""
        originals = self.state["originals"]
        if not (self.state["tracked"].keys() - originals.keys()):
            return
        for backup_id in reversed(self.state.get("automatic_history", [])):
            if not (self.store.root / "backups" / f"{backup_id}.json").is_file():
                continue
            backup = self.store.backup(backup_id)
            for path in self.state["tracked"].keys() & backup["entries"].keys():
                if path not in (backup.get("tracked") or {}):
                    originals.setdefault(path, backup["entries"][path])

    def content(self, profile):
        tree = Tree(profile["folder"])
        rules = profile_mappings(tree)
        if rules is None:
            rules = profile["mappings"] or discover(tree)
        return classify(tree, rules, profile["source"])

    def complete_profile(self, profile):
        if (profile["kind"] == "stock" or not profile.get("autoMapped", True)
                or "mappings" in self.state["overrides"].get(profile["id"], {})):
            return profile
        tree = Tree(profile["folder"])
        declared_rules = profile_mappings(tree)
        if declared_rules is not None:
            return profile | {"mappings": declared_rules}
        rules = profile["mappings"] or discover(tree)
        _, project = self.content(profile)
        return profile | {"mappings": project_mappings(tree, complete_layout(tree, rules), project)}

    def switch_candidates(self, profile, content, detail, complete=False):
        if complete:
            profile = self.complete_profile(profile)
        candidates = mappings(profile, self.state["settings"])
        disabled = set(self.disabled(profile))
        issue = ""
        if content == "theme-collection":
            issue = "Several themes were found. Import the folder containing the colors.toml you want to apply."
        if content == "desktop-shell" and not complete:
            label = detail or "This desktop shell"
            issue = (f"{label} requires its own shell, startup files and dependencies. "
                     "Standalone btop and fastfetch settings can be applied here. "
                     "Use the project's documented setup in a separate Hyprland session for the full desktop.")
        is_omarchy = self.desktop.omarchy and (not self.desktop.isolated or bool(self.desktop.current_theme()))
        entrypoints = {".config/hypr/hyprland.lua", ".config/hypr/hyprland.conf"}
        entry_files = entrypoints.intersection(candidates)
        foreign_hypr = is_omarchy and content == "hyprland" and profile["kind"] != "stock"
        # A complete foreign compositor config can replace Omarchy's bindings, startup and shell.
        foreign_entry = is_omarchy and profile["kind"] != "stock" and any(
            not candidates[path]["reason"] and not omarchy_entrypoint(
                self.profiles.read_file(profile, candidates[path])[0] or b"") for path in entry_files)
        if foreign_entry and complete:
            issue = "Switching will replace Omarchy's active Hyprland configuration. The manager will back up the files and validate the replacement."
        elif foreign_entry and not issue:
            issue = ("This Hyprland setup replaces Omarchy's compositor configuration. "
                     "Apply standalone app settings here, or port the desktop settings to Omarchy's user overrides.")
        for path, item in candidates.items():
            if path in disabled:
                item["reason"] = item["reason"] or "Excluded from this profile"
            if not complete and (content in {"desktop-shell", "theme-collection"} or foreign_entry):
                if not path.startswith(STANDALONE):
                    item["reason"] = item["reason"] or issue
            elif not complete and foreign_hypr and path.startswith(".config/hypr/"):
                item["reason"] = item["reason"] or (
                    "This Hyprland fragment needs to be ported to Omarchy's user configuration. "
                    "Review its settings before adding them to your Omarchy overrides.")
            if item["reason"]:
                continue
            if path in entry_files and profile["kind"] != "stock":
                other_format = next(iter(entrypoints - {path}))
                if (self.live.kind(path) != "file" and other_format not in entry_files and
                        (is_omarchy or self.live.kind(other_format) == "file")):
                    item["reason"] = "This entry point uses a different format than the installed Hyprland configuration."
                    continue
            if not complete and path.startswith(".config/hypr/") and path.endswith(".conf"):
                data, _ = self.profiles.read_file(profile, item)
                missing = self.desktop.hypr_dependencies(data or b"")
                if missing:
                    item["reason"] = "Install the Hyprland configuration's missing commands: " + ", ".join(missing)
        return candidates, issue

    def dependencies(self, profile, project, candidates):
        eligible = {path: item for path, item in candidates.items() if not item["reason"] and "baseline" not in item}
        packages, commands = declared(profile, project, eligible)
        for path, item in eligible.items():
            if path.startswith(".config/hypr/") and (path.endswith(".conf") or
                    path.rsplit("/", 1)[-1] in {"autostart.lua", "execs.lua"}):
                data, _ = self.profiles.read_file(profile, item)
                commands.update(self.desktop.hypr_dependencies(data or b""))
        bundled = {path.removeprefix(".local/bin/") for path, item in eligible.items()
                   if path.startswith(".local/bin/") and self.profiles.read_file(profile, item)[1] & 0o100}
        # An executable and its Arch package usually share a name. Only offer a package that
        # exists in a configured repository, or was explicitly declared by the project.
        pacman = self.desktop.which("pacman")
        if commands and pacman:
            available = set(self.desktop.run([pacman, "-Slq"], 10)[0].splitlines())
            packages.update((commands - bundled) & available)
        return self.desktop.dependency_plan(packages, commands, bundled)

    def theme_plan(self, profile, root):
        tree = Tree(profile["folder"])
        slug = theme_slug(profile["original_name"], profile["id"])
        current = self.desktop.current_theme()
        issue = self.desktop.theme_issue(current)
        files = theme_files(tree, root)
        try:
            palette(tree, files["colors.toml"])
        except (OSError, ValueError, KeyError) as error:
            issue = str(error)
        scope = f"{THEMES}/{slug}"
        if self.live.kind(scope) == "directory":
            unexpected = next((p for p in self.live.walk(scope, include_special=True)
                               if p[len(scope) + 1:] not in files), None)
            if unexpected:
                issue = f"Move the extra file {unexpected} out of the managed theme folder and review the theme again."
        candidates = {f"{scope}/{path}": dict(source=source, category="Omarchy theme", reason="")
                      for path, source in files.items()}
        if "shell.toml" in files and not protection(SHELL_PATH, self.state["settings"]):
            shell_theme, _ = tree.read(files["shell.toml"])
            if isinstance(tomllib.loads(shell_theme.decode("utf-8")).get("bar"), dict):
                replacement = self.theme_bar()
                if replacement:
                    candidates[SHELL_PATH] = dict(bar_data=replacement, category="Omarchy bar", reason="")
        return candidates, dict(slug=slug, before=current, after=slug), issue

    def theme_bar(self):
        """Use the stock renderer/layout for a theme that supplies native bar styling."""
        if not self.desktop.root or self.live.kind(SHELL_PATH) != "file":
            return None
        original, mode = self.live.read(SHELL_PATH)
        config = json.loads(original)
        if config.get("bar", {}).get("id", "omarchy.bar") == "omarchy.bar":
            return None
        defaults = self.desktop.root / "config/omarchy/shell.json"
        if not defaults.is_file():
            return None
        bar = json.loads(defaults.read_bytes())["bar"]
        config["bar"] = bar
        visible = {entry["id"] for section in bar["layout"].values() for entry in section}
        if isinstance(config.get("disabledPlugins"), list):
            config["disabledPlugins"] = [item for item in config["disabledPlugins"]
                                         if not isinstance(item, str) or item not in visible]
        return (json.dumps(config, indent=2, ensure_ascii=False) + "\n").encode(), mode

    def plugin_context(self, pid):
        profile = self.profile(pid)
        candidates = mappings(profile, self.state["settings"])
        candidate = candidates.get(SHELL_PATH)
        disabled = set(self.disabled(profile))
        if not candidate or candidate["reason"] or SHELL_PATH in disabled:
            return None
        live = (self.state.get("active") == pid and self.state["owners"].get(SHELL_PATH) == pid
                and self.live.kind(SHELL_PATH) == "file"
                and (not self.state.get("native_bar_overlay") or
                     self.live.fingerprint(SHELL_PATH) != self.state["native_bar_overlay"]))
        data = self.current(SHELL_PATH) if live else self.profiles.read_file(profile, candidate)
        if data[0] is None:
            return None
        if len(data[0]) > EDIT_LIMIT:
            raise ValueError("The plugin controls support shell.json files up to 1 MiB")
        original = Tree(profile["folder"])
        size = original.file_size(candidate["source"])
        if size is None or size > EDIT_LIMIT:
            raise ValueError("The original profile shell.json is unavailable or too large")
        baseline, _ = original.read(candidate["source"])
        bundled = bundled_manifests(self.profiles, profile, candidates, disabled)
        catalog = installed_manifests(BUILTIN_ROOT, builtin=True)
        catalog.update(installed_manifests(self.live.root, PLUGIN_ROOT))
        catalog.update(bundled)
        stored = self.state["plugin_placements"].get(pid, {})
        if stored.get("source") != candidate["source"]:
            stored = {}
        default_bar = ShellComponents(baseline, catalog, bundled, {}).bar_id()
        model = ShellComponents(data[0], catalog, bundled, stored.get("widgets", {}),
                                default_bar, stored.get("previous_bar", ""))
        return model, candidate["source"], live, data, baseline

    def plugin_action(self, action, args):
        pid = args["id"]
        context = self.plugin_context(pid)
        if not context:
            reason = "This profile needs an enabled mapping for .config/omarchy/shell.json"
            if action == "plugin-list":
                return dict(id=pid, rows=[], reason=reason, live=False)
            raise ValueError(reason)
        model, source, live, current, baseline = context
        if action == "plugin-list":
            return dict(id=pid, rows=model.display_rows(), reason="", live=live)
        category = args.get("category")
        if category is not None:
            candidate, related = model.reset(baseline, category)
            if (model.config, model.parked, model.previous_bar) == (
                    candidate.config, candidate.parked, candidate.previous_bar):
                label = "plugins" if category == "plugin" else "widgets"
                return dict(id=pid, message=f"The profile’s {label} already match their defaults")
            plan = dict(category=category, related=related, target=digest(candidate.serialize()))
            token = model.token(plan, pid, source)
            message = f"Restored {'plugin' if category == 'plugin' else 'widget'} defaults"
        else:
            plan = model.plan(args["key"], args["enabled"])
            plan["name"] = model.rows[plan["key"]]["name"]
            token = model.token(plan, pid, source)
            verb = "Enabled" if plan["enabled"] else "Disabled"
            message = f"{verb} {plan['name']}"
        if action == "plugin-plan":
            return dict(plan, id=pid, token=token)
        if args["token"] != token:
            raise ValueError("The plugin configuration changed. Refresh the list and try again.")
        if category is None:
            model.apply(plan)
            candidate = model.rebuild()
        updated, parked = candidate.serialize(), candidate.parked
        rows = candidate.display_rows()
        desired = self.store.put(updated, current[1])
        self.state["file_edits"].setdefault(pid, {})[SHELL_PATH] = dict(source=source, object=desired)
        self.state["plugin_placements"][pid] = dict(source=source, widgets=parked, previous_bar=candidate.previous_bar)
        if live:
            tracked = self.state["tracked"] | {SHELL_PATH: desired}
            warning = self.transaction.apply(self.state, {SHELL_PATH: (self.record(current), desired)},
                                             pid, tracked, self.state["owners"],
                                             f"Before changing plugins · {self.profile(pid)['name']}", message)
            if warning:
                message += f" · {warning}"
        else:
            self.store.commit(self.state, message)
        return dict(id=pid, rows=rows, live=live, message=message, refresh=True)

    def home_usage(self):
        active = self.state.get("active") or ""
        size = None
        if active:
            try:
                profile = self.profile(active)
                candidates = mappings(profile, self.state["settings"])
                size = mapped_storage(profile, candidates, self.disabled(profile), self.store.root / "objects")
            except (OSError, ValueError, TypeError, KeyError):
                pass
        files = self.config(None) if self.state["tracked"] else []
        return dict(id=active, storage=size, memory=desktop_memory(), files=files)

    def current(self, path):
        if not allowed(path):
            raise ValueError("Path is outside supported configuration locations")
        return self.live.read(path)

    def config(self, pid):
        if pid:
            profile = self.profile(pid)
            content, detail = self.content(profile)
            if content == "omarchy-theme":
                plan = self.plan("switch", pid, profile=profile, content=(content, detail))
                return [dict(path=row["path"], category=row["category"], source="",
                             status=("Unavailable" if row["status"] == "Blocked" else
                                     "Missing" if row["status"] == "Create" else
                                     "Present" if row["before"] else row["status"]),
                             reason=row["reason"], owner=profile["name"], included=True,
                             editable=False, managed=True) for row in plan["files"]]
            candidates = mappings(profile, self.state["settings"])
            disabled = self.disabled(profile)
            for path in scoped_live_files(self.live, profile["mappings"]):
                candidates.setdefault(path, dict(source="", reason=protection(path, self.state["settings"]),
                                                 category=category(path)))
        else:
            rules = discover(self.live, live=True)
            candidates = mappings(dict(folder=str(self.live.root), mappings=rules), self.state["settings"])
            disabled = []
        # Previously applied paths remain visible even if the new profile does not manage them.
        for path in self.state["tracked"]:
            candidates.setdefault(path, dict(source="", reason=protection(path, self.state["settings"]),
                                             category=category(path)))
        rows = []
        active = self.state.get("active")
        profiles = self.profiles.all(self.state)
        for path, item in sorted(candidates.items()):
            reason = item["reason"]
            baseline = self.state["tracked"].get(path)
            try:
                current = self.live.fingerprint(path)
                status = "Local edits" if baseline and baseline != current else ("Present" if current else "Missing")
            except (OSError, ValueError) as error:
                status = "Unavailable"
                reason = reason or str(error)
            owner = profiles.get(self.state["owners"].get(path, active), {}).get("name", "") if baseline else ""
            if pid and item["source"]:
                owner = profile["name"]
            editable = (bool(item["source"] and not item["reason"] and profile["kind"] != "stock") if pid
                        else bool(not reason and status in {"Present", "Local edits"} and current))
            rows.append(item | dict(path=path, status=status, reason=reason, owner=owner,
                                    managed=bool(item["source"] and pid and path not in disabled and not reason
                                                 or baseline and not reason and path not in disabled),
                                    included=path not in disabled, editable=editable))
        return rows

    def source_data(self, profile, path, comparing=False, complete=False):
        content, detail = self.content(profile)
        if content == "omarchy-theme":
            if path == SHELL_PATH and not comparing:
                return self.theme_plan(profile, detail)[0].get(path, {}).get("bar_data") or (None, 0)
            scope = "theme/" if comparing else f"{THEMES}/{theme_slug(profile['original_name'], profile['id'])}/"
            tree = Tree(profile["folder"])
            source = theme_files(tree, detail).get(path.removeprefix(scope)) if path.startswith(scope) else None
            return tree.read(source) if source else (None, 0)
        effective = self.complete_profile(profile) if complete else profile
        candidate = mappings(effective, self.state["settings"]).get(path)
        if not candidate:
            if complete and path in self.state["tracked"] and path in self.state["originals"]:
                return self.store.blob(self.state["originals"][path])
            return None, 0
        return self.profiles.read_file(profile, candidate)

    def edit_file(self, args, save):
        path, pid = args["path"], args.get("id") or ""
        reason = protection(path, self.state["settings"])
        if reason:
            raise ValueError(reason)
        profile = self.profile(pid) if pid else None
        source = path
        if profile:
            if profile["kind"] == "stock":
                raise ValueError("Duplicate the stock profile to edit its files")
            candidate = mappings(profile, self.state["settings"]).get(path)
            if not candidate or candidate["reason"]:
                raise ValueError(candidate["reason"] if candidate else "No profile file is mapped to this path")
            source = candidate["source"]
            data, mode = self.profiles.read_file(profile, candidate)
        else:
            if self.live.kind(path) != "file":
                raise ValueError("Choose an existing regular file")
            self.live.check_write(path)
            data, mode = self.current(path)
        if data is None:
            raise ValueError("File is missing")
        if len(data) > EDIT_LIMIT:
            raise ValueError("The editor supports files up to 1 MiB")
        try:
            original = data.decode("utf-8-sig")
        except UnicodeDecodeError as error:
            raise ValueError("The editor supports UTF-8 text files") from error
        normalized = original.replace("\r\n", "\n")
        crlf = "\r\n" in original
        if UNEDITABLE_TEXT.search(normalized) or (crlf and "\n" in original.replace("\r\n", "")):
            raise ValueError("The file contains unsupported control characters or mixed line endings")
        expected = self.record((data, mode))
        token = digest(json.dumps([pid, path, source, expected], sort_keys=True).encode())
        if not save:
            return dict(id=pid, path=path, text=normalized, token=token, profile=profile["name"] if profile else "")
        if args["token"] != token:
            raise ValueError("The file changed after you opened it. Copy your edits, then reopen the file to review the current contents.")
        text = args["text"]
        if UNEDITABLE_TEXT.search(text):
            raise ValueError("The editor supports UTF-8 text. Remove unsupported control characters before saving.")
        if text == normalized:
            return {"message": "File is already up to date"}
        updated = (text.replace("\n", "\r\n") if crlf else text).encode(
            "utf-8-sig" if data.startswith(b"\xef\xbb\xbf") else "utf-8")
        if len(updated) > EDIT_LIMIT:
            raise ValueError("The editor supports files up to 1 MiB")
        desired = self.store.put(updated, mode)
        message = f"Edited {path.rsplit('/', 1)[-1]}"
        if profile:
            edits = self.state["file_edits"].setdefault(pid, {})
            edits[path] = dict(source=source, object=desired)
            self.store.commit(self.state, f"{message} · {profile['name']}")
        else:
            warning = self.transaction.apply(self.state, {path: (expected, desired)}, self.state.get("active"),
                                             self.state["tracked"], self.state["owners"],
                                             f"Before editing {path}", message)
            if warning:
                message += f" · {warning}"
        return dict(message=message, refresh=True)

    def backup_data(self, backup, path):
        record = backup["entries"][path]
        if backup["legacy"]:
            data, mode = Tree(backup["folder"]).read(record["source"])
            if data is None:
                raise ValueError(f"Legacy backup file is missing: {path}")
            return data, mode
        return self.store.blob(record)

    @staticmethod
    def record(data):
        return dict(hash=digest(data[0]), mode=data[1]) if data[0] is not None else None

    @staticmethod
    def switch_mode(desired, before):
        data, mode = desired
        return data, before["mode"] if before else 0o600 | (mode & 0o100)

    def switch_source(self, pid, mode):
        profile = self.profile(pid)
        if mode == "stock":
            if profile["kind"] != "stock":
                raise ValueError("Only a stock profile has an original stock capture")
            return profile | {"file_edits": {}}
        return profile

    def save_active_edits(self):
        active = self.state.get("active")
        if not active:
            return 0
        owned = [path for path, owner in self.state["owners"].items() if owner == active]
        if not owned:
            return 0
        try:
            profile = self.profile(active)
            candidates = mappings(self.complete_profile(profile), self.state["settings"])
        except (OSError, ValueError):
            # Files from an unavailable profile cannot be attributed to its current mappings.
            return 0
        disabled = set(self.disabled(profile))
        saved = 0
        for path in owned:
            candidate, baseline = candidates.get(path), self.state["tracked"].get(path)
            if not baseline or not candidate or candidate["reason"] or path in disabled:
                continue
            try:
                data, mode = self.current(path)
            except (OSError, ValueError):
                continue
            if data is None:
                continue
            observed = self.record((data, mode))
            if path == SHELL_PATH and observed == self.state.get("native_bar_overlay"):
                continue
            if observed["hash"] == baseline["hash"] or observed == candidate.get("edit"):
                continue
            edits = self.state["file_edits"].setdefault(active, {})
            edits[path] = dict(source=candidate["source"], object=self.store.put(data, mode))
            saved += 1
        return saved

    def plan(self, target, pid, profile=None, content=None):
        settings = self.state["settings"]
        backup = None
        theme, issue, notice = None, "", ""
        official, aur = [], []
        if target == "restore":
            backup = self.store.backup(pid)
            if "theme" in backup:
                current = self.desktop.current_theme()
                theme = backup["theme"] | dict(before=current, after=backup["theme"]["before"], barOnly=False)
                will_install = (theme["after"] == theme["slug"] and
                                bool(backup["entries"].get(f"{THEMES}/{theme['slug']}/colors.toml")))
                issue = self.desktop.theme_issue(current) or self.desktop.theme_issue(theme["after"], will_install)
                notice = f"Omarchy will restore the {theme['after']} theme and refresh the desktop."
            candidates = {path: dict(reason=destination_issue(path, settings, theme), category=category(path))
                          for path in backup["entries"]}
        elif target in {"switch", "stock", "activate"}:
            profile = profile or self.switch_source(pid, target)
            layout, detail = content or self.content(profile)
            if layout == "omarchy-theme":
                candidates, theme, issue = self.theme_plan(profile, detail)
                notice = ("Omarchy will generate its application configs and refresh the desktop. "
                          "The preview lists the palette, appearance files and wallpapers that will be installed. "
                          "Bundled Lua, terminal launch settings and scripts are omitted.")
                if SHELL_PATH in candidates:
                    notice += (" This theme includes Omarchy bar styling. The built-in bar is selected below so that "
                               "styling is visible. Clear the bar change to keep your custom bar.")
                for path, item in candidates.items():
                    item["reason"] = destination_issue(path, settings, theme)
            else:
                complete = target == "activate"
                candidates, notice = self.switch_candidates(profile, layout, detail, complete=complete)
                if complete:
                    if layout == "theme-collection":
                        issue = notice
                    if layout == "desktop-shell" and not any(path in candidates and not candidates[path]["reason"]
                                                               for path in (".config/hypr/hyprland.conf", ".config/hypr/hyprland.lua")):
                        issue = next((candidates[path]["reason"] for path in
                                      (".config/hypr/hyprland.conf", ".config/hypr/hyprland.lua")
                                      if path in candidates), "")
                        issue = issue or "This desktop shell has no usable Hyprland entry point. Map its desktop configuration first."
                    if not issue:
                        official, aur, unresolved = self.dependencies(profile, detail if layout == "desktop-shell" else "", candidates)
                        if unresolved:
                            issue = "Required dependencies are unavailable: " + ", ".join(unresolved)
                        elif detail == "Illogical Impulse" and not (
                                self.live.root / ".local/state/quickshell/.venv/bin/python").is_file():
                            issue = ("Illogical Impulse requires its upstream Quickshell Python environment. "
                                     "Complete that project's package setup before switching this desktop.")
                    if layout == "desktop-shell":
                        notice = " ".join(filter(None, (notice, "The compositor reloads immediately. Startup-only shell services initialize when the target Hyprland session starts.")))
                    for path in self.state["tracked"].keys() - candidates.keys():
                        if path in self.state["originals"] and not protection(path, settings):
                            candidates[path] = dict(reason="", category=category(path),
                                                    baseline=self.state["originals"][path])
                if not notice and any(path.startswith(".config/hypr/") and not item["reason"]
                                      for path, item in candidates.items()):
                    notice = ("Hyprland will reload and check the configuration in a running session. "
                              "Review compositor startup commands and keybindings before applying.")
                for path in self.state["tracked"].keys() | scoped_live_files(self.live, profile["mappings"]):
                    candidates.setdefault(path, dict(reason="Outside this profile", category=category(path)))
        else:
            raise ValueError("Invalid preview type")
        rows = []
        for path, item in sorted(candidates.items()):
            reason = item["reason"]
            before = after = None
            if reason:
                status = ("Untouched" if reason == "Outside this profile" else
                          "Blocked" if reason.startswith("Source is ") else "Protected")
            else:
                try:
                    kind = self.live.kind(path)
                    if kind not in {"file", "missing"}:
                        raise ValueError(f"Destination is a {kind}")
                    before = self.record(self.current(path))
                    if backup:
                        desired = self.backup_data(backup, path)
                    elif "bar_data" in item:
                        desired = item["bar_data"]
                    elif "baseline" in item:
                        desired = self.store.blob(item["baseline"])
                    else:
                        desired = self.profiles.read_file(profile, item)
                        if desired[0] is None:
                            raise ValueError("Source file is missing")
                        desired = self.switch_mode(desired, before)
                    after = self.record(desired)
                    if before == after:
                        status = "Unchanged"
                    else:
                        self.live.check_write(path)
                        if after is None:
                            status = "Remove"
                            reason = "This file was absent when the backup was created"
                        elif before is None:
                            status = "Create"
                        elif before == self.state["tracked"].get(path):
                            status = "Modify"
                        else:
                            status = "Conflict"
                            reason = "Existing local content. Select to explicitly replace it."
                    if "bar_data" in item:
                        reason = "Use the built-in bar for the theme's styling. Clear this change to keep your custom bar."
                except (OSError, ValueError, KeyError) as error:
                    status, reason = "Blocked", str(error)
            rows.append(dict(path=path, category=item["category"], status=status, reason=reason,
                             departing="baseline" in item,
                             optional="bar_data" in item,
                             before=before, after=after, selectable=status in {"Create", "Modify", "Conflict", "Remove"},
                             selected=status in {"Create", "Modify"} or (bool(theme and backup) and status == "Remove")
                             or ((target == "activate" or "bar_data" in item) and status in {"Conflict", "Remove"})))
        if (theme or target == "activate") and not issue:
            blocked = next((row for row in rows if not row["optional"] and row["status"] in {"Blocked", "Protected"}), None)
            if not theme:
                blocked = next((row for row in rows if row["status"] == "Blocked"
                                or (row["status"] == "Protected" and "different format" in row["reason"])), None)
            if blocked:
                issue = f"{blocked['path']} cannot be changed. {blocked['reason']}"
        token = digest(json.dumps([rows, theme, issue, official, aur], sort_keys=True).encode())
        return dict(mode=target, id=pid, name=(profile or backup)["name"], files=rows, token=token,
                    theme=theme, issue=issue, notice=notice, packages=official, aur=aur)

    def apply(self, args):
        plan = self.plan(args["mode"], args["id"])
        if plan["token"] != args["token"]:
            raise ValueError("The filesystem or profile changed. Open a fresh preview before applying.")
        if plan["packages"] or plan["aur"]:
            if plan["issue"] or not args.get("installDependencies"):
                raise ValueError(plan["issue"] or "Approve the listed dependencies before switching.")
            if set(args["paths"]) != {row["path"] for row in plan["files"] if row["selectable"]}:
                raise ValueError("The full switch must include all profile changes before installing dependencies.")
            self.desktop.install_dependencies(plan["packages"], plan["aur"])
            refreshed = self.plan(args["mode"], args["id"])
            if refreshed["files"] != plan["files"] or refreshed["issue"] or refreshed["packages"] or refreshed["aur"]:
                raise ValueError(refreshed["issue"] or "Dependencies or files changed during installation. Review the switch again.")
            plan = refreshed
        return self.apply_plan(plan, args["paths"])

    def switch(self, pid, overlay=False):
        plan = self.plan("switch" if overlay else "activate", pid)
        if plan["issue"]:
            raise ValueError(plan["issue"])
        if plan["packages"] or plan["aur"]:
            raise ValueError("Review the dependency installation in the Switch dialog before applying the profile.")
        paths = [row["path"] for row in plan["files"] if row["selectable"]]
        blocked = [row for row in plan["files"] if row["status"] == "Blocked"]
        if not paths and not plan["theme"] and not any(row["status"] == "Unchanged" for row in plan["files"]):
            if blocked:
                first = blocked[0]
                raise ValueError(f"No eligible files to apply. {first['path']}: {first['reason']}")
            raise ValueError("The profile has no eligible files to apply")
        result = self.apply_plan(plan, paths)
        if blocked:
            result["message"] += f" · {file_count(len(blocked))} skipped"
        return result

    def apply_plan(self, plan, paths):
        if plan["issue"]:
            raise ValueError(plan["issue"])
        target = plan["mode"]
        backup = self.store.backup(plan["id"]) if target == "restore" else None
        profile = self.switch_source(plan["id"], target) if not backup else None
        theme = plan["theme"]
        candidates = {}
        if profile:
            candidates = (self.theme_plan(profile, self.content(profile)[1])[0] if theme
                          else mappings(self.complete_profile(profile) if target == "activate" else profile,
                                        self.state["settings"]))
        selection = set(paths)
        if theme and not {row["path"] for row in plan["files"] if row["selectable"] and not row["optional"]} <= selection:
            raise ValueError("Select every change to apply or restore a complete Omarchy theme.")
        if target == "activate" and not theme and selection != {row["path"] for row in plan["files"] if row["selectable"]}:
            raise ValueError("A full switch must apply every profile change.")
        writes = {}
        tracked = dict(self.state["tracked"])
        owners = dict(self.state["owners"])
        originals = dict(self.state["originals"])
        for row in plan["files"]:
            path = row["path"]
            if path in selection:
                if not row["selectable"]:
                    raise ValueError(f"Cannot change {path}")
                if backup:
                    desired = self.backup_data(backup, path)
                elif row["departing"]:
                    desired = self.store.blob(originals[path])
                elif row["optional"]:
                    desired = candidates[path]["bar_data"]
                else:
                    desired = self.profiles.read_file(profile, candidates[path])
                if not backup and not row["departing"]:
                    desired = self.switch_mode(desired, row["before"])
                if self.record(desired) != row["after"]:
                    raise ValueError(f"Source changed after preview: {path}")
                writes[path] = row["before"], self.store.put(*desired)
            if not theme and (row["status"] == "Unchanged" or path in writes):
                if backup:
                    if path in (backup.get("originals") or {}):
                        originals[path] = backup["originals"][path]
                    prior = (backup.get("tracked") or {}).get(path)
                    if prior and row["after"]:
                        # A snapshot can contain edits made after this file was applied.
                        tracked[path] = prior
                        if path in (backup.get("owners") or {}):
                            owners[path] = backup["owners"][path]
                        else:
                            owners.pop(path, None)
                    else:
                        tracked.pop(path, None)
                        owners.pop(path, None)
                elif row["departing"]:
                    tracked.pop(path, None)
                    owners.pop(path, None)
                    originals.pop(path, None)
                elif row["after"]:
                    if path not in tracked:
                        originals[path] = self.store.put(*self.current(path))
                    tracked[path] = row["after"]
                    owners[path] = plan["id"]
        if selection != set(writes):
            raise ValueError("The selection contains an invalid path")
        if theme:
            if SHELL_PATH in writes:
                if not backup:
                    self.save_active_edits()
                theme = theme | {"barFrom": self.state.get("native_bar_overlay"),
                                 "barTo": backup["theme"].get("barFrom") if backup else writes[SHELL_PATH][1],
                                 "barOnly": set(writes) == {SHELL_PATH} and theme["before"] == theme["after"]}
            message = f"{'Restored' if backup else 'Applied'} Omarchy theme · {plan['name']}"
            label = f"Before {'restoring' if backup else 'applying'} · {plan['name']}"
            warning = self.transaction.apply(self.state, writes, self.state.get("active"), tracked, owners, label,
                                             message, theme=theme)
            return dict(message=" · ".join(filter(None, (message, warning))), refresh=True)
        if not writes and (backup or not any(row["status"] == "Unchanged" for row in plan["files"])):
            raise ValueError("Select at least one file to change")
        new_active = plan["id"] if not backup else self.state.get("active")
        if backup and backup.get("automatic"):
            pending = any(row["before"] != row["after"] and row["path"] not in writes
                          or row["status"] in {"Blocked", "Protected"} for row in plan["files"])
            if not pending:
                new_active = backup.get("active")
        saved = self.save_active_edits() if new_active != self.state.get("active") or target == "stock" else 0
        restoring = bool(backup) or target == "stock"
        if writes:
            verb = "Restored" if restoring else "Applied"
            message = f"{verb} {file_count(len(writes))} · {plan['name']}"
            warning = self.transaction.apply(self.state, writes, new_active, tracked, owners,
                                             f"Before {'restoring' if restoring else 'applying'} {plan['name']}", message,
                                             originals=originals)
            if warning:
                message += f" · {warning}"
        else:
            message = f"Selected {plan['name']}"
            self.state.update(active=new_active, tracked=tracked, owners=owners, originals=originals)
            self.store.commit(self.state, message)
        if saved:
            message += f" · Saved edits to {file_count(saved)}"
        return dict(message=message, refresh=True)

    def command(self, action, args):
        self.transaction.recover()
        self.state = self.store.state()
        self.recover_originals()
        if action == "overview":
            return self.index() | {"system": self.desktop.info()}
        if action == "home-usage":
            return self.home_usage()
        if action == "configs":
            return {"id": args.get("id") or "", "files": self.config(args.get("id"))}
        if action in {"edit-file", "save-file"}:
            return self.edit_file(args, save=action == "save-file")
        if action in {"plugin-list", "plugin-plan", "plugin-apply"}:
            return self.plugin_action(action, args)
        if action == "preview":
            return self.plan(args["mode"], args["id"])
        if action == "switch":
            return self.switch(args["id"], overlay=args.get("overlay") is True)
        if action == "apply":
            return self.apply(args)
        if action == "compare":
            left, right = (self.profile(args[k]) for k in ("left", "right"))
            lclass, rclass = self.content(left), self.content(right)
            if lclass[0] == rclass[0] == "omarchy-theme":
                lmap, rmap = (
                    {"theme/" + path: dict(source=source) for path, source in
                     theme_files(Tree(profile["folder"]), kind[1]).items()}
                    for profile, kind in ((left, lclass), (right, rclass))
                )
            elif "omarchy-theme" in {lclass[0], rclass[0]}:
                raise ValueError("Choose two Omarchy themes to compare their palettes and assets.")
            else:
                lmap, rmap = (mappings(p, self.state["settings"]) for p in (left, right))
            rows = []
            for path in sorted(lmap.keys() | rmap.keys()):
                a, b = (self.record(self.profiles.read_file(p, m[path])) if path in m else None
                        for p, m in ((left, lmap), (right, rmap)))
                status = "Unchanged" if a == b else ("Only right" if a is None else "Only left" if b is None else "Differs")
                rows.append(dict(path=path, status=status,
                                 category="Omarchy theme" if lclass[0] == "omarchy-theme" else category(path), reason=""))
            return {"files": rows, "left": left["id"], "right": right["id"]}
        if action == "diff":
            path = args["path"]
            left_profile = self.profile(args["left"]) if args.get("left") else None
            left = self.source_data(left_profile, path, comparing=True)[0] if left_profile else self.current(path)[0]
            left_label, right_label = left_profile["name"] if left_profile else "Live", "File contents"
            if args.get("mode") == "restore":
                backup = self.store.backup(args["id"])
                right = self.backup_data(backup, path)[0]
                right_label = backup["name"]
            elif args.get("id"):
                profile = self.switch_source(args["id"], args.get("mode"))
                right = self.source_data(profile, path, comparing=bool(left_profile), complete=args.get("mode") == "activate")[0]
                right_label = f"Original {profile['name']}" if args.get("mode") == "stock" else profile["name"]
            else:
                right = left
                left = None
                left_label = ""
            return fdiff(left, right) | {"leftLabel": left_label, "rightLabel": right_label, "path": path,
                                         "single": not left_label}
        if action == "details":
            profile = self.profile(args["id"])
            suggestions = []
            is_theme = self.content(profile)[0] == "omarchy-theme"
            if profile["kind"] != "stock" and not is_theme:
                for rule in discover(Tree(profile["folder"])):
                    if rule in profile["mappings"]:
                        continue
                    try:
                        mappings(profile | {"mappings": [*profile["mappings"], rule]}, self.state["settings"])
                    except (OSError, ValueError):
                        continue
                    suggestions.append(rule)
            return {"id": profile["id"], "mappings": [] if is_theme else profile["mappings"], "folder": profile["folder"],
                    "suggestions": suggestions}
        return self.mutate(action, args)

    def mutate(self, action, args):
        state = self.state
        pid = args.get("id")
        item = self.profile(pid) if pid and action in {"rename", "delete", "duplicate", "export",
                                                       "mapping", "unmap", "attach", "enabled", "default"} else None
        if action in {"create", "stock", "folder", "git"}:
            if action == "stock" and any(p["kind"] == "stock" and not p["caution"]
                                         for p in self.profiles.all(state).values()):
                raise ValueError("A complete stock capture already exists")
            name = args["name"]
            description = args.get("description", "")
            auto_map = state["settings"].get("autoMap", True)
            if action == "git":
                if args.get("discoverMappings") is True:
                    auto_map = True
                pid = self.profiles.clone(args["source"], name, description, auto_map=auto_map)
            else:
                source = Path(args["source"]).expanduser() if action == "folder" else (
                    self.live.root if args.get("capture") or action == "stock" else None)
                if source and (not source.is_dir() or source.is_symlink()):
                    raise ValueError("Choose a readable, regular folder")
                pid = self.profiles.create(name, description, source, str(source) if action == "folder" else None,
                                           live=action in {"create", "stock"}, stock=action == "stock", auto_map=auto_map)
            message = f"Saved profile · {name.strip()}"
        elif action in {"duplicate", "export"}:
            with TemporaryDirectory(prefix=".package-", dir=self.store.root) as temp:
                folder = Path(args["destination"]).expanduser() if action == "export" else Path(temp) / "profile"
                self.profiles.package(item, folder, state, include_protected=action == "duplicate")
                if action == "duplicate":
                    pid = self.profiles.create(args["name"], item["description"], folder, f"Copy of {item['name']}")
                    state["overrides"].setdefault(pid, {})["kind"] = "custom"
                    message = f"Duplicated {item['name']}"
                else:
                    message = f"Exported {item['name']}"
        elif action == "recoverProfile":
            if pid not in state["hidden"]:
                raise ValueError("Profile is already visible")
            state["hidden"].remove(pid)
            message = "Restored profile to the library"
        elif action in {"rename", "delete", "mapping", "unmap", "attach", "enabled"}:
            if item["kind"] == "stock" and action in {"delete", "mapping", "unmap", "attach"}:
                raise ValueError("Stock captures are immutable. Duplicate one to edit its mappings.")
            overrides = state["overrides"].setdefault(pid, {})
            if action == "delete":
                if pid == state.get("active"):
                    raise ValueError("Switch to another profile before removing the active profile")
                state["hidden"].append(pid)
                if state["settings"].get("default") == pid:
                    state["settings"].pop("default")
                message = f"Removed {item['name']} from the library"
            elif action == "rename":
                name = args["name"].strip()
                if not name:
                    raise ValueError("Enter a profile name")
                overrides.update(name=name, description=args.get("description", "").strip())
                message = f"Updated profile · {name}"
            elif action == "enabled":
                path = args["path"]
                if path not in mappings(item, state["settings"]):
                    raise ValueError("This file has no mapping in the profile")
                disabled = set(self.disabled(item))
                if args["enabled"]:
                    disabled.discard(path)
                else:
                    disabled.add(path)
                state["disabled"][pid] = sorted(disabled)
                message = f"Updated inclusion · {path}"
            else:
                rules = list(item["mappings"])
                attached = None
                if action == "mapping":
                    rule = dict(source=args["source"].strip(), destination=args["destination"].strip())
                    if Tree(item["folder"]).kind(rule["source"]) not in {"file", "directory"}:
                        raise ValueError("Choose an existing regular file or directory")
                    rules.append(rule)
                elif action == "attach":
                    if item["legacy"]:
                        raise ValueError("Duplicate the legacy profile before capturing files into it")
                    path = args["source"].strip()
                    reason = protection(path, state["settings"])
                    if reason:
                        raise ValueError(reason)
                    data, mode = self.current(path)
                    if data is None:
                        raise ValueError(f"Live file does not exist: {path}")
                    if path in mappings(item, state["settings"]):
                        raise ValueError("A mapping already covers this file")
                    attached = ".captures/" + uuid4().hex[:12]
                    Tree(item["folder"]).write(attached, data, mode)
                    rules.append(dict(source=attached, destination=path))
                else:
                    rules.pop(args["index"])
                try:
                    mapped = mappings(item | {"mappings": rules}, state["settings"])
                except Exception:
                    if attached:
                        Tree(item["folder"]).write(attached, None)
                    raise
                overrides["mappings"] = rules
                if pid in state["file_edits"]:
                    state["file_edits"][pid] = {
                        path: edit for path, edit in state["file_edits"][pid].items()
                        if path in mapped and mapped[path]["source"] == edit["source"]
                    }
                message = f"Updated mappings · {item['name']}"
        elif action == "backup":
            name = args["name"].strip() or "Manual backup"
            scope = args.get("profile")
            if scope == "@live" or (not scope and state["settings"].get("backupScope") == "live"):
                pid = None
            else:
                pid = scope or state.get("active")
            entries = {}
            for row in self.config(pid):
                if row["reason"] or not row["included"] or row["status"] == "Unavailable":
                    continue
                if pid and not row["source"]:
                    continue
                data = self.live.read(row["path"])
                entries[row["path"]] = self.store.put(*data)
            if not entries:
                raise ValueError("No eligible configurations to back up")
            self.store.snapshot(name, entries, state.get("active"), state["tracked"], state["owners"])
            message = f"Created {name} · {file_count(len(entries))}"
            pid = None
        elif action in {"verify", "deleteBackup"}:
            backup = self.store.backup(pid)
            if action == "verify":
                for path in backup["entries"]:
                    self.backup_data(backup, path)
                return {"message": f"{'Read' if backup['legacy'] else 'Verified'} {len(backup['entries'])} entries"}
            self.store.delete_backup(pid)
            message, pid = "Deleted backup", None
        elif action in {"settings", "default", "protect"}:
            if action == "settings":
                keys = ("theme", "accent", "density", "animations", "exportFolder", "capture", "backupScope", "autoMap")
                values = {key: args[key] for key in keys if key in args}
                if values.get("accent") and not re.fullmatch(r"#[0-9a-fA-F]{6}", values["accent"]):
                    raise ValueError("Enter an accent in #RRGGBB format or leave it blank")
                state["settings"].update(values)
                if "default" in args:
                    if args["default"]:
                        self.profile(args["default"])
                    state["settings"]["default"] = args["default"]
                if "exclusions" in args:
                    rules = sorted(set(line.strip() for line in args["exclusions"].splitlines() if line.strip()))
                    for rule in rules:
                        if not allowed(rule) and not directory_scope(rule):
                            raise ValueError(f"Invalid exclusion: {rule}")
                    state["settings"]["exclusions"] = rules
            elif action == "default":
                state["settings"]["default"] = pid
            else:
                path = args["path"]
                if not allowed(path):
                    raise ValueError("Invalid protection path")
                exclusions = set(state["settings"].get("exclusions", []))
                exclusions.add(path)
                state["settings"]["exclusions"] = sorted(exclusions)
            message = "Saved preferences"
        else:
            raise ValueError(f"Unknown command: {action}")
        self.store.commit(state, message)
        return dict(message=message, refresh=True, id=pid)


def main():
    try:
        action = sys.argv[1] if len(sys.argv) > 1 else "overview"
        if action == "--json":
            action = "overview"
        args = json.load(sys.stdin) if "--stdin" in sys.argv else {}
        home = Path(os.environ.get("DOT_MANAGER_HOME", Path.home())).resolve(strict=True)
        data = Path(os.environ.get("DOT_MANAGER_DATA", Path(os.environ.get(
            "XDG_DATA_HOME", Path.home() / ".local/share")) / "dot-file-manager")).absolute()
        storage = Storage(data, legacy_roots(data))
        with (data / "lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            result = Engine(storage, home).command(action, args)
        print(json.dumps({"ok": True, **result}, ensure_ascii=True))
    except (OSError, ValueError, IndexError, KeyError, TypeError, subprocess.SubprocessError) as error:
        print(json.dumps({"ok": False, "error": str(error)}, ensure_ascii=True))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

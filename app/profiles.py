"""Profile discovery, scoped mappings, capture and portable folders."""
import fnmatch
import os
import re
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit
from uuid import uuid4

from desktop import classify, directories, theme_files
from files import Tree, parts, sync_dir
from storage import now, read_json, write_json

ROOTS = (
    "hypr", "foot", "fastfetch", "omarchy", "quickshell", "waybar", "mako", "swaync",
    "kitty", "alacritty", "ghostty", "fish", "btop", "nvim", "tmux", "rofi", "wofi",
    "gtk-3.0", "gtk-4.0", "lazygit", "mpv", "starship.toml", "micro", "thunar", "zed",
)
HELPER_ROOTS = ("denon-agent-usage", "omarchy-glass", "omarchy-recess", "touchpad-control",
                "hyde", "hypr", "wallbash", "waybar", "fastfetch", "icons", "konsole", "kxmlgui5",
                "dolphin", "kio")
PROTECTED = (
    ".config/foot", ".config/hypr/monitors.lua", ".config/hypr/monitors.conf",
    ".config/keyd", ".config/systemd", ".config/autostart", ".config/environment.d",
    ".config/omarchy/current", ".config/omarchy/themes", ".config/omarchy/hooks",
    ".config/omarchy-dotfiles-manager",
)
IGNORED = {".git", ".hg", ".svn", "__pycache__", "node_modules", ".cache"}


def inside(path, base):
    return path == base or path.startswith(base + "/")


def allowed(path):
    segments = parts(path)
    return ((segments[0] == ".config" and len(segments) >= 2)
            or (segments[:2] == [".local", "bin"] and len(segments) >= 3)
            or (segments[:3] in ([".local", "lib", "hyde"], [".local", "state", "hyde"])
                and len(segments) >= 4)
            or (segments[:2] == [".local", "share"] and len(segments) >= 4 and segments[2] in HELPER_ROOTS))


def directory_scope(path):
    return path in (".config", ".local/bin", ".local/lib/hyde", ".local/state/hyde") or any(
        path == f".local/share/{root}" for root in HELPER_ROOTS)


def protection(path, settings):
    if not allowed(path):
        return "Outside the supported configuration paths"
    if any(inside(path, base) for base in PROTECTED):
        return "Protected local or system configuration"
    if any(part in IGNORED for part in parts(path)):
        return "Repository or cache metadata"
    if any(inside(path, rule) or fnmatch.fnmatchcase(path, rule)
           for rule in settings.get("exclusions", [])):
        return "Excluded by your protection rules"
    return ""


def category(path):
    pieces = path.split("/")
    app = pieces[1] if len(pieces) > 1 else ""
    if app in {"bin", "share"}:
        return "Scripts"
    if app == "hypr":
        return "Keybindings" if "bind" in pieces[-1] else "Window manager"
    if app in {"foot", "kitty", "alacritty", "ghostty"}:
        return "Terminal"
    if app in {"fish", "tmux", "starship.toml"}:
        return "Shell"
    if app in {"quickshell", "waybar", "mako", "swaync"} or path.startswith(".config/omarchy/plugins/"):
        return "Widgets"
    if app in {"omarchy", "gtk-3.0", "gtk-4.0"}:
        return "System appearance"
    return "Applications"


def legacy_git_version(tree):
    try:
        head, _ = tree.read(".git/HEAD")
        if head and head.startswith(b"ref: refs/"):
            ref = head[5:].strip().decode("ascii")
            head, _ = tree.read(".git/" + ref)
        if head and re.fullmatch(rb"[0-9a-f]{40}|[0-9a-f]{64}", head.strip()):
            return head[:8].decode("ascii")
    except (OSError, ValueError):
        pass
    return ""


def discover(tree, live=False):
    candidates = {}
    layouts = ((".config", ".config"),) if live else (
        (".config", ".config"), ("config", ".config"), ("dot_config", ".config"),
    )
    for source, dest in layouts:
        if source and tree.kind(source) != "directory":
            continue
        for root in ROOTS:
            path = f"{source}/{root}"
            if tree.kind(path) in {"directory", "file"}:
                candidates.setdefault(f"{dest}/{root}", path)
    if not live:
        for root in ROOTS:
            scope = f".config/{root}"
            if scope in candidates:
                continue
            kind = tree.kind(root)
            if kind == "directory" and tree.kind(f"{root}/.config") == "directory":
                # A Stow package contains home-relative paths one level below the package name.
                nested = f"{root}/.config/{root}"
                if tree.kind(nested) in {"directory", "file"}:
                    candidates[scope] = nested
            elif kind in {"directory", "file"}:
                candidates[scope] = root

        extras = [(f"{prefix}/bin", ".local/bin") for prefix in (".local", "local")]
        extras += [(f"{prefix}/share/{root}", f".local/share/{root}")
                   for prefix in (".local", "local") for root in HELPER_ROOTS]
        omarchy = candidates.get(".config/omarchy")
        if omarchy and tree.kind(omarchy) == "directory" and tree.kind(f"{omarchy}/shell.json") == "file":
            extras.append(("plugins", ".config/omarchy/plugins"))
        for source, destination in extras:
            if any(inside(destination, existing)
                   and tree.kind(origin + destination[len(existing):]) == "directory"
                   for existing, origin in candidates.items()):
                continue
            if tree.kind(source) == "directory":
                candidates[destination] = source
        nested = {}
        entry_names = ("hyprland.lua", "hyprland.conf")
        for folder in directories(tree):
            if not folder:
                continue
            leaf = folder.split("/")[-1].lower()
            if leaf == "hypr" and any(tree.kind(f"{folder}/{name}") == "file" for name in entry_names):
                choices = nested.setdefault(".config/hypr", [])
                if folder not in choices:
                    choices.append(folder)
            if leaf not in {".config", "config", "dot_config"}:
                continue
            for root in ROOTS:
                path = f"{folder}/{root}"
                if tree.kind(path) in {"directory", "file"}:
                    choices = nested.setdefault(f".config/{root}", [])
                    if path not in choices:
                        choices.append(path)
        for destination, sources in nested.items():
            if len(sources) == 1:
                candidates.setdefault(destination, sources[0])
        for name in entry_names:
            if ".config/hypr" not in candidates and tree.kind(name) == "file" and tree.kind("colors.toml") != "file":
                candidates[f".config/hypr/{name}"] = name
    return [{"source": source, "destination": dest} for dest, source in candidates.items()]


def complete_layout(tree, rules):
    """Extend recognized home layouts with their remaining application and data files."""
    candidates = {rule["destination"]: rule["source"] for rule in rules}
    parents = []
    folders = list(directories(tree))
    explicit = [folder for folder in folders if folder.rpartition("/")[2] == ".config"]
    default = ".config" if ".config" in explicit else explicit[0] if len(explicit) == 1 else None
    for folder in folders:
        _, _, leaf = folder.rpartition("/")
        if leaf not in {".config", "config", "dot_config"}:
            continue
        if folder != default and not any(source.startswith(folder + "/") for source in candidates.values()):
            continue
        parents.append(folder.rpartition("/")[0])
        for name, directory, regular in tree.entries(folder):
            path = f".config/{name}"
            if (directory or regular) and not protection(path, {}) and not any(
                    inside(existing, path) for existing in candidates):
                candidates[path] = f"{folder}/{name}"
    for parent in dict.fromkeys(parents):
        prefix = parent + "/" if parent else ""
        local = ("bin", "lib/hyde", "state/hyde", *(f"share/{root}" for root in HELPER_ROOTS))
        for path in local:
            source = prefix + ".local/" + path
            target = ".local/" + path
            if tree.kind(source) == "directory" and not any(inside(existing, target) for existing in candidates):
                candidates[target] = source
    return [dict(source=source, destination=destination) for destination, source in candidates.items()]


def scoped_live_files(tree, rules):
    """List current files in mapped directories without expanding unrelated roots."""
    result = set()
    for rule in rules:
        destination = rule["destination"]
        scopes = [f".config/{root}" for root in ROOTS] if destination == ".config" else [destination]
        for scope in scopes:
            try:
                if tree.kind(scope) != "directory":
                    continue
                def descend(path):
                    return not protection(path, {})
                for path in tree.walk(scope, descend, include_special=True):
                    result.add(path)
                    if len(result) > 10000:
                        raise ValueError("Mapped live directories exceed 10,000 files")
            except OSError:
                # The corresponding mapped destinations report their errors during preview.
                continue
    return result


def mappings(profile, settings):
    tree = Tree(profile["folder"])
    files = {}
    for mapping in profile["mappings"]:
        source, dest = mapping["source"], mapping["destination"]
        parts(source)
        if not directory_scope(dest) and not allowed(dest):
            raise ValueError(f"Unsupported destination: {dest}")
        kind = tree.kind(source)
        if kind == "directory":
            def descend(child):
                target = dest + child[len(source):]
                if any(part in IGNORED for part in parts(child)):
                    return False
                if dest == ".config" and target.split("/")[1] not in ROOTS:
                    return False
                # Avoid scanning theme archives or service trees as profile payloads.
                unscanned = (".config/omarchy/themes", ".config/omarchy/current", ".config/systemd")
                return not any(target.startswith(base + "/") for base in unscanned)
            pairs = ((child, dest + child[len(source):])
                     for child in tree.walk(source, descend, include_special=True))
        else:
            pairs = [(source, dest)]
        for child, target in pairs:
            if not allowed(target):
                raise ValueError(f"Expected a file below {target}")
            if target in files:
                raise ValueError(f"Overlapping mappings target {target}")
            if len(files) >= 10000:
                raise ValueError("A profile can map up to 10,000 files")
            try:
                item_kind = tree.kind(child)
            except OSError:
                item_kind = "unavailable"
            reason = protection(target, settings)
            if not reason and item_kind != "file":
                reason = f"Source is {item_kind}"
            files[target] = dict(source=child, reason=reason, category=category(target))
            edit = profile.get("file_edits", {}).get(target)
            if item_kind == "file" and edit and edit["source"] == child:
                files[target]["edit"] = edit["object"]
    for target in files:
        segments = parts(target)
        if any("/".join(segments[:i]) in files for i in range(1, len(segments))):
            raise ValueError(f"A file mapping overlaps the parent of {target}")
    return files


class Profiles:
    def __init__(self, storage):
        self.storage = storage

    def all(self, state):
        found = {}
        for root in (self.storage.root, *self.storage.legacy):
            for folder in sorted((root / "profiles").glob("*")):
                pid = folder.name
                if pid.startswith(".") or pid in found or pid in state["hidden"] or folder.is_symlink():
                    continue
                caution = ""
                try:
                    record = read_json(folder / "profile.json")
                    if record is None:
                        if not pid.startswith("stock-") or not (folder / "captured").is_dir():
                            continue
                        record = dict(name="Incomplete stock capture", kind="stock", repo="captured",
                                      mappings=[dict(source=".config", destination=".config")],
                                      url="Legacy capture without a manifest")
                        caution = "The original capture has no manifest. Only existing, supported files are available."
                    repo = record.get("repo", "repo")
                    tree = Tree(folder)
                    if tree.kind(repo) != "directory":
                        raise ValueError("Profile payload is missing or unsafe")
                    # Validate all ancestors before exposing the root to subsequent operations.
                    with tree.parent(repo + "/_"):
                        pass
                    item = record | state["overrides"].get(pid, {})
                    found[pid] = dict(item, id=pid, folder=str(folder / repo), legacy=root != self.storage.root,
                                      kind=item.get("kind", "imported"),
                                      original_name=record["name"],
                                      description=item.get("description", ""), created=record.get("created", ""),
                                      source=record.get("url", "Local configuration"), caution=caution,
                                      file_edits=state["file_edits"].get(pid, {}),
                                      version=item.get("version") or legacy_git_version(Tree(folder / repo)))
                except (OSError, ValueError, TypeError, KeyError, AttributeError) as error:
                    found[pid] = dict(id=pid, name=pid, kind="invalid", folder=str(folder), mappings=[],
                                      description="", source="Existing profile", created="", caution=str(error))
        return found

    def read_file(self, profile, candidate):
        source = Tree(profile["folder"])
        if source.kind(candidate["source"]) != "file":
            return None, 0
        if "edit" in candidate:
            return self.storage.blob(candidate["edit"])
        return source.read(candidate["source"])

    def create(self, name, description, source, origin=None, live=False, stock=False, version="", auto_map=True):
        name = name.strip()
        if not name:
            raise ValueError("Enter a profile name")
        pid = ("stock-" if stock else "") + uuid4().hex[:12]
        base = self.storage.root / "profiles"
        with TemporaryDirectory(prefix=".profile-", dir=base) as stage:
            folder = Path(stage)
            repo = folder / "repo"
            repo.mkdir(mode=0o700)
            profile = dict(id=pid, name=name, description=description.strip(), created=now(),
                           kind="stock" if stock else ("custom" if live or not source else "imported"),
                           url=origin or ("Current configuration" if live else "Local profile"),
                           version=version, repo="repo", mappings=[], autoMapped=auto_map)
            if source:
                tree = Tree(source)
                if live:
                    profile["mappings"] = discover(tree, live=True)
                    candidates = mappings(profile | {"folder": str(source)}, {})
                    to_copy = (item["source"] for item in candidates.values() if not item["reason"])
                else:
                    portable = None
                    if tree.kind("dot-profile.json") == "file":
                        raw, _ = tree.read("dot-profile.json")
                        import json
                        portable = json.loads(raw)
                    if portable is not None:
                        if portable.get("format") != 1:
                            raise ValueError("Unsupported profile export format")
                        tree = Tree(Path(source) / "files")
                        profile["mappings"] = portable["mappings"]
                        profile["description"] = description.strip() or portable.get("description", "")
                        profile["version"] = portable.get("version", "")
                        profile["disabled"] = portable.get("disabled", [])
                    to_copy = tree.walk(descend=lambda p: parts(p)[-1] not in IGNORED,
                                        include_special=portable is None)
                dest = Tree(repo)
                total = 0
                for index, path in enumerate(to_copy):
                    source_path = path
                    if not live and portable is None and tree.kind(path) == "symlink":
                        try:
                            source_path = str((tree.root / path).resolve(strict=True).relative_to(tree.root.resolve()))
                        except (OSError, RuntimeError, ValueError):
                            continue
                        if any(segment in IGNORED for segment in parts(source_path)) or tree.kind(source_path) != "file":
                            continue
                    elif not live and portable is None and tree.kind(path) != "file":
                        continue
                    data, mode = tree.read(source_path)
                    if data is None:
                        raise ValueError(f"Source disappeared: {path}")
                    total += len(data)
                    if index >= 10000 or total > 256 * 1024 * 1024:
                        raise ValueError("Import exceeds 10,000 files or 256 MiB")
                    dest.write(path, data, mode)
                if live:
                    profile["mappings"] = discover(dest, live=True)
                elif portable is None and auto_map:
                    profile["mappings"] = discover(dest)
                    if classify(dest, profile["mappings"], profile["url"])[0] == "omarchy-theme":
                        profile["mappings"] = []
                mappings(profile | {"folder": str(repo)}, {})
            write_json(folder / "profile.json", profile)
            folder.rename(base / pid)
            sync_dir(base)
        return pid

    def clone(self, url, name, description, auto_map=True):
        url = url.strip()
        parsed = urlsplit(url)
        if not ((parsed.scheme in {"https", "ssh"} and parsed.hostname and not parsed.password)
                or (url.startswith("git@") and ":" in url and not any(c.isspace() for c in url))):
            raise ValueError("Enter an HTTPS or SSH Git repository URL")
        if parsed.scheme == "https" and parsed.username:
            raise ValueError("Use an HTTPS URL without embedded credentials")
        git = shutil.which("git")
        if not git:
            raise ValueError("Git is required to import a repository")
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        env.update(GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_SYSTEM="/dev/null", GIT_TERMINAL_PROMPT="0",
                   GIT_SSH_COMMAND="ssh -o BatchMode=yes -o ConnectTimeout=12")
        with TemporaryDirectory(prefix=".clone-", dir=self.storage.root) as temporary:
            folder = Path(temporary) / "repo"
            result = subprocess.run([git, "-c", "core.hooksPath=/dev/null", "-c", "protocol.allow=never",
                                     "-c", "protocol.https.allow=always", "-c", "protocol.ssh.allow=always",
                                     "clone", "--depth", "1", "--", url, folder], env=env,
                                    capture_output=True, text=True, timeout=180)
            if result.returncode:
                raise ValueError(result.stderr.strip()[-1800:] or "Git clone failed")
            version = subprocess.check_output([git, "-C", folder, "rev-parse", "--short", "HEAD"],
                                              env=env, text=True, timeout=10).strip()
            return self.create(name, description, folder, url, version=version, auto_map=auto_map)

    def package(self, profile, directory, state, include_protected=False):
        # A package only contains files in the mapping scope; stock snapshots can also contain private app data.
        folder = Path(directory)
        folder.mkdir(mode=0o700, exist_ok=False)
        try:
            (folder / "files").mkdir(mode=0o700)
            out = Tree(folder / "files")
            manifest = []
            tree = Tree(profile["folder"])
            kind, detail = classify(tree, profile["mappings"], profile["source"])
            if kind == "omarchy-theme":
                for path, source in theme_files(tree, detail).items():
                    out.write(path, *tree.read(source))
            for path, item in ({} if kind == "omarchy-theme" else mappings(profile, state["settings"])).items():
                if item["reason"] and not (include_protected and allowed(path)):
                    continue
                data, mode = self.read_file(profile, item)
                if data is None:
                    if item["reason"]:
                        continue
                    raise ValueError(f"Source disappeared: {path}")
                out.write(path, data, mode)
                manifest.append(dict(source=path, destination=path))
            write_json(folder / "dot-profile.json",
                       dict(format=1, name=profile["name"], description=profile["description"],
                            version=profile.get("version", ""), mappings=manifest,
                            disabled=state["disabled"].get(profile["id"], profile.get("disabled", []))))
        except Exception:
            shutil.rmtree(folder)
            raise

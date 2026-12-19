"""Repository layout classification and integration with the installed desktop."""
import os
from pathlib import Path
import re
import shlex
import shutil
import signal
import subprocess
from tempfile import TemporaryDirectory
import time
import tomllib

from files import Tree, parts

THEMES = ".config/omarchy/themes"
THEME_ID = re.compile(r"dot-manager-(?:[a-z0-9-]{1,42}-)?(?:stock-)?[a-f0-9]{12}")
THEME_NAME = re.compile(r"[a-z0-9_][a-z0-9._+-]*")
PALETTE = re.compile(r"#[a-fA-F0-9]{6}")
IMAGE = {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".mp4", ".mkv", ".mov", ".webm"}
THEME_DATA = {"colors.toml", "btop.theme", "cava_theme", "chromium.theme", "gtk.css", "helix.toml",
              "icons.theme", "keyboard.rgb", "shell.toml", "swayosd.css", "walker.css", "waybar.css",
              "wofi.css", "aether.override.css", "unlock.png"}
STANDALONE = (".config/btop/", ".config/fastfetch/")


def theme_slug(name, pid):
    title = name.casefold().removeprefix("omarchy-").removesuffix("-theme")
    title = re.sub(r"[^a-z0-9]+", "-", title).strip("-")[:42].rstrip("-")
    slug = "-".join(filter(None, ("dot-manager", title, pid)))
    if not THEME_ID.fullmatch(slug):
        raise ValueError("Duplicate this legacy theme into the library to give it a supported installation name.")
    return slug


def directories(tree, depth=5, root=""):
    """Search wrapper directories without following links or entering metadata."""
    pending = [(root, 0)]
    seen = 0
    for path, level in pending:
        yield path
        if level == depth or seen >= 3000:
            continue
        for name, directory, _ in tree.entries(path):
            if directory and name not in {".git", ".hg", ".svn", ".cache", "node_modules", "__pycache__"}:
                pending.append((f"{path}/{name}" if path else name, level + 1))
                seen += 1
                if seen >= 3000:
                    break


def theme_files(tree, root):
    prefix = root + "/" if root else ""
    payload = {}
    for name, directory, regular in tree.entries(root):
        if directory and name == "backgrounds":
            for image, _, is_file in tree.entries(prefix + name):
                if is_file and not image.startswith(".") and Path(image).suffix.lower() in IMAGE:
                    payload[f"backgrounds/{image}"] = f"{prefix}backgrounds/{image}"
        elif regular and (name in THEME_DATA or re.fullmatch(r"shell\.[\w-]+\.toml", name)):
            payload[name] = prefix + name
    return payload


def palette(tree, path):
    data, _ = tree.read(path)
    try:
        values = tomllib.loads(data.decode("utf-8"))
    except (AttributeError, ValueError) as error:
        raise ValueError(f"{path} needs valid UTF-8 TOML. {error}") from error
    for key in ("background", "foreground"):
        if not isinstance(values.get(key), str) or not PALETTE.fullmatch(values[key]):
            raise ValueError(f"Set {key} to a six-digit hex color in {path}.")
    for key, value in values.items():
        if isinstance(value, str) and not re.fullmatch(r"[#a-zA-Z0-9_(),.%+ -]+", value):
            raise ValueError(f"Use a color, gradient, or mode for {key} in {path}.")
        if not isinstance(value, str):
            raise ValueError(f"Use a flat palette of string values in {path} ({key}).")
    return values


def omarchy_entrypoint(data):
    return any(marker in data for marker in (b"omarchy/default/hypr", b"omarchy/bootstrap",
                                             b"default/hypr/bootstrap", b"default.hypr.omarchy",
                                             b'require("omarchy', b"require('omarchy"))


def classify(tree, rules, origin):
    hypr = any(rule["destination"].startswith(".config/hypr") for rule in rules)
    shell = any(rule["destination"].split("/")[:2] == [".config", "quickshell"] for rule in rules)
    omarchy = False
    entrypoints = []
    for rule in rules:
        source, dest = rule["source"], rule["destination"]
        if dest == ".config/omarchy" or dest.startswith(".config/omarchy/"):
            omarchy = True
        if dest == ".config/hypr":
            candidates = (f"{source}/hyprland.lua", f"{source}/hyprland.conf")
        elif dest in {".config/hypr/hyprland.lua", ".config/hypr/hyprland.conf"}:
            candidates = (source,)
        else:
            continue
        for path in candidates:
            if tree.kind(path) == "file":
                entrypoints.append(path)
                omarchy |= omarchy_entrypoint(tree.read(path)[0])
    root = tree.kind("colors.toml") == "file"
    if root and not entrypoints:
        return "omarchy-theme", ""
    upstream = origin.casefold().rstrip("/").removesuffix(".git")
    known_shell = next((name for suffix, name in (
        ("/hyde-project/hyde", "HyDE"), ("/caelestia-dots/caelestia", "Caelestia"),
        ("/end-4/dots-hyprland", "Illogical Impulse"),
    ) if upstream.endswith(suffix)), "")
    if not known_shell and hypr:
        if tree.kind("manifest.toml") == "file" and tree.kind("uwsm") == "directory":
            known_shell = "Caelestia"
        elif tree.kind("Scripts/dots/deps.toml") == "file":
            known_shell = "HyDE"
        elif tree.kind("sdata/deps-info.md") == "file":
            known_shell = "Illogical Impulse"
    if known_shell or (shell and entrypoints and not omarchy):
        return "desktop-shell", known_shell
    if hypr:
        return ("omarchy-dotfiles" if omarchy else "hyprland"), ""
    omarchy_roots = [rule["source"] for rule in rules if rule["destination"] == ".config/omarchy"]
    substantial = any(tree.kind(root) != "directory" or any(
        name != "themes" for name, _, _ in tree.entries(root)) for root in omarchy_roots)
    if omarchy and substantial:
        return "omarchy-dotfiles", ""
    roots = [path for path in directories(tree) if path and tree.kind(path + "/colors.toml") == "file"
             and (not any(part in {".config", "dot_config"} for part in parts(path))
                  or "/omarchy/themes/" in path)]
    if len(roots) == 1:
        return "omarchy-theme", roots[0]
    if roots:
        return "theme-collection", ""
    if omarchy:
        return "omarchy-dotfiles", ""
    if shell:
        return "desktop-shell", ""
    return ("application" if rules else "unrecognized"), ""


class Desktop:
    def __init__(self, home):
        self.home = Path(home)
        self.live = Tree(home)
        self.isolated = self.home != Path.home().resolve()
        self.env = os.environ | {"HOME": str(self.home)}
        roots = [os.environ.get("OMARCHY_PATH"), "/usr/share/omarchy",
                 str(self.home / ".local/share/omarchy")]
        self.root = next((Path(root) for root in roots if root and (Path(root) / "bin").is_dir()), None)
        if self.root:
            self.env["OMARCHY_PATH"] = str(self.root)
            self.env["PATH"] = str(self.root / "bin") + os.pathsep + os.environ.get("PATH", os.defpath)
        if self.isolated:
            self.env.update(OMARCHY_THEME_HEADLESS="1", XDG_CONFIG_HOME=str(self.home / ".config"),
                            XDG_DATA_HOME=str(self.home / ".local/share"), XDG_RUNTIME_DIR=str(self.home),
                            XDG_STATE_HOME=str(self.home / ".local/state"), XDG_CACHE_HOME=str(self.home / ".cache"))
            for key in ("HYPRLAND_INSTANCE_SIGNATURE", "DBUS_SESSION_BUS_ADDRESS", "WAYLAND_DISPLAY",
                        "DISPLAY", "SWAYSOCK", "OMARCHY_THEME_WAIT"):
                self.env.pop(key, None)
        self.cli = self.which("omarchy")
        self.theme_set = self.native("theme", "set")
        self.hyprctl = self.which("hyprctl")
        release = Path("/etc/os-release").read_text() if Path("/etc/os-release").is_file() else ""
        self.omarchy = bool(self.root or self.theme_set or re.search(r'^ID="?omarchy"?$', release, re.M))
        version = re.search(r'^VERSION_ID="?([^"\n]+)"?$', release, re.M)
        self.release = version[1] if self.omarchy and version else ""

    def which(self, name):
        return shutil.which(name, path=self.env.get("PATH"))

    def native(self, *words):
        executable = self.which("omarchy-" + "-".join(words))
        return ([self.cli, *words] if self.cli else [executable]) if executable else []

    def run(self, command, timeout=15):
        with subprocess.Popen(command, env=self.env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, text=True, errors="replace", start_new_session=True) as process:
            try:
                stdout, stderr = process.communicate(timeout=timeout)
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                raise ValueError(f"{' '.join(map(str, command))} timed out after {timeout} seconds.") from None
        if process.returncode:
            reason = (stderr.strip() or stdout.strip() or f"exit status {process.returncode}")[-1600:]
            raise ValueError(f"{' '.join(map(str, command))} failed. {reason}")
        return stdout.strip(), stderr.strip()

    def info(self):
        version = self.release
        command = self.native("version") or ([self.which("pacman"), "-Q", "omarchy"] if
                                              self.omarchy and self.which("pacman") else [])
        if command:
            try:
                version = self.run(command, 3)[0].removeprefix("omarchy ") or version
            except (OSError, ValueError, subprocess.SubprocessError):
                pass
        return dict(omarchy=version, isOmarchy=self.omarchy,
                    desktop=os.environ.get("XDG_CURRENT_DESKTOP", "Linux"),
                    themeSet=bool(self.theme_set), themeInstall=bool(self.native("theme", "install")))

    def current_theme(self):
        for path in (".local/state/omarchy/current/theme.name", ".config/omarchy/current/theme.name"):
            # Older installations may use a current symlink. Follow it only for this read.
            try:
                name = (self.home / path).read_text().strip().lower().replace(" ", "-")
            except FileNotFoundError:
                continue
            if THEME_NAME.fullmatch(name):
                return name
        return ""

    def theme_issue(self, name, will_install=False):
        if not self.omarchy:
            return "Omarchy themes need an Omarchy desktop. Apply this theme from an Omarchy session."
        if not self.theme_set:
            return "Omarchy's theme command is missing. Repair the Omarchy installation or its PATH."
        if not self.isolated and not self.env.get("HYPRLAND_INSTANCE_SIGNATURE"):
            return "Open Dot File Manager from your Omarchy desktop session to apply this theme."
        if not name or (not will_install and not ((self.root and (self.root / "themes" / name).is_dir())
                            or (self.home / THEMES / name).is_dir())):
            return "Select a working theme from Omarchy's theme picker first so it can be restored."
        return ""

    def activate_theme(self, name):
        if not THEME_NAME.fullmatch(name) or not self.theme_set:
            raise ValueError("Omarchy's theme command or theme name is unavailable")
        # Native theme set renders templates, updates the shell/wallpaper and runs the user's own hooks.
        _, warning = self.run([*self.theme_set, name], 90)
        if self.current_theme() != name:
            raise ValueError(f"Omarchy did not report {name} as the active theme")
        return "\n".join(line for line in warning.splitlines() if "Theme retint failed" in line)

    def hypr_dependencies(self, data):
        """Check literal startup commands without evaluating Hyprlang or Lua."""
        missing = set()
        for line in data.decode("utf-8", errors="replace").splitlines():
            command = (re.match(r"^\s*exec(?:-once)?\s*=\s*(.+)", line)
                       or re.match(r"""^\s*hl\.exec_cmd\(["']([^"'$]+)["']\)""", line))
            if not command:
                continue
            try:
                words = shlex.split(command[1], comments=True)
            except ValueError:
                continue
            if words and re.fullmatch(r"[a-zA-Z0-9_.+-]+", words[0]) and words[0] not in {"cd", "echo", "export",
                                                                                           "true", "false", "test"}:
                if not self.which(words[0]):
                    missing.add(words[0])
        return sorted(missing)

    def dependency_plan(self, packages, commands, bundled):
        package_manager = self.which("pacman")
        missing_commands = set(commands) - set(bundled)
        missing_commands = {command for command in missing_commands if not self.which(command)}
        if not packages or not package_manager:
            return [], [], sorted(set(packages) | missing_commands)
        result = subprocess.run([package_manager, "-T", "--", *sorted(packages)], env=self.env,
                                capture_output=True, text=True, timeout=10)
        if result.returncode not in {0, 127}:
            raise ValueError(result.stderr.strip() or "Could not check installed Arch packages.")
        missing = set(result.stdout.splitlines())
        official = set()
        if missing:
            official = set(self.run([package_manager, "-Slq"], 10)[0].splitlines())
        aur = missing - official
        helper = self.which("paru") or self.which("yay")
        unresolved = set() if helper and self.which("xdg-terminal-exec") else aur
        # Check executable names after the package manager has finished, since packages can provide
        # commands with different names (e.g. hyprquery provides hyq).
        if not missing:
            unresolved |= missing_commands
        return sorted(missing & official), sorted(aur - unresolved), sorted(unresolved)

    def install_dependencies(self, official, aur):
        if self.isolated:
            raise ValueError("System package installation is unavailable in an isolated profile test.")
        if official:
            privilege = self.which("pkexec")
            if not privilege or not Path("/usr/bin/pacman").is_file():
                raise ValueError("Package installation requires pkexec and a desktop authentication agent.")
            self.run([privilege, "/usr/bin/pacman", "-S", "--needed", "--noconfirm", "--", *official], 900)
        if aur:
            helper = self.which("paru") or self.which("yay")
            terminal = self.which("xdg-terminal-exec")
            if not helper or not terminal:
                raise ValueError("The reviewed AUR packages require paru or yay and a desktop terminal.")
            # Let the package helper display its own recipe review and authenticate in a real terminal.
            with TemporaryDirectory(prefix="dot-package-result-") as directory:
                receipt = Path(directory) / "status"
                command = 'receipt=$1; shift; "$@"; code=$?; printf "%s\\n" "$code" > "$receipt.tmp"; mv -- "$receipt.tmp" "$receipt"'
                process = subprocess.Popen([terminal, "--", "/bin/bash", "-c", command, "dot-package-install",
                                            str(receipt), helper, "-S", "--needed", "--", *aur],
                                           env=self.env, stdin=subprocess.DEVNULL, start_new_session=True)
                deadline = time.monotonic() + 1800
                while not receipt.is_file():
                    if process.poll() is not None:
                        deadline = min(deadline, time.monotonic() + 2)
                    if time.monotonic() >= deadline:
                        raise ValueError("AUR installation did not complete. Check the package terminal.")
                    time.sleep(0.25)
                if receipt.read_text().strip() != "0":
                    raise ValueError("AUR installation was cancelled or failed. The profile files were left in place.")

    def reload(self, paths, verify=True):
        if self.isolated or not self.env.get("HYPRLAND_INSTANCE_SIGNATURE"):
            return ""
        if any(path.startswith(".config/hypr/") for path in paths):
            if not self.hyprctl:
                raise ValueError("Install Hyprland's hyprctl to reload and check its configuration.")
            self.run([self.hyprctl, "reload"])
            if verify:
                errors, _ = self.run([self.hyprctl, "configerrors"])
                if errors:
                    raise ValueError(f"Hyprland rejected the configuration.\n{errors[:1600]}")
        commands = []
        if any(path.startswith((".config/alacritty/", ".config/ghostty/", ".config/kitty/")) for path in paths):
            terminal = self.native("restart", "terminal")
            if terminal:
                commands.append(terminal)
        for app, args in (("mako", ["makoctl", "reload"]), ("swaync", ["swaync-client", "-R"]),
                          ("waybar", ["pkill", "-USR2", "-u", str(os.getuid()), "-x", "waybar"])):
            if not any(path.startswith(f".config/{app}/") for path in paths):
                continue
            pgrep = self.which("pgrep")
            binary = self.which(args[0])
            if pgrep and binary:
                try:
                    self.run([pgrep, "-u", str(os.getuid()), "-x", app], 3)
                except ValueError:
                    continue
                commands.append([binary, *args[1:]])
        warnings = []
        for command in commands:
            try:
                self.run(command)
            except (OSError, ValueError) as error:
                warnings.append(str(error))
        return " · ".join(warnings)

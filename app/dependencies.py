"""Resolve declarative package dependencies without executing repository installers."""
import re
import tomllib

from files import Tree

PACKAGE = re.compile(r"[a-zA-Z0-9@._+][a-zA-Z0-9@._+-]*")
APP_PACKAGES = {
    "btop": "btop", "fastfetch": "fastfetch", "fish": "fish", "foot": "foot",
    "ghostty": "ghostty", "kitty": "kitty", "alacritty": "alacritty",
    "waybar": "waybar", "quickshell": "quickshell", "mako": "mako", "swaync": "swaync",
    "nvim": "neovim", "tmux": "tmux", "rofi": "rofi", "fuzzel": "fuzzel",
    "micro": "micro", "thunar": "thunar", "lazygit": "lazygit", "mpv": "mpv",
    "starship.toml": "starship",
}


def names(values):
    if not isinstance(values, list) or any(not isinstance(name, str) or not PACKAGE.fullmatch(name) for name in values):
        raise ValueError("Dependency lists must contain literal package or command names.")
    return set(values)


def read_toml(tree, path):
    data, _ = tree.read(path)
    return tomllib.loads(data.decode()) if data is not None else {}


def profile_mappings(tree):
    maps = read_toml(tree, "dotfiles.toml").get("mappings")
    if maps is None:
        return None
    if not isinstance(maps, list) or any(
            not isinstance(rule, dict) or not isinstance(rule.get("source"), str)
            or not isinstance(rule.get("destination"), str) for rule in maps):
        raise ValueError("dotfiles.toml mappings need a source and a home-relative destination.")
    return maps


def project_mappings(tree, rules, project):
    if project != "Caelestia":
        return rules
    manifest = read_toml(tree, "manifest.toml")
    by_source = {rule["source"]: rule for rule in rules}
    for component in manifest.get("components", []):
        for item in component.get("entries", []):
            source, destination = item.get("src"), item.get("dest", "")
            if not isinstance(source, str) or not isinstance(destination, str):
                continue
            # Prefer the upstream destination's casing for components already discovered.
            if source in by_source and destination.startswith("$XDG_CONFIG_HOME/"):
                by_source[source] = dict(source=source, destination=".config/" + destination.split("/", 1)[1])
    return list(by_source.values())


def declared(profile, project, destinations):
    tree = Tree(profile["folder"])
    config = read_toml(tree, "dotfiles.toml").get("dependencies", {})
    packages = names(config.get("packages", []))
    commands = names(config.get("commands", []))
    apps = {path.split("/")[1] for path in destinations if path.startswith(".config/")}
    # Only infer application packages for desktop profiles on Arch. Explicit declarations
    # also work for single-app profiles and arbitrary repository layouts.
    if "hypr" in apps or project:
        packages.update(APP_PACKAGES[app.lower()] for app in apps if app.lower() in APP_PACKAGES)
    if project == "HyDE":
        manifest = read_toml(tree, "Scripts/dots/deps.toml")
        for entry in manifest.get("global", {}).get("dependency", []):
            packages.update(names(entry.get("pacman", [])))
            packages.update(names(entry.get("yay", [])))
        commands.add("hyq")
    elif project == "Caelestia":
        manifest = read_toml(tree, "manifest.toml")
        packages.update(names(manifest.get("packages", [])))
        for component in manifest.get("components", []):
            entries = component.get("entries", [])
            mapped = any(entry.get("dest", "").startswith("$XDG_CONFIG_HOME/") and
                         any(app.lower() == entry["dest"].split("/")[1].lower() for app in apps)
                         for entry in entries)
            if component.get("default") and (not entries or mapped):
                packages.update(names(component.get("packages", [])))
        commands.add("caelestia")
    elif project == "Illogical Impulse":
        # Only read literal dependency arrays. Sourcing PKGBUILD would execute repository code.
        prefix = "sdata/dist-arch"
        if tree.kind(prefix) == "directory":
            for folder, is_dir, _ in tree.entries(prefix):
                manifest = f"{prefix}/{folder}/PKGBUILD"
                if not is_dir or tree.kind(manifest) != "file":
                    continue
                data, _ = tree.read(manifest)
                text = data.decode()
                depends = re.search(r"(?ms)^depends\s*=\(\s*(.*?)^\)", text)
                if depends:
                    for line in depends[1].splitlines():
                        value = line.split("#", 1)[0].strip().strip("'\"")
                        if PACKAGE.fullmatch(value) and not value.startswith("illogical-impulse-"):
                            packages.add(value)
        commands.update(("quickshell", "matugen"))
    return packages, commands

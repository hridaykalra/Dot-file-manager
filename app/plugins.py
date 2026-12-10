"""Omarchy shell plugin discovery, placement and dependency planning."""
from copy import deepcopy
import json
import re

from files import Tree, digest

SHELL_PATH = ".config/omarchy/shell.json"
PLUGIN_ROOT = ".config/omarchy/plugins"
BUILTIN_ROOT = "/usr/share/omarchy/shell/plugins"
DEFAULT_BAR = "omarchy.bar"
SECTIONS = ("left", "centerBegin", "center", "centerEnd", "right", "tray")
IDENTIFIER = re.compile(r"[A-Za-z0-9_-]+(?:\.[A-Za-z0-9_-]+)*\Z")
CALL = re.compile(rb"\b(?:shell|shellApi)\s*\.\s*(?:summon|toggle|serviceFor|firstPartyServiceFor)"
                  rb"\s*\(\s*['\"]([A-Za-z0-9_.-]+)['\"]")
SOURCE_CAP = 256 * 1024


def identifier(value):
    return value if isinstance(value, str) and len(value) <= 120 and IDENTIFIER.fullmatch(value) else ""


def entry_id(entry):
    return identifier(entry.get("id") if isinstance(entry, dict) else entry)


def manifest_file(path):
    name = path.rsplit("/", 1)[-1]
    return name == "manifest.json" or name.endswith(".manifest.json")


def declared_dependencies(manifest):
    refs = set()
    for field, default in (("requires", ""), ("dependencies", ""), ("requiresPlugins", "plugin"),
                           ("requiresWidgets", "widget")):
        values = manifest.get(field, [])
        if isinstance(values, dict):
            values = [values] if "id" in values else list(values)
        if isinstance(values, str):
            values = [values]
        if not isinstance(values, list):
            continue
        for value in values[:200]:
            if isinstance(value, dict) and value.get("optional") is True:
                continue
            target = entry_id(value)
            kind = value.get("kind", default) if isinstance(value, dict) else default
            if target:
                refs.add((kind if kind in ("widget", "plugin") else "", target))
    return refs


def load_manifest(raw, builtin=False):
    try:
        manifest = json.loads(raw)
    except (ValueError, TypeError, UnicodeError):
        return None
    if not isinstance(manifest, dict) or not identifier(manifest.get("id")):
        return None
    kinds = manifest.get("kinds")
    if not isinstance(kinds, list) or not kinds or any(not isinstance(kind, str) for kind in kinds):
        return None
    omarchy = manifest.get("omarchy")
    widget = manifest.get("barWidget")
    entry_points = manifest.get("entryPoints")
    return dict(id=manifest["id"], name=str(manifest.get("name") or manifest["id"])[:120],
                description=str(manifest.get("description") or "")[:280], builtin=builtin,
                kinds=set(kinds), clone=identifier(omarchy.get("clonedFrom")) if isinstance(omarchy, dict) else "",
                section=widget.get("defaultSection") if isinstance(widget, dict) else None,
                entry_points=entry_points if isinstance(entry_points, dict) else {},
                requires=declared_dependencies(manifest))


def read_manifest(tree, path, builtin=False):
    try:
        size = tree.file_size(path)
        if size is not None and size <= SOURCE_CAP:
            data, _ = tree.read(path)
            return load_manifest(data, builtin)
    except (OSError, ValueError):
        pass
    return None


def installed_manifests(root, relative="", builtin=False):
    tree = Tree(root)
    catalog = {}
    try:
        for path in tree.walk(relative, descend=lambda name: name.count("/") - relative.count("/") < 4):
            if manifest_file(path):
                manifest = read_manifest(tree, path, builtin)
                if manifest:
                    catalog[manifest["id"]] = manifest
    except OSError:
        pass
    return catalog


def bundled_manifests(profiles, profile, candidates, disabled):
    eligible = {path: item for path, item in candidates.items()
                if path.startswith(PLUGIN_ROOT + "/") and not item["reason"] and path not in disabled}
    tree = Tree(profile["folder"])
    catalog = {}
    for path, item in eligible.items():
        if not manifest_file(path):
            continue
        try:
            if "edit" not in item and (tree.file_size(item["source"]) or 0) > SOURCE_CAP:
                continue
            raw, _ = profiles.read_file(profile, item)
            if not raw or len(raw) > SOURCE_CAP:
                continue
            manifest = load_manifest(raw)
        except (OSError, ValueError):
            continue
        if not manifest:
            continue
        catalog[manifest["id"]] = manifest
        parent = path.rsplit("/", 1)[0]
        if path.endswith("/manifest.json") and parent != PLUGIN_ROOT:
            sources = [name for name in eligible if name.startswith(parent + "/") and name.endswith((".qml", ".js"))]
        else:
            sources = [parent + "/" + value for value in manifest["entry_points"].values()
                       if isinstance(value, str) and parent + "/" + value in eligible]
        for name in sources[:80]:
            candidate = eligible[name]
            try:
                if "edit" not in candidate and (tree.file_size(candidate["source"]) or 0) > SOURCE_CAP:
                    continue
                code, _ = profiles.read_file(profile, candidate)
                refs = CALL.findall(code) if code and len(code) <= SOURCE_CAP else []
            except (OSError, ValueError):
                continue
            for ref in refs:
                manifest["requires"].add(("plugin", ref.decode("ascii")))
    return catalog


class ShellComponents:
    def __init__(self, raw, catalog, bundled, parked, original_bar=DEFAULT_BAR, previous_bar=""):
        self.raw = raw
        try:
            self.config = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, ValueError) as error:
            raise ValueError("The profile’s shell.json must contain valid JSON before editing its plugins") from error
        if not isinstance(self.config, dict) or self.config.get("version") != 1:
            raise ValueError("Plugin controls require an Omarchy shell.json with version 1")
        self.bar = self.config.setdefault("bar", {})
        if not isinstance(self.bar, dict):
            raise ValueError("The shell bar configuration must be an object")
        self.layout = self.bar.setdefault("layout", {})
        self.plugins = self.config.setdefault("plugins", [])
        self.disabled = self.config.get("disabledPlugins", [])
        if not isinstance(self.layout, dict) or not isinstance(self.plugins, list) or not isinstance(self.disabled, list):
            raise ValueError("The shell plugin or widget configuration has an unsupported format")
        if any(not isinstance(self.layout.get(section, []), list) for section in SECTIONS):
            raise ValueError("Shell bar sections must be lists")
        self.catalog = catalog
        self.bundled = bundled
        self.parked = deepcopy(parked)
        self.original_bar = original_bar
        self.previous_bar = previous_bar
        self.rows = self.build_rows()

    def manifest(self, item):
        return self.catalog.get(item, {})

    def kind(self, item, kind):
        return kind in self.manifest(item).get("kinds", ())

    def widget_only(self, item):
        return self.manifest(item).get("kinds") == {"bar-widget"}

    def bar_id(self):
        return identifier(self.bar.get("id")) or DEFAULT_BAR

    def is_bar(self, item):
        return item in {DEFAULT_BAR, self.bar_id()} or self.kind(item, "bar")

    def alternate_bar(self):
        for item in (self.previous_bar, self.original_bar, DEFAULT_BAR):
            if item != self.bar_id() and (item == DEFAULT_BAR or self.kind(item, "bar")):
                return item
        return ""

    def widget_ids(self):
        return {entry_id(entry) for section in SECTIONS for entry in self.layout.get(section, [])} - {""}

    def plugin_enabled(self, item, placed, listed):
        if self.is_bar(item):
            return item == self.bar_id()
        return item not in self.disabled and (self.manifest(item).get("builtin") or item in placed or item in listed)

    def build_rows(self):
        placed = self.widget_ids()
        listed = {entry_id(entry) for entry in self.plugins} - {""}
        widget_ids = placed | set(self.parked) | {item for item in self.bundled if self.kind(item, "bar-widget")}
        plugin_ids = (listed | {self.bar_id(), DEFAULT_BAR} | set(self.bundled)
                      | {item for item in self.disabled if identifier(item)}
                      | {item for item in placed if self.manifest(item) and not self.widget_only(item)}
                      | {item for item in (self.original_bar, self.previous_bar) if self.kind(item, "bar")})
        plugin_ids = {item for item in plugin_ids if not self.widget_only(item) or item == self.bar_id()}
        aliases = {}
        for item, manifest in self.catalog.items():
            if manifest["clone"] and self.plugin_enabled(item, placed, listed):
                aliases.setdefault(manifest["clone"], item)

        rows = {}
        pending = [("widget", item) for item in sorted(widget_ids)] + [("plugin", item) for item in sorted(plugin_ids)]
        while pending:
            if len(rows) >= 600:
                raise ValueError("This shell configuration has too many components")
            kind, item = pending.pop()
            key = f"{kind}:{item}"
            if key in rows:
                continue
            manifest = self.manifest(item)
            enabled = (item in placed and item not in self.disabled) if kind == "widget" else self.plugin_enabled(item, placed, listed)
            reason = ""
            if kind == "plugin" and self.is_bar(item) and enabled and not self.alternate_bar():
                reason = "This is the only configured bar. Omarchy needs a bar selection."
            if kind == "plugin" and item in aliases and not enabled:
                reason = f"Provided by {self.manifest(aliases[item]).get('name', aliases[item])}"
            if not manifest and not enabled and item not in self.parked and item != DEFAULT_BAR:
                reason = "The component’s manifest is unavailable"
            dependencies = set()
            for required_kind, dependency in manifest.get("requires", ()):
                dependency = aliases.get(dependency, dependency)
                required_kind = required_kind or ("widget" if self.widget_only(dependency) else "plugin")
                if required_kind == "plugin" and self.widget_only(dependency):
                    required_kind = "widget"
                if (required_kind, dependency) != (kind, item):
                    dependencies.add((required_kind, dependency))
            if kind == "widget":
                if item in plugin_ids:
                    dependencies.add(("plugin", item))
                in_tray = any(entry_id(entry) == item for entry in self.layout.get("tray", [])) or any(
                    placement["section"] == "tray" for placement in self.parked.get(item, ()))
                tray = aliases.get("omarchy.tray") or next(
                    (candidate for candidate in sorted(widget_ids)
                     if self.manifest(candidate).get("clone") == "omarchy.tray"), "omarchy.tray")
                if in_tray and item != tray and (tray in widget_ids or tray in self.catalog):
                    dependencies.add(("widget", tray))
            pending.extend(sorted(dependencies))
            rows[key] = dict(key=key, id=item, kind=kind, name=manifest.get("name", item),
                             description=manifest.get("description", "Manifest unavailable"),
                             enabled=bool(enabled), reason=reason, bar=kind == "plugin" and self.is_bar(item),
                             dependencies=sorted(f"{role}:{dep}" for role, dep in dependencies))
        return rows

    def display_rows(self):
        return sorted(self.rows.values(), key=lambda row: (row["name"].casefold(), row["key"]))

    def plan(self, key, enabled):
        row = self.rows.get(key)
        if row is None or not isinstance(enabled, bool):
            raise ValueError("Unknown plugin or widget action")
        if row["reason"] or row["enabled"] == enabled:
            raise ValueError(row["reason"] or "This component is already in that state")
        changes = {}
        pending = [(key, enabled)]
        replacement = ""
        dependents = {}
        for target, entry in self.rows.items():
            if entry["enabled"]:
                for dependency in entry["dependencies"]:
                    dependents.setdefault(dependency, []).append(target)

        while pending:
            target, state = pending.pop()
            if target in changes:
                if changes[target] != state:
                    raise ValueError("These components require incompatible settings")
                continue
            current = self.rows[target]
            if current["reason"] and current["enabled"] != state:
                raise ValueError(f"{current['name']}: {current['reason']}")
            changes[target] = state
            if current["kind"] == "plugin" and self.is_bar(current["id"]):
                proposed = current["id"] if state else self.alternate_bar()
                if not proposed or (replacement and replacement != proposed):
                    raise ValueError("These components require different active bars")
                replacement = proposed
                losing = f"plugin:{self.bar_id()}"
                gaining = f"plugin:{replacement}"
                if gaining != losing:
                    if changes.get(losing) is True or changes.get(gaining) is False:
                        raise ValueError("These components require different active bars")
                    changes[losing] = False
                    changes[gaining] = True
                    pending.extend((dependent, False) for dependent in dependents.get(losing, ()))
                    pending.extend((dep, True) for dep in self.rows[gaining]["dependencies"]
                                   if not self.rows[dep]["enabled"] or dep == losing)
            if state:
                pending.extend((dep, True) for dep in current["dependencies"]
                               if not self.rows[dep]["enabled"] or changes.get(dep) is False)
            else:
                pending.extend((dependent, False) for dependent in dependents.get(target, ()))

        related = [self.rows[target] | {"target": state} for target, state in changes.items()
                   if target != key and self.rows[target]["enabled"] != state]
        return dict(key=key, enabled=enabled, changes=list(changes.items()), bar=replacement, related=related)

    def set_disabled(self, item, disabled):
        records = [value for value in self.config.get("disabledPlugins", []) if value != item]
        if disabled:
            records.append(item)
        if records:
            self.config["disabledPlugins"] = records
        else:
            self.config.pop("disabledPlugins", None)

    def ensure_listed(self, item):
        if not any(entry_id(entry) == item for entry in self.plugins):
            self.plugins.append({"id": item})

    def apply(self, plan):
        for enabled in (False, True):
            keys = [key for key, state in plan["changes"] if state == enabled
                    and not (plan["bar"] and self.rows[key]["kind"] == "plugin" and self.is_bar(self.rows[key]["id"]))]
            self.apply_changes(keys, enabled)
        if plan["bar"]:
            self.previous_bar = self.bar_id()
            self.bar["id"] = plan["bar"]

    def apply_changes(self, keys, enabled):
        widgets = {self.rows[key]["id"] for key in keys if self.rows[key]["kind"] == "widget"}
        plugins = [self.rows[key]["id"] for key in keys if self.rows[key]["kind"] == "plugin"]
        if not enabled:
            for item in widgets:
                self.parked.pop(item, None)
            for section in SECTIONS:
                entries = self.layout.get(section, [])
                for index, entry in enumerate(entries):
                    item = entry_id(entry)
                    if item in widgets:
                        previous = entry_id(entries[index - 1]) if index else ""
                        following = entry_id(entries[index + 1]) if index + 1 < len(entries) else ""
                        self.parked.setdefault(item, []).append(dict(section=section, index=index, entry=entry,
                                                                    previous=previous, following=following))
                if section in self.layout:
                    self.layout[section] = [entry for entry in entries if entry_id(entry) not in widgets]
            for item in sorted(widgets - set(plugins)):
                plugin = self.rows.get(f"plugin:{item}")
                if plugin and plugin["enabled"] and not self.manifest(item).get("builtin"):
                    self.ensure_listed(item)
        for item in plugins:
            if self.is_bar(item):
                if enabled:
                    self.bar["id"] = item
            else:
                self.set_disabled(item, not enabled)
                if enabled:
                    if not self.manifest(item).get("builtin"):
                        self.ensure_listed(item)
        if enabled:
            positions = []
            for item in sorted(widgets):
                section = self.manifest(item).get("section")
                section = section if section in SECTIONS and section != "center" else "centerEnd"
                self.set_disabled(item, False)
                parked = self.parked.pop(item, None)
                if item not in self.widget_ids():
                    positions.extend(parked or [dict(section=section, index=len(self.layout.get(section, [])),
                                                     entry={"id": item})])
            for position in sorted(positions, key=lambda entry: (entry["section"], entry["index"])):
                entries = self.layout.setdefault(position["section"], [])
                neighbors = [entry_id(entry) for entry in entries]
                index = position["index"]
                if position.get("following") and position["following"] in neighbors:
                    index = neighbors.index(position["following"])
                elif position.get("previous") and position["previous"] in neighbors:
                    index = neighbors.index(position["previous"]) + 1
                entries.insert(index, position["entry"])
    def serialize(self):
        return (json.dumps(self.config, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode()

    def rebuild(self):
        return ShellComponents(self.serialize(), self.catalog, self.bundled, self.parked,
                               self.original_bar, self.previous_bar)

    def reset(self, original, category):
        """Restore one category, then resolve dependency changes for confirmation."""
        if category not in ("plugin", "widget"):
            raise ValueError("Choose Plugins or Widgets to restore defaults")
        baseline = ShellComponents(original, self.catalog, self.bundled, {}, self.original_bar)
        candidate = self.rebuild()
        if category == "plugin":
            candidate.config["plugins"][:] = deepcopy(baseline.plugins)
            if "id" in baseline.bar:
                candidate.bar["id"] = baseline.bar["id"]
            else:
                candidate.bar.pop("id", None)
            candidate.previous_bar = ""
        else:
            for section in SECTIONS:
                if section in baseline.layout:
                    candidate.layout[section] = deepcopy(baseline.layout[section])
                else:
                    candidate.layout.pop(section, None)
            candidate.parked.clear()

        ids = {entry for entry in (*self.disabled, *baseline.disabled) if identifier(entry)}
        for item in sorted(ids):
            is_widget = self.widget_only(item) or (
                not self.manifest(item) and item in self.widget_ids() | baseline.widget_ids())
            if is_widget == (category == "widget"):
                candidate.set_disabled(item, item in baseline.disabled)

        if category == "plugin":
            # A dual-role plugin can be active solely through its widget entry.
            for item in sorted(self.widget_ids() | baseline.widget_ids()):
                row = baseline.rows.get(f"plugin:{item}")
                if self.manifest(item) and not self.widget_only(item):
                    active = bool(row and row["enabled"])
                    candidate.set_disabled(item, not active)
                    if active and not self.manifest(item).get("builtin") and item not in candidate.widget_ids():
                        candidate.ensure_listed(item)
        else:
            for item in sorted(self.widget_ids() | baseline.widget_ids()):
                entry = baseline.rows.get(f"widget:{item}")
                if entry and entry["enabled"]:
                    candidate.set_disabled(item, False)
                plugin = self.rows.get(f"plugin:{item}")
                if plugin and plugin["enabled"] and not self.manifest(item).get("builtin") and item not in candidate.widget_ids():
                    candidate.ensure_listed(item)

        candidate = candidate.rebuild()
        seen = set()
        while True:
            # Leave any pre-existing broken dependency alone. Resolve only requirements affected by this reset.
            pending = next(((key, dep) for key, row in candidate.rows.items() if row["enabled"]
                            for dep in row["dependencies"] if not candidate.rows[dep]["enabled"]
                            and (not self.rows.get(key, {}).get("enabled") or
                                 self.rows.get(dep, {}).get("enabled") or
                                 dep not in self.rows[key]["dependencies"])), None)
            if not pending:
                break
            key, dep = pending
            if pending in seen:
                raise ValueError("The profile defaults contain conflicting component dependencies")
            seen.add(pending)
            if candidate.rows[key]["kind"] == category:
                plan = candidate.plan(dep, True)
            else:
                plan = candidate.plan(key, False)
            candidate.apply(plan)
            candidate = candidate.rebuild()

        related = []
        for key in sorted(self.rows.keys() | candidate.rows.keys()):
            old, new = self.rows.get(key, {}), candidate.rows.get(key, {})
            target = bool(new.get("enabled"))
            if bool(old.get("enabled")) != target:
                related.append((new or old) | {"target": target})
        return candidate, related

    def token(self, plan, profile, source):
        encoded = json.dumps([profile, source, digest(self.raw), self.display_rows(), self.parked, self.previous_bar, plan],
                             sort_keys=True).encode()
        return digest(encoded)

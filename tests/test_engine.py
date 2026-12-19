import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

from engine import Engine
from files import Tree, digest
from storage import Storage, write_json


class EngineTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.home = self.root / "home"
        self.home.mkdir()
        self.data = self.root / "data"
        self.legacy = self.root / "legacy"
        self.repo = self.root / "repo"
        self.repo.mkdir()
        self.engine = self.open()

    def open(self):
        return Engine(Storage(self.data, [self.legacy]), self.home)

    @staticmethod
    def write(root, path, value, mode=0o600):
        target = root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(value)
        target.chmod(mode)
        return target

    def run_command(self, command, **args):
        return self.engine.command(command, args)

    def import_profile(self, name="Orbit"):
        return self.run_command("folder", source=str(self.repo), name=name)["id"]

    def plan(self, pid, mode="switch"):
        result = self.run_command("preview", mode=mode, id=pid)
        return result, {row["path"]: row for row in result["files"]}

    def apply(self, plan, *paths):
        return self.run_command("apply", mode=plan["mode"], id=plan["id"],
                                token=plan["token"], paths=paths)

    def setup_themes(self):
        desktop = self.engine.desktop
        desktop.omarchy = True
        desktop.theme_set = ["omarchy-fixture", "theme", "set"]
        desktop.root = self.root / "native"
        (desktop.root / "themes" / "catppuccin").mkdir(parents=True)
        name = self.write(self.home, ".local/state/omarchy/current/theme.name", "catppuccin")

        def activate(theme):
            name.write_text(theme)
            return ""

        return desktop, activate

    def test_nested_theme_preview_activation_restore_and_redo(self):
        desktop, activate = self.setup_themes()
        colors = 'background = "#112233"\nforeground = "#ffffff"\n'
        self.write(self.repo, "variant/theme/colors.toml", colors)
        self.write(self.repo, "variant/theme/backgrounds/wall.png", "wall")
        self.write(self.repo, "variant/theme/hyprland.lua", "untrusted code")
        self.write(self.repo, "install.sh", "untrusted installer", 0o700)
        profile = self.import_profile("Omarchy Solitude Theme")
        row = self.run_command("overview")["profiles"][0]
        self.assertEqual(row["content"], "omarchy-theme")
        self.assertTrue(row["ready"])
        self.assertFalse(row["installed"])
        plan, files = self.plan(profile)
        slug = plan["theme"]["slug"]
        scope = ".config/omarchy/themes/" + slug
        self.assertEqual(set(files), {scope + "/colors.toml", scope + "/backgrounds/wall.png"})
        with self.assertRaisesRegex(ValueError, "Select every change"):
            self.apply(plan, scope + "/colors.toml")
        with patch.object(desktop, "activate_theme", side_effect=activate):
            self.apply(plan, *files)
            self.assertEqual((self.home / scope / "colors.toml").read_text(), colors)
            row = self.run_command("overview")["profiles"][0]
            self.assertTrue(row["installed"] and row["active"])
            self.assertIsNone(self.run_command("overview")["active"])
            backup = self.run_command("overview")["backups"][0]["id"]
            undo, files = self.plan(backup, "restore")
            self.apply(undo, *files)
            self.assertEqual(desktop.current_theme(), "catppuccin")
            self.assertFalse((self.home / scope).exists())
            redo, files = self.plan(self.run_command("overview")["backups"][0]["id"], "restore")
            self.apply(redo, *files)
            self.assertEqual(desktop.current_theme(), slug)

    def test_theme_errors_explain_blocker_and_native_failure_rolls_back(self):
        desktop, activate = self.setup_themes()
        source = self.write(self.repo, "colors.toml", 'background = "black"\n')
        invalid = self.import_profile("Invalid")
        blocked, _ = self.plan(invalid)
        self.assertIn("six-digit hex color", blocked["issue"])
        source.write_text('background = "#112233"\nforeground = "#ffffff"\n')
        profile = self.import_profile()
        plan, files = self.plan(profile)
        slug = plan["theme"]["slug"]

        def fail_after_selecting(theme):
            activate(theme)
            if theme == slug:
                raise ValueError("native switch failed")
            return ""

        with patch.object(desktop, "activate_theme", side_effect=fail_after_selecting):
            with self.assertRaisesRegex(ValueError, "native switch failed"):
                self.apply(plan, *files)
        self.assertEqual(desktop.current_theme(), "catppuccin")
        self.assertFalse((self.home / ".config/omarchy/themes" / slug).exists())
        self.assertFalse(self.engine.store.journal.exists())

    def test_theme_can_use_native_bar_and_restore_the_custom_layout(self):
        desktop, activate = self.setup_themes()
        shell = ".config/omarchy/shell.json"
        denon = {"version": 1, "bar": {"id": "denon.shell", "position": "left"},
                 "disabledPlugins": ["omarchy.menu", "omarchy.notifications"], "idle": {"lock": 99}}
        original = self.write(self.home, shell, json.dumps(denon))
        native = {"bar": {"position": "top", "layout": {"left": [{"id": "omarchy.menu"}]}}}
        self.write(desktop.root, "config/omarchy/shell.json", json.dumps(native))
        self.write(self.repo, "colors.toml", 'background = "#112233"\nforeground = "#ffffff"\n')
        self.write(self.repo, "shell.toml", '[bar]\nbackground = "#112233"\n')
        profile = self.import_profile()
        plan, rows = self.plan(profile, "activate")
        self.assertTrue(rows[shell]["optional"] and rows[shell]["selected"])
        with patch.object(desktop, "activate_theme", side_effect=activate) as apply_theme:
            self.apply(plan, *(path for path, row in rows.items() if row["selected"] and path != shell))
            self.assertEqual(json.loads(original.read_text()), denon)
            self.assertEqual(apply_theme.call_count, 1)
            plan, rows = self.plan(profile, "activate")
            self.apply(plan, shell)
            stock = json.loads(original.read_text())
            self.assertEqual(stock["bar"], native["bar"])
            self.assertEqual(stock["idle"], denon["idle"])
            self.assertEqual(stock["disabledPlugins"], ["omarchy.notifications"])
            backup = self.engine.store.state()["automatic_history"][0]
            restore, _ = self.plan(backup, "restore")
            self.apply(restore, shell)
            self.assertEqual(json.loads(original.read_text()), denon)
            self.assertEqual(apply_theme.call_count, 1)

    def test_foreign_hyprland_on_omarchy_exposes_standalone_config_only(self):
        self.setup_themes()
        wm = ".config/hypr/hyprland.lua"
        current = self.write(self.home, wm, 'require("default.hypr.omarchy")')
        self.write(self.repo, "Wrapper/Files/" + wm, "foreign")
        self.write(self.repo, "Wrapper/Files/.config/fastfetch/config.jsonc", "{}")
        profile = self.import_profile()
        plan, files = self.plan(profile)
        self.assertIn("replaces Omarchy", plan["notice"])
        self.assertFalse(files[wm]["selectable"])
        self.apply(plan, ".config/fastfetch/config.jsonc")
        self.assertEqual(current.read_text(), 'require("default.hypr.omarchy")')

    def test_config_reload_failure_restores_original_and_reloads_it(self):
        path = ".config/hypr/desktop.lua"
        current = self.write(self.home, path, "before")
        self.write(self.repo, "hypr/desktop.lua", "after")
        plan, _ = self.plan(self.import_profile())
        observed = []

        def reload(paths, verify=True):
            observed.append((current.read_text(), list(paths), verify))
            if verify:
                raise ValueError("Hyprland rejected the configuration")
            return ""

        with patch.object(self.engine.desktop, "reload", side_effect=reload):
            with self.assertRaisesRegex(ValueError, "Hyprland rejected"):
                self.apply(plan, path)
        self.assertEqual(observed, [("after", [path], True), ("before", [path], False)])

    def test_full_switch_replaces_departing_profile_files_and_restores_originals(self):
        shared = ".config/fastfetch/config.jsonc"
        added = ".config/qt6ct/theme.conf"
        unrelated = ".config/other/config"
        self.write(self.home, shared, "original")
        self.write(self.home, unrelated, "keep")
        self.write(self.repo, "nested/.config/fastfetch/config.jsonc", "first")
        self.write(self.repo, "nested/" + added, "owned by first")
        first = self.import_profile("First")
        plan, rows = self.plan(first, "activate")
        self.assertTrue(rows[shared]["selected"])
        with self.assertRaisesRegex(ValueError, "every profile change"):
            self.apply(plan, shared)
        self.run_command("switch", id=first)
        self.assertEqual((self.home / added).read_text(), "owned by first")
        second_repo = self.root / "second"
        target = ".config/btop/btop.conf"
        self.write(second_repo, target, "second")
        second = self.run_command("folder", name="Second", source=str(second_repo))["id"]
        plan, rows = self.plan(second, "activate")
        self.assertTrue(rows[shared]["departing"] and rows[added]["departing"])
        self.assertEqual(rows[added]["status"], "Remove")
        self.apply(plan, *(path for path, row in rows.items() if row["selectable"]))
        self.assertEqual((self.home / shared).read_text(), "original")
        self.assertFalse((self.home / added).exists())
        self.assertEqual((self.home / unrelated).read_text(), "keep")
        backup = self.engine.store.state()["automatic_history"][0]
        undo, rows = self.plan(backup, "restore")
        self.apply(undo, *(path for path, row in rows.items() if row["selectable"]))
        self.assertEqual((self.home / shared).read_text(), "first")
        self.assertEqual((self.home / added).read_text(), "owned by first")
        self.assertFalse((self.home / target).exists())

    def test_full_switch_resolves_declared_dependencies_before_writing(self):
        self.write(self.repo, "fastfetch/config.jsonc", "{}")
        self.write(self.repo, "dotfiles.toml", '[dependencies]\npackages = ["example-package"]\n')
        profile = self.import_profile()
        expected = ".config/fastfetch/config.jsonc"
        with patch.object(self.engine.desktop, "dependency_plan", side_effect=[
            (["example-package"], [], []), (["example-package"], [], []),
            (["example-package"], [], []), ([], [], []),
        ]) as dependencies, patch.object(self.engine.desktop, "install_dependencies") as install:
            plan, _ = self.plan(profile, "activate")
            self.assertEqual(plan["packages"], ["example-package"])
            with self.assertRaisesRegex(ValueError, "Approve the listed dependencies"):
                self.apply(plan, expected)
            self.assertFalse((self.home / expected).exists())
            install.assert_not_called()
            self.run_command("apply", mode="activate", id=profile, token=plan["token"], paths=[expected],
                             installDependencies=True)
            install.assert_called_once_with(["example-package"], [])
            self.assertEqual(dependencies.call_args.args[0], {"example-package"})
        self.assertEqual((self.home / expected).read_text(), "{}")

    def test_blocked_destination_prevents_full_switch(self):
        outside = self.write(self.root, "external", "outside")
        blocked = self.home / ".config/fastfetch/link.jsonc"
        blocked.parent.mkdir(parents=True)
        blocked.symlink_to(outside)
        self.write(self.repo, "fastfetch/link.jsonc", "incoming")
        self.write(self.repo, "fastfetch/config.jsonc", "incoming")
        profile = self.import_profile()
        with self.assertRaisesRegex(ValueError, "cannot be changed"):
            self.run_command("switch", id=profile)
        self.assertFalse((blocked.parent / "config.jsonc").exists())
        self.assertEqual(outside.read_text(), "outside")

    def test_plugin_controls_stage_dependencies_and_restore_widget_settings(self):
        path = ".config/omarchy/shell.json"
        provider = "example.provider"
        widget = "example.widget"
        placement = {"id": widget, "settings": {"format": "compact"}}
        layout = {"left": [{"id": "omarchy.workspaces"}, placement]}
        original = {"version": 1, "bar": {"layout": layout}, "plugins": [{"id": provider, "colour": "blue"}]}
        source = self.write(self.repo, "omarchy/shell.json", json.dumps(original))
        for name, kinds in ((provider, ["menu"]), (widget, ["bar-widget"])):
            self.write(self.repo, f"omarchy/plugins/{name}/manifest.json",
                       json.dumps({"id": name, "name": name, "kinds": kinds, "schemaVersion": 1}))
        self.write(self.repo, f"omarchy/plugins/{widget}/Widget.qml",
                   'Item { function activate() { shell.summon("example.provider") } }')
        pid = self.import_profile()
        list_args = {"id": pid}

        def plan(key, enabled):
            return self.run_command("plugin-plan", id=pid, key=key, enabled=enabled)

        def apply(change):
            return self.run_command("plugin-apply", **{key: change[key] for key in ("id", "key", "enabled", "token")})

        catalog = self.run_command("plugin-list", **list_args)
        self.assertFalse(catalog["live"])
        widget_key, plugin_key = f"widget:{widget}", f"plugin:{provider}"
        change = plan(plugin_key, False)
        self.assertEqual([row["key"] for row in change["related"]], [widget_key])
        self.assertTrue(next(row for row in self.run_command("plugin-list", **list_args)["rows"]
                             if row["key"] == widget_key)["enabled"])
        apply(change)
        self.assertFalse((self.home / path).exists())
        self.assertEqual(json.loads(source.read_text()), original)
        self.run_command("switch", id=pid)

        current = json.loads((self.home / path).read_text())
        self.assertIn(provider, current["disabledPlugins"])
        self.assertEqual(current["plugins"], original["plugins"])
        self.assertEqual(current["bar"]["layout"]["left"], layout["left"][:1])
        change = plan(widget_key, True)
        self.assertEqual([row["key"] for row in change["related"]], [plugin_key])
        current["bar"]["margin"] = 12
        self.write(self.home, path, json.dumps(current))
        with self.assertRaisesRegex(ValueError, "configuration changed"):
            apply(change)
        self.assertTrue(apply(plan(widget_key, True))["live"])
        current = json.loads((self.home / path).read_text())
        self.assertEqual(current["bar"]["layout"], layout)
        self.assertEqual(current["bar"]["margin"], 12)
        self.assertNotIn(provider, current.get("disabledPlugins", []))
        backup = self.run_command("overview")["backups"][0]
        self.assertIn("Before changing plugins", backup["name"])
        self.run_command("verify", id=backup["id"])

    def test_bar_switch_is_reversible_and_defaults_are_scoped_by_tab(self):
        path = ".config/omarchy/shell.json"
        bar = "example.bar"
        widget = "example.clock"
        plugin = "example.menu"
        placement = {"id": widget, "settings": {"seconds": True}}
        defaults = {"version": 1, "bar": {"id": bar, "layout": {"center": [placement]}},
                    "plugins": [{"id": plugin, "options": {"style": "compact"}}]}
        self.write(self.repo, "omarchy/shell.json", json.dumps(defaults))
        for name, kind in ((bar, "bar"), (widget, "bar-widget"), (plugin, "menu")):
            self.write(self.repo, f"omarchy/plugins/{name}/manifest.json",
                       json.dumps({"id": name, "kinds": [kind]}))
        pid = self.import_profile()
        self.run_command("switch", id=pid)
        target = self.home / path

        def change(**args):
            plan = self.run_command("plugin-plan", id=pid, **args)
            self.assertTrue(plan["token"])
            return self.run_command("plugin-apply", id=pid, token=plan["token"], **args)

        change(key="plugin:omarchy.bar", enabled=True)
        self.assertEqual(json.loads(target.read_text())["bar"]["id"], "omarchy.bar")
        change(key="plugin:omarchy.bar", enabled=False)
        self.assertEqual(json.loads(target.read_text())["bar"]["id"], bar)
        change(key="plugin:omarchy.bar", enabled=True)
        change(key=f"plugin:{plugin}", enabled=False)
        change(key=f"widget:{widget}", enabled=False)
        edited = json.loads(target.read_text())
        edited["bar"]["fontScale"] = 1.1
        edited["idle"] = {"lock": 600}
        target.write_text(json.dumps(edited))
        before_reset = target.read_bytes()
        self.run_command("plugin-plan", id=pid, category="plugin")
        self.assertEqual(target.read_bytes(), before_reset)
        change(category="plugin")
        restored = json.loads(target.read_text())
        self.assertEqual(restored["bar"]["id"], bar)
        self.assertEqual(restored["plugins"], defaults["plugins"])
        self.assertEqual(restored["bar"]["layout"]["center"], [])
        self.assertNotIn(plugin, restored.get("disabledPlugins", []))
        change(key=f"plugin:{plugin}", enabled=False)
        change(category="widget")
        restored = json.loads(target.read_text())
        self.assertEqual(restored["bar"]["layout"], defaults["bar"]["layout"])
        self.assertEqual(restored["bar"]["fontScale"], 1.1)
        self.assertEqual(restored["idle"], {"lock": 600})
        self.assertIn(plugin, restored["disabledPlugins"])
        self.assertNotIn("token", self.run_command("plugin-plan", id=pid, category="widget"))

    def test_home_usage_counts_eligible_profile_files_and_saved_profile_edits(self):
        self.write(self.repo, "hypr/main.lua", "initial")
        self.write(self.repo, "hypr/ignored.lua", "disabled")
        self.write(self.repo, "hypr/monitors.lua", "protected")
        self.write(self.repo, "fastfetch/config.jsonc", "{}")
        pid = self.import_profile()
        self.assertIsNone(self.run_command("home-usage")["storage"])
        self.run_command("enabled", id=pid, path=".config/hypr/ignored.lua", enabled=False)
        self.run_command("switch", id=pid)
        path = ".config/hypr/main.lua"
        edit = self.run_command("edit-file", id=pid, path=path)
        self.run_command("save-file", id=pid, path=path, token=edit["token"], text="updated profile")
        usage = self.run_command("home-usage")
        self.assertEqual(usage["id"], pid)
        self.assertEqual(usage["storage"], len(b"updated profile") + len(b"{}"))
        self.assertEqual({row["path"] for row in usage["files"] if row["managed"]},
                         {path, ".config/fastfetch/config.jsonc"})

    def test_live_editor_preserves_format_permissions_and_recovery(self):
        path = ".config/hypr/editor.lua"
        file = self.write(self.home, path, "", mode=0o640)
        original = b"\xef\xbb\xbfreturn {\r\n  gaps = 5\r\n}\r\n"
        file.write_bytes(original)
        document = self.run_command("edit-file", path=path)
        self.assertEqual(document["text"], "return {\n  gaps = 5\n}\n")
        self.run_command("save-file", path=path, token=document["token"], text=document["text"].replace("5", "8"))
        self.assertEqual(file.read_bytes(), original.replace(b"5", b"8"))
        self.assertEqual(file.stat().st_mode & 0o777, 0o640)
        backup = self.run_command("overview")["backups"][0]
        self.run_command("verify", id=backup["id"])
        plan, rows = self.plan(backup["id"], "restore")
        self.assertIn(path, rows)
        self.apply(plan, path)
        self.assertEqual(file.read_bytes(), original)

    def test_automatic_retention_keeps_three_and_preserves_shared_backup_objects(self):
        path = ".config/hypr/desktop.lua"
        live = self.write(self.home, path, "version 0")
        self.run_command("backup", name="Keep manually", profile="@live")
        manual = self.run_command("overview")["backups"][0]["id"]
        profile = self.run_command("create", name="Reusable config", capture=True)["id"]
        editor = self.run_command("edit-file", id=profile, path=path)
        self.run_command("save-file", id=profile, path=path, token=editor["token"], text="version 1")
        folder = self.legacy / "snapshots/legacy-retained"
        folder.mkdir(parents=True)
        write_json(folder / "snapshot.json", dict(label="Legacy backup", created="2025-01-01T00:00:00", entries=[]))

        for version in range(1, 7):
            editor = self.run_command("edit-file", path=path)
            self.run_command("save-file", path=path, token=editor["token"], text=f"version {version}")
            recent = self.run_command("overview")["backups"]
            self.assertEqual(sum(row.get("automatic", False) for row in recent), min(version, 3))
        self.assertEqual(live.read_text(), "version 6")
        history = self.engine.store.state()["automatic_history"]
        stored = [self.engine.store.backup(sid)["entries"][path] for sid in history]
        self.assertEqual([self.engine.store.blob(record)[0] for record in stored],
                         [b"version 5", b"version 4", b"version 3"])
        self.run_command("verify", id=manual)
        self.assertIn("legacy-retained", {row["id"] for row in recent})
        self.assertEqual(self.run_command("edit-file", id=profile, path=path)["text"], "version 1")
        self.assertFalse((self.data / "objects" / digest(b"version 2")).exists())

    def test_retention_migrates_existing_automatic_backups_after_a_successful_change(self):
        path = ".config/hypr/desktop.lua"
        self.write(self.home, path, "local")
        store = self.engine.store
        old = []
        for day in (2, 1, 4, 3):
            meta = store.snapshot(f"Previous change {day}", {path: store.put(str(day).encode(), 0o600)}, automatic=True)
            meta.pop("rolling")
            meta["created"] = f"2025-01-0{day}T00:00:00+00:00"
            write_json(self.data / "backups" / (meta["id"] + ".json"), meta)
            old.append((day, meta["id"]))

        editor = self.run_command("edit-file", path=path)
        original = Tree.write

        def fail_live_write(tree, relative, *args):
            if tree.root == self.home and relative == path:
                raise PermissionError("injected failure")
            return original(tree, relative, *args)

        with patch.object(Tree, "write", fail_live_write):
            with self.assertRaisesRegex(PermissionError, "injected"):
                self.run_command("save-file", path=path, token=editor["token"], text="attempt")
        self.assertEqual(len(self.run_command("overview")["backups"]), 5)
        self.assertNotIn("automatic_history", store.state())

        self.run_command("save-file", path=path, token=editor["token"], text="successful change")
        history = store.state()["automatic_history"]
        self.assertEqual(history[1:], [sid for _, sid in sorted(old, reverse=True)[:2]])
        self.assertEqual({row["id"] for row in self.run_command("overview")["backups"]}, set(history))

    def test_retention_finishes_when_a_committed_transaction_is_recovered(self):
        path = ".config/hypr/desktop.lua"
        live = self.write(self.home, path, "start")
        for text in ("one", "two", "three"):
            editor = self.run_command("edit-file", path=path)
            self.run_command("save-file", path=path, token=editor["token"], text=text)

        editor = self.run_command("edit-file", path=path)
        with patch.object(self.engine.transaction, "clear", side_effect=OSError("simulated interruption")):
            with self.assertRaisesRegex(OSError, "simulated"):
                self.run_command("save-file", path=path, token=editor["token"], text="four")
        self.assertTrue(self.engine.store.journal.exists())
        self.assertEqual(len(self.engine.store.summaries()), 4)

        self.engine = self.open()
        self.assertEqual(len(self.run_command("overview")["backups"]), 3)
        self.assertFalse(self.engine.store.journal.exists())
        self.assertEqual(live.read_text(), "four")

    def test_direct_switch_backs_up_local_edits_and_skips_blocked_files(self):
        path = ".config/hypr/editor.lua"
        live = self.write(self.home, path, "local edit", mode=0o640)
        protected = self.write(self.home, ".config/hypr/monitors.lua", "local monitor")
        blocked = self.home / ".config/hypr/blocked.lua"
        blocked.symlink_to(self.root / "missing")
        self.write(self.repo, "hypr/editor.lua", "profile contents")
        self.write(self.repo, "hypr/monitors.lua", "profile monitor")
        self.write(self.repo, "hypr/blocked.lua", "profile file")
        pid = self.import_profile()

        result = self.run_command("switch", id=pid, overlay=True)
        self.assertIn("1 file skipped", result["message"])
        self.assertEqual(live.read_text(), "profile contents")
        self.assertEqual(live.stat().st_mode & 0o777, 0o640)
        self.assertEqual(protected.read_text(), "local monitor")
        self.assertTrue(blocked.is_symlink())
        index = self.run_command("overview")
        self.assertEqual(index["active"], pid)
        backup = self.engine.store.backup(index["backups"][0]["id"])
        self.assertEqual(list(backup["entries"]), [path])
        self.assertEqual(self.engine.store.blob(backup["entries"][path]), (b"local edit", 0o640))

    def test_switching_back_restores_each_working_copy_and_preserves_original_stock(self):
        path = ".config/hypr/desktop.lua"
        live = self.write(self.home, path, "original stock")
        stock = self.run_command("stock", name="Stock")["id"]
        self.run_command("switch", id=stock)
        live.write_text("my stock edits")
        self.write(self.repo, "hypr/desktop.lua", "imported original")
        other = self.import_profile()
        self.run_command("switch", id=other)
        self.assertEqual(live.read_text(), "imported original")
        live.write_text("my imported edits")

        self.engine = self.open()
        self.run_command("switch", id=stock)
        self.assertEqual(live.read_text(), "my stock edits")
        self.run_command("switch", id=other)
        self.assertEqual(live.read_text(), "my imported edits")

        original, rows = self.plan(stock, "stock")
        self.assertEqual(rows[path]["status"], "Modify")
        diff = self.run_command("diff", id=stock, mode="stock", path=path)
        self.assertIn("original&nbsp;stock", diff["right"])
        self.apply(original, path)
        self.assertEqual(live.read_text(), "original stock")
        self.run_command("switch", id=other)
        self.run_command("switch", id=stock)
        self.assertEqual(live.read_text(), "my stock edits")
        self.assertEqual((self.data / "profiles" / stock / "repo" / path).read_text(), "original stock")

    def test_backup_restore_keeps_the_owner_of_files_with_local_edits(self):
        path = ".config/hypr/desktop.lua"
        live = self.write(self.home, path, "original")
        first = self.run_command("create", name="First", capture=True)["id"]
        self.run_command("switch", id=first)
        live.write_text("first edit")
        self.write(self.repo, "hypr/desktop.lua", "other")
        second = self.import_profile()
        self.run_command("switch", id=second)
        backup = self.run_command("overview")["backups"][0]
        restore, _ = self.plan(backup["id"], "restore")
        self.apply(restore, path)
        self.assertEqual(live.read_text(), "first edit")
        self.assertEqual(self.engine.store.state()["owners"][path], first)

        live.write_text("second edit")
        self.run_command("switch", id=second)
        self.run_command("switch", id=first)
        self.assertEqual(live.read_text(), "second edit")

    def test_departing_edits_are_saved_by_a_switch_that_needs_no_writes(self):
        path = ".config/hypr/desktop.lua"
        live = self.write(self.home, path, "first")
        first = self.run_command("create", name="First", capture=True)["id"]
        self.run_command("switch", id=first)
        live.write_text("second")
        self.write(self.repo, "hypr/desktop.lua", "second")
        second = self.import_profile()
        result = self.run_command("switch", id=second)
        edit = self.engine.store.state()["file_edits"][first][path]
        self.assertEqual(self.engine.store.blob(edit["object"])[0], b"second")
        self.assertIn("Saved edits to 1 file", result["message"])

    def test_failed_switch_does_not_commit_departing_profile_edits(self):
        path = ".config/hypr/desktop.lua"
        live = self.write(self.home, path, "first")
        first = self.run_command("create", name="First", capture=True)["id"]
        self.run_command("switch", id=first)
        live.write_text("my draft")
        self.write(self.repo, "hypr/desktop.lua", "other")
        second = self.import_profile()
        write = Tree.write

        def fail_live_write(tree, relative, *args):
            if tree.root == self.home and relative == path:
                raise PermissionError("injected write failure")
            return write(tree, relative, *args)

        with patch.object(Tree, "write", fail_live_write):
            with self.assertRaisesRegex(PermissionError, "injected"):
                self.run_command("switch", id=second)
        self.assertEqual(live.read_text(), "my draft")
        state = self.engine.store.state()
        self.assertEqual(state["active"], first)
        self.assertNotIn(first, state["file_edits"])
        self.run_command("switch", id=second)
        self.run_command("switch", id=first)
        self.assertEqual(live.read_text(), "my draft")

    def test_live_editor_rejects_newer_content_protection_and_binary_files(self):
        path = ".config/hypr/editor.lua"
        file = self.write(self.home, path, "saved")
        document = self.run_command("edit-file", path=path)
        file.write_text("external change")
        with self.assertRaisesRegex(ValueError, "changed after you opened"):
            self.run_command("save-file", path=path, token=document["token"], text="draft")
        self.assertEqual(file.read_text(), "external change")
        self.assertEqual(self.run_command("overview")["backups"], [])
        self.write(self.home, ".config/foot/foot.ini", "protected")
        with self.assertRaisesRegex(ValueError, "Protected"):
            self.run_command("edit-file", path=".config/foot/foot.ini")
        file.write_bytes(b"\xff")
        with self.assertRaisesRegex(ValueError, "UTF-8"):
            self.run_command("edit-file", path=path)
        file.unlink()
        file.symlink_to(self.root / "elsewhere")
        with self.assertRaisesRegex(ValueError, "regular file"):
            self.run_command("edit-file", path=path)

    def test_legacy_profile_edit_is_used_for_diff_export_switch_and_backup_cleanup(self):
        folder = self.legacy / "profiles/orbit"
        source = self.write(folder, "repo/hypr/editor.lua", "original")
        path = ".config/hypr/editor.lua"
        write_json(folder / "profile.json", dict(name="Orbit", repo="repo",
                                                  mappings=[dict(source="hypr", destination=".config/hypr")]))
        live = self.write(self.home, path, "live")
        backup = self.run_command("backup", name="Baseline", profile="@live")
        self.assertTrue(backup["refresh"])
        sid = self.run_command("overview")["backups"][0]["id"]
        document = self.run_command("edit-file", id="orbit", path=path)
        self.run_command("save-file", id="orbit", path=path, token=document["token"], text="profile edit")
        self.assertEqual(source.read_text(), "original")
        self.assertEqual(live.read_text(), "live")
        self.run_command("deleteBackup", id=sid)
        self.engine = self.open()
        diff = self.run_command("diff", id="orbit", path=path)
        self.assertIn("profile&nbsp;edit", diff["right"])
        export = self.root / "export"
        self.run_command("export", id="orbit", destination=str(export))
        self.assertEqual((export / "files" / path).read_text(), "profile edit")
        plan, rows = self.plan("orbit")
        self.assertEqual(rows[path]["status"], "Conflict")
        self.apply(plan, path)
        self.assertEqual(live.read_text(), "profile edit")

    def test_discovery_and_legacy_stock_mappings(self):
        folder = self.legacy / "profiles/stock-demo"
        self.write(folder, "captured/.config/hypr/desktop.lua", "original")
        self.write(folder, "captured/.config/Codex/private.json", "private")
        self.write(folder, "captured/.config/systemd/user/battery.service", "service")
        write_json(folder / "profile.json", dict(name="Stock", repo="captured", kind="stock",
                                                  mappings=[dict(source=".config", destination=".config")]))
        write_json(self.legacy / "state.json", dict(last_profile="stock-demo", active_destinations=[".config"]))
        partial = self.legacy / "profiles/stock-incomplete"
        self.write(partial, "captured/.config/Codex/data.json", "partial")
        result = self.run_command("overview")
        self.assertEqual(result["active"], "stock-demo")
        self.assertEqual({item["id"]: item["count"] for item in result["profiles"]},
                         {"stock-demo": 1, "stock-incomplete": 0})
        self.assertEqual(list(self.plan("stock-demo")[1]), [".config/hypr/desktop.lua"])
        with self.assertRaisesRegex(ValueError, "immutable"):
            self.run_command("delete", id="stock-demo")
        self.assertTrue((folder / "profile.json").exists())

    def test_create_duplicate_export_import_preferences_and_restart(self):
        self.write(self.home, ".config/hypr/desktop.lua", "local")
        self.write(self.home, ".config/foot/foot.ini", "protected")
        pid = self.run_command("create", name="Desktop", capture=True, description="My desktop")["id"]
        self.assertEqual(list(self.plan(pid)[1]), [".config/hypr/desktop.lua"])
        copy = self.run_command("duplicate", id=pid, name="Alternate")["id"]
        self.run_command("rename", id=copy, name="Quiet", description="A new description")
        self.run_command("settings", theme="Midnight", accent="#123456", default=copy,
                         exclusions=".config/hypr/*.local.lua", backupScope="live")
        export = self.root / "portable"
        self.run_command("export", id=copy, destination=str(export))
        self.assertEqual((export / "files/.config/hypr/desktop.lua").read_text(), "local")
        imported = self.run_command("folder", name="Round trip", source=str(export))["id"]
        self.engine = self.open()
        index = self.run_command("overview")
        by_id = {row["id"]: row for row in index["profiles"]}
        self.assertTrue(by_id[copy]["default"])
        self.assertEqual(by_id[copy]["kind"], "custom")
        self.assertEqual(by_id[copy]["name"], "Quiet")
        self.assertEqual(by_id[imported]["description"], "A new description")
        self.assertEqual(index["settings"]["backupScope"], "live")
        comparison = self.run_command("compare", left=copy, right=imported)
        self.assertEqual(comparison["files"][0]["status"], "Unchanged")
        self.run_command("delete", id=imported)
        self.assertNotIn(imported, {row["id"] for row in self.run_command("overview")["profiles"]})
        self.run_command("recoverProfile", id=imported)
        self.assertIn(imported, {row["id"] for row in self.run_command("overview")["profiles"]})
        self.run_command("settings", autoMap=False)
        self.write(self.repo, "hypr/settings.lua", "payload")
        suggested = self.import_profile("Review mappings")
        details = self.run_command("details", id=suggested)
        self.assertFalse(details["mappings"])
        self.assertEqual(details["suggestions"], [dict(source="hypr", destination=".config/hypr")])

    def test_switch_granular_and_protect_local_configuration(self):
        wm = self.write(self.home, ".config/hypr/desktop.lua", "local", 0o640)
        unrelated = self.write(self.home, ".config/fastfetch/local.jsonc", "local only")
        monitors = self.write(self.home, ".config/hypr/monitors.lua", "monitor")
        foot = self.write(self.home, ".config/foot/foot.ini", "my terminal")
        battery = self.write(self.home, ".config/systemd/user/battery.service", "battery")
        self.write(self.repo, "hypr/desktop.lua", "profile", 0o644)
        self.write(self.repo, "hypr/monitors.lua", "bad replacement")
        self.write(self.repo, "foot/foot.ini", "bad replacement")
        self.write(self.repo, "fastfetch/config.jsonc", "new")
        pid = self.import_profile()
        plan, rows = self.plan(pid)
        self.assertEqual(rows[".config/hypr/desktop.lua"]["status"], "Conflict")
        self.assertFalse(rows[".config/hypr/desktop.lua"]["selected"])
        self.assertEqual(rows[".config/fastfetch/config.jsonc"]["status"], "Create")
        self.assertEqual(rows[".config/fastfetch/local.jsonc"]["status"], "Untouched")
        self.assertEqual(rows[".config/foot/foot.ini"]["status"], "Protected")
        self.assertEqual(rows[".config/hypr/monitors.lua"]["status"], "Protected")
        self.assertNotIn(".config/systemd/user/battery.service", rows)
        self.apply(plan, ".config/fastfetch/config.jsonc")
        self.assertEqual(wm.read_text(), "local")
        plan, _ = self.plan(pid)
        self.apply(plan, ".config/hypr/desktop.lua")
        self.assertEqual(wm.read_text(), "profile")
        self.assertEqual(wm.stat().st_mode & 0o777, 0o640)
        self.assertEqual(foot.read_text(), "my terminal")
        self.assertEqual(monitors.read_text(), "monitor")
        self.assertEqual(unrelated.read_text(), "local only")
        self.assertEqual(battery.read_text(), "battery")
        self.repo = self.root / "other"
        self.write(self.repo, "hypr/other.lua", "second")
        second = self.import_profile("Second")
        plan, rows = self.plan(second)
        self.assertEqual(rows[".config/hypr/desktop.lua"]["status"], "Untouched")
        self.apply(plan, ".config/hypr/other.lua")
        self.assertEqual(wm.read_text(), "profile")

    def test_local_change_or_profile_change_invalidates_preview(self):
        target = self.write(self.home, ".config/hypr/a.lua", "before")
        self.write(self.repo, "hypr/a.lua", "after")
        pid = self.import_profile()
        plan, _ = self.plan(pid)
        target.write_text("new local edit")
        with self.assertRaisesRegex(ValueError, "changed"):
            self.apply(plan, ".config/hypr/a.lua")
        self.assertEqual(target.read_text(), "new local edit")

    def test_backup_verification_dedup_and_individual_restore(self):
        a = self.write(self.home, ".config/hypr/a.lua", "shared")
        b = self.write(self.home, ".config/hypr/b.lua", "shared")
        self.run_command("backup", name="Known good", profile="@live")
        self.run_command("backup", name="Same contents", profile="@live")
        backups = self.run_command("overview")["backups"]
        self.assertEqual(len(list((self.data / "objects").iterdir())), 1)
        backup = next(item for item in backups if item["name"] == "Known good")
        self.run_command("verify", id=backup["id"])
        a.write_text("edited")
        b.write_text("another edit")
        plan, rows = self.plan(backup["id"], "restore")
        self.assertTrue(all(row["status"] == "Conflict" for row in rows.values()))
        self.apply(plan, ".config/hypr/a.lua")
        self.assertEqual(a.read_text(), "shared")
        self.assertEqual(b.read_text(), "another edit")
        self.run_command("deleteBackup", id=backup["id"])
        other = next(item for item in backups if item["name"] != "Known good")
        self.run_command("verify", id=other["id"])

    def test_complete_restore_removes_only_explicitly_selected_new_file(self):
        self.write(self.repo, "hypr/new.lua", "created")
        pid = self.import_profile()
        plan, _ = self.plan(pid)
        self.apply(plan, ".config/hypr/new.lua")
        backup = self.run_command("overview")["backups"][0]
        plan, rows = self.plan(backup["id"], "restore")
        self.assertEqual(rows[".config/hypr/new.lua"]["status"], "Remove")
        self.assertFalse(rows[".config/hypr/new.lua"]["selected"])
        self.apply(plan, ".config/hypr/new.lua")
        self.assertFalse((self.home / ".config/hypr/new.lua").exists())
        self.assertIsNone(self.run_command("overview")["active"])

    def test_rollback_restores_prior_contents_and_recovery_handles_interruption(self):
        target = self.write(self.home, ".config/hypr/b.lua", "before")
        self.write(self.repo, "hypr/a.lua", "new")
        self.write(self.repo, "hypr/b.lua", "after")
        pid = self.import_profile()
        plan, _ = self.plan(pid)
        original = Tree.write

        def fail(tree, path, *data):
            if tree.root == self.home and path.endswith("b.lua"):
                raise PermissionError("simulated permission failure")
            return original(tree, path, *data)

        with patch.object(Tree, "write", fail):
            with self.assertRaisesRegex(PermissionError, "simulated"):
                self.apply(plan, ".config/hypr/a.lua", ".config/hypr/b.lua")
        self.assertFalse((self.home / ".config/hypr/a.lua").exists())
        self.assertEqual(target.read_text(), "before")
        self.assertFalse((self.data / "transaction.json").exists())
        self.assertIsNone(self.run_command("overview").get("active"))

        class PowerLoss(BaseException):
            pass

        def interrupt(tree, path, *data):
            original(tree, path, *data)
            if tree.root == self.home and path.endswith("a.lua"):
                raise PowerLoss

        with patch.object(Tree, "write", interrupt):
            with self.assertRaises(PowerLoss):
                self.apply(plan, ".config/hypr/a.lua", ".config/hypr/b.lua")
        self.assertTrue((self.home / ".config/hypr/a.lua").exists())
        self.assertTrue((self.data / "transaction.json").exists())
        self.engine = self.open()
        self.run_command("overview")
        self.assertFalse((self.home / ".config/hypr/a.lua").exists())
        self.assertEqual(target.read_text(), "before")
        self.assertFalse((self.data / "transaction.json").exists())

    def test_invalid_paths_missing_sources_broken_links_and_empty_profile(self):
        self.write(self.repo, "hypr/file.lua", "after")
        pid = self.import_profile()
        with self.assertRaisesRegex(ValueError, "Invalid relative path"):
            self.run_command("mapping", id=pid, source="../secret", destination=".config/hypr/test")
        with self.assertRaisesRegex(ValueError, "Unsupported destination"):
            self.run_command("mapping", id=pid, source="hypr/file.lua", destination=".ssh/authorized_keys")
        with self.assertRaisesRegex(ValueError, "Overlapping"):
            self.run_command("mapping", id=pid, source="hypr/file.lua", destination=".config/hypr/file.lua")
        (self.home / ".config/hypr").mkdir(parents=True)
        path = self.home / ".config/hypr/file.lua"
        path.symlink_to(self.root / "unavailable")
        plan, rows = self.plan(pid)
        self.assertEqual(rows[".config/hypr/file.lua"]["status"], "Blocked")
        with self.assertRaisesRegex(ValueError, "Cannot change"):
            self.apply(plan, ".config/hypr/file.lua")
        self.assertTrue(path.is_symlink())
        self.assertFalse((self.root / "unavailable").exists())
        payload = self.data / "profiles" / pid / "repo/hypr"
        shutil.rmtree(payload)
        self.assertFalse(any(row["selectable"] for row in self.plan(pid)[1].values()))
        empty = self.run_command("create", name="Empty", capture=False)["id"]
        plan, rows = self.plan(empty)
        self.assertFalse(rows)
        with self.assertRaisesRegex(ValueError, "Select at least one"):
            self.apply(plan)
        self.write(self.home, ".config/fastfetch/attached.jsonc", "capture")
        self.run_command("attach", id=empty, source=".config/fastfetch/attached.jsonc")
        self.assertEqual(self.plan(empty)[1][".config/fastfetch/attached.jsonc"]["status"], "Unchanged")
        with self.assertRaisesRegex(ValueError, "outside supported"):
            self.run_command("diff", path=".ssh/id_test")

    def test_parent_symlinks_do_not_escape_and_backup_corruption_detected(self):
        self.write(self.repo, "hypr/file.lua", "after")
        pid = self.import_profile()
        outside = self.root / "outside"
        outside.mkdir()
        (self.home / ".config").symlink_to(outside, target_is_directory=True)
        self.assertEqual(self.plan(pid)[1][".config/hypr/file.lua"]["status"], "Blocked")
        self.assertFalse(list(outside.iterdir()))
        (self.home / ".config").unlink()
        self.write(self.home, ".config/hypr/file.lua", "original")
        self.run_command("backup", name="Test")
        backup = self.run_command("overview")["backups"][0]["id"]
        next((self.data / "objects").iterdir()).write_bytes(b"tampered")
        with self.assertRaisesRegex(ValueError, "failed verification"):
            self.run_command("verify", id=backup)

    def test_real_permission_error_is_blocked(self):
        if os.geteuid() == 0:
            self.skipTest("Permission checks require an unprivileged user")
        path = self.write(self.home, ".config/hypr/a.lua", "local")
        self.write(self.repo, "hypr/a.lua", "other")
        pid = self.import_profile()
        path.parent.chmod(0o500)
        try:
            self.assertEqual(self.plan(pid)[1][".config/hypr/a.lua"]["status"], "Blocked")
        finally:
            path.parent.chmod(0o700)

    def test_legacy_directory_restore_is_a_scoped_overlay(self):
        snap = self.legacy / "snapshots/legacy-backup"
        self.write(snap, "items/0/hypr/settings.lua", "old")
        self.write(snap, "items/0/hypr/monitors.lua", "old monitor")
        self.write(snap, "items/0/Codex/private.json", "old private data")
        private = self.write(self.home, ".config/Codex/private.json", "current")
        write_json(snap / "snapshot.json", dict(label="Original legacy backup", entries=[
            dict(destination=".config", existed=True, backup="items/0")
        ]))
        preview, rows = self.plan("legacy-backup", "restore")
        self.assertEqual(list(rows), [".config/hypr/settings.lua"])
        self.apply(preview, ".config/hypr/settings.lua")
        self.assertEqual(private.read_text(), "current")
        self.assertEqual((self.home / ".config/hypr/settings.lua").read_text(), "old")

    def test_git_uses_https_and_imports_committed_payload_in_isolation(self):
        if not shutil.which("git"):
            self.skipTest("Git is unavailable")
        self.run_command("settings", autoMap=False)
        self.write(self.repo, "hypr/.config/hypr/desktop.lua", "committed")
        self.write(self.repo, "hypr/.config/hypr/monitors.lua", "repository monitor")
        self.write(self.repo, ".config/omarchy/shell.json", "{}")
        self.write(self.repo, "plugins/widget/Main.qml", "import QtQuick\nItem {}")
        self.write(self.repo, ".local/bin/workspace-helper", "#!/bin/sh\n", mode=0o700)
        self.write(self.repo, "local/share/omarchy-glass/preset.json", "{}")
        self.write(self.repo, "install.sh", "exit 99")
        monitors = self.write(self.home, ".config/hypr/monitors.lua", "local monitor")
        unrelated = self.write(self.home, ".config/hypr/local.lua", "local")
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True)
        subprocess.run(["git", "-C", str(self.repo), "add", "."], check=True)
        subprocess.run(["git", "-C", str(self.repo), "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                        "commit", "-qm", "Test profile"], check=True)
        real_run = subprocess.run

        def clone_locally(command, **kwargs):
            if "clone" in command:
                self.assertIn("protocol.allow=never", command)
                self.assertIn("protocol.https.allow=always", command)
                self.assertEqual(command[-2], "https://example.invalid/test.git")
                self.assertEqual(kwargs["env"]["GIT_TERMINAL_PROMPT"], "0")
                command = ["git", "clone", "--quiet", "--", str(self.repo), command[-1]]
            return real_run(command, **kwargs)

        with patch("profiles.subprocess.run", clone_locally):
            pid = self.run_command("git", name="Git", source="https://example.invalid/test.git",
                                   discoverMappings=True)["id"]
        index = self.run_command("overview")
        self.assertTrue(index["profiles"][0]["version"])
        self.assertFalse(index["settings"]["autoMap"])
        self.assertFalse((self.home / ".config/hypr/desktop.lua").exists())
        self.assertIsNone(index.get("active"))

        preview, rows = self.plan(pid)
        creations = [path for path, row in rows.items() if row["selected"]]
        self.assertEqual(set(creations), {
            ".config/hypr/desktop.lua", ".config/omarchy/shell.json",
            ".config/omarchy/plugins/widget/Main.qml", ".local/bin/workspace-helper",
            ".local/share/omarchy-glass/preset.json",
        })
        self.assertEqual(rows[".config/hypr/monitors.lua"]["status"], "Protected")
        self.assertEqual(rows[".config/hypr/local.lua"]["status"], "Untouched")
        with patch("profiles.subprocess.run", side_effect=AssertionError("Switch must use the downloaded profile")):
            self.run_command("switch", id=pid)
        self.assertEqual(self.run_command("overview")["active"], pid)
        self.assertEqual((self.home / ".config/hypr/desktop.lua").read_text(), "committed")
        self.assertTrue((self.home / ".local/bin/workspace-helper").stat().st_mode & 0o100)
        self.assertEqual(monitors.read_text(), "local monitor")
        self.assertEqual(unrelated.read_text(), "local")
        with self.assertRaisesRegex(ValueError, "HTTPS or SSH"):
            self.run_command("git", name="Invalid", source="file:///some/path")


if __name__ == "__main__":
    unittest.main()

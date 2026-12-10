from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

from resources import desktop_memory


class ResourceTests(unittest.TestCase):
    def test_desktop_ram_uses_matching_session_and_one_accounting_method(self):
        with TemporaryDirectory() as tmp:
            proc = Path(tmp)
            session = {"HYPRLAND_INSTANCE_SIGNATURE": "current", "XDG_SESSION_ID": "1"}

            def task(pid, name, environ, pss, rss):
                folder = proc / str(pid)
                folder.mkdir()
                (folder / "comm").write_text(name + "\n")
                (folder / "environ").write_bytes("\0".join(f"{key}={value}" for key, value in environ.items()).encode())
                (folder / "smaps_rollup").write_text(f"Pss_Dirty: 5 kB\nPss: {pss} kB\n")
                (folder / "status").write_text(f"VmRSS: {rss} kB\n")
                return folder

            task(101, "Hyprland", {"XDG_SESSION_ID": "1"}, 300, 400)
            shell = task(102, "quickshell", session, 700, 950)
            task(103, "quickshell", session | {"HYPRLAND_INSTANCE_SIGNATURE": "other"}, 9999, 9999)
            task(104, "firefox", session, 9999, 9999)
            task(105, "waybar", {"XDG_SESSION_ID": "2"}, 9999, 9999)
            self.assertEqual(desktop_memory(proc, session),
                             dict(bytes=1000 * 1024, method="PSS", processes=["Hyprland", "quickshell"]))
            (shell / "smaps_rollup").unlink()
            self.assertEqual(desktop_memory(proc, session),
                             dict(bytes=1350 * 1024, method="RSS", processes=["Hyprland", "quickshell"]))
            self.assertIsNone(desktop_memory(proc, {}))


if __name__ == "__main__":
    unittest.main()

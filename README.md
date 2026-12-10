# Dot File Manager

Save your desktop configuration as a profile and switch back to it later, with your edits intact. Dot File Manager is a Qt Quick desktop app for Arch Linux, built and tested on Omarchy with Hyprland.

## Screenshots

![Home showing the active Daybreak test profile, managed configurations and recent backups](docs/overview.png)

The screenshot shows the running application with a temporary test profile.

## Features

| Task | Where to find it |
| --- | --- |
| Switch between desktop configurations | **Profiles** |
| Enable plugins and place widgets | **Profiles → Plugin** |
| Review differences or edit a file | **Configurations** |
| Verify a backup or restore selected files | **Backups** |
| See managed storage and desktop memory use | **Home** |

## Install on Arch Linux or Omarchy

Use a regular user account in your graphical session. The package targets Arch on x86-64 and AArch64. Testing was performed on x86-64. Other distributions may build from source with a C++17 compiler, Qt 6, qmake6, make and Python 3. Their installation and desktop integrations are untested.

Install the build tools, Qt runtime, Wayland support and folder picker packages. On Omarchy, use its normal update mechanism if your system needs updating before installation.

```sh
sudo pacman -S --needed base-devel git python qt6-base qt6-declarative qt6-wayland xdg-desktop-portal xdg-desktop-portal-gtk
```

Download the source and build the Arch package. The installer uses makepkg and asks for authorization when pacman installs the package.

```sh
mkdir -p "$HOME/Projects" &&
git clone https://github.com/hridaykalra/Dot-file-manager.git "$HOME/Projects/dot-file-manager" &&
cd "$HOME/Projects/dot-file-manager" &&
./bin/install
```

## Launch and first-time setup

Open **Dot File Manager** from the Omarchy launcher, or run

```sh
dot-file-manager
```

1. Open **Profiles → Capture stock** to save a baseline of the supported files on your current desktop.
2. Choose **New profile** to capture another configuration or import a GitHub repository. Use **Import** for a local folder.
3. Select the profile and open **⋯ → Preview switch** to review its destinations. **Switch to profile** applies the eligible files.

## Update

From the checkout created above

```sh
cd "$HOME/Projects/dot-file-manager" &&
git pull --ff-only &&
./bin/install
```

## Uninstall

Close the app and remove the installed package

```sh
sudo pacman -R dot-file-manager
```

Your profiles and backups live in a separate directory. To erase those as well, export anything you want to keep, then run the following command. The recursive removal asks for confirmation. Files previously applied to the desktop remain in their configured locations.

```sh
rm -rI -- "${XDG_DATA_HOME:-$HOME/.local/share}/dot-file-manager"
```

## Working with profiles

- Home displays the size of eligible files in the active profile and a live RAM sample for desktop services in the current session. RAM uses PSS when available and RSS otherwise. Use **Ctrl+R** for a new sample after the desktop has settled.
- Choose **New profile** to capture supported live files or start with an empty profile. The profile menu can capture individual live files into an existing custom profile.
- In **Profiles → New profile**, choose **GitHub repository** and paste the repository’s main link. The app stages the files and discovers supported configuration, plugin, and helper mappings.
- Import a local folder, an exported Dot File Manager folder, or a repository over HTTPS or SSH. Common config folders are detected automatically. Use **Add** under **File mappings** to include other files or directories from a profile.
- Click **Switch** next to a profile in the library, or **Switch to profile** in its details. Switch uses the downloaded files, backs up current versions, and applies eligible mapped files in one click, including files with local edits. Protected, excluded, and blocked files are skipped. **Preview switch** and **Inspect files** are in the profile’s **⋯** menu if you want to review changes first.
- **Plugin**, beside the profile’s switch button, groups Omarchy Shell components into **Plugins** and **Widgets**. Each tab has **Restore defaults**, which uses the profile’s original files. Changes to an active, managed shell configuration apply immediately and create a backup. When the app detects a dependency from a manifest, widget placement, or a direct call in bundled code, it lists the affected components before changing them together.
- Leaving a profile saves content edits to the existing, enabled files it manages. Switching back applies those edits. Stock edits are stored in its working copy. Use **Restore original stock** in the **⋯** menu for the original capture.
- In **Configurations**, select a live or profile file and choose **Edit file**. The editor supports UTF-8 text up to 1 MiB. Saves to live files create a recovery point and check for changes made since the editor opened. Profile edits are stored as overrides. The original stock capture and protected paths are read-only.
- Use **Configurations** to compare a profile with live files, exclude an individual file from a profile, or protect a path across profiles. Add folder or wildcard exclusions in **Settings**.
- Open **Backups** to verify stored checksums or preview a restore. Select individual files or use **Select all changes** for all eligible entries. A restore that would remove a file shows **Remove** in its preview and requires confirmation.
- After a successful configuration change, the app keeps the latest three automatic backups and removes older automatic ones. Named manual backups and legacy recovery points have separate retention.
- Set a preferred profile from its menu or in Settings. The app selects it when opening the library. Profile removal is reversible from Settings.

| Shortcut | Action |
| --- | --- |
| Ctrl+K | Focus search |
| Ctrl+N | New profile |
| Ctrl+I | Import profile |
| Ctrl+B | Create a backup |
| Ctrl+R | Refresh |
| Ctrl+S | Save the open configuration file |
| Ctrl+1 through Ctrl+4 | Open Home, Profiles, Configurations, or Backups |
| Ctrl+, | Open Settings |
| F1 | Show shortcuts |
| Ctrl+Q | Close the app |

## Storage and compatibility

New data lives in `$XDG_DATA_HOME/dot-file-manager` or `~/.local/share/dot-file-manager`. The app also discovers legacy profiles and snapshots in `~/.local/share/omarchy-dotfiles-manager` and the project directory. Profile edits to legacy entries are stored as metadata overlays in the new application store.

The data directory contains `catalog.json` (preferences and profile state), `profiles/`, `backups/` and `objects/` (deduplicated file contents). The public source package contains only the application. Your own profiles appear after capture or import.

## Troubleshooting

| Symptom | What to do |
| --- | --- |
| Folder picker does not open | Enter the folder path directly. Check that xdg-desktop-portal and a FileChooser backend such as xdg-desktop-portal-gtk are installed in your graphical session. |
| A profile has no switchable files | Open **File mappings** in its details. Add the source folder and its supported destination, then review exclusions in **Settings**. |
| The component list is empty | Plugin controls require an enabled mapping to an Omarchy version 1 shell configuration at `~/.config/omarchy/shell.json`. |
| A change preview is stale | Refresh the preview to review current file contents, then apply your selection again. |

## Development setup

From the checkout with the Arch dependencies installed

```sh
./bin/build
./launch
```

## Architecture

The original PySide6 interface and directory replacement code were replaced. The new UI uses C++ and Qt Quick. It starts a Python standard-library worker with an asynchronous JSON interface. The worker exits after each operation, and the UI has no periodic file scans. Qt watches the Omarchy accent file when using the Omarchy theme.

- `app/profiles.py` loads legacy manifests, expands directory overlays, imports profiles, and exports portable folders.
- `app/files.py` opens path components relative to directory descriptors and rejects symlinks. Each write is published using a same-directory atomic rename.
- `app/storage.py` stores the catalog as atomically written JSON. Backups share SHA-256-addressed blobs, with file modes recorded in each manifest.
- `app/transactions.py` freezes and checks the selected file contents, creates a backup, then records each write in a durable recovery journal before touching the destination. It verifies the results before marking the operation committed. Startup replays an incomplete transaction. If a third party has already changed a file involved in recovery, the app reports the path and retains the recovery record.
- `app/engine.py` validates preview fingerprints, resolves conflicts using the reviewed selection, and coordinates the catalog and file operations. An exclusive lock serializes workers that share the application store.

A switch overlays individual files under `~/.config`, `~/.local/bin`, or the recognized dotfile helper folders under `~/.local/share`. A profile’s omissions never schedule deletions. Built-in exclusions protect Foot, Hyprland monitor files, keyd, user systemd services, and Omarchy’s live theme and hooks. Symlinks, special files, and files exceeding the preview and backup size limit are excluded from writes. Each file is committed atomically, while the journal provides recovery across multiple files. Existing file permission bits are retained on switch. Backups cover regular file contents and permission bits.

The manager targets the standard home-relative paths used by Omarchy. Imports are limited to 10,000 files and 256 MiB of regular-file content. Files above 32 MiB are outside the managed size limit. Exports contain the eligible mapped files and a portable manifest. Applications may pick up new config at reload or restart.

## Tests

```sh
./bin/test
```

The suite creates isolated home, data, repository, and backup directories. It exercises stale plans, symlinks, permission failures, backups of local edits, rollback after an injected write failure, restart recovery, and checksummed restore. The offscreen Qt check opens each main section, checks the compact layout, switches directly, restores the automatic backup, and opens the optional preview. Git tests use a local fixture and verify the arguments for a production HTTPS clone. An optional directory argument saves screenshots from the UI test.

The headless interface accepts JSON on stdin, for example `printf '{}' | ./launch overview --stdin`. Set `DOT_MANAGER_HOME`, `DOT_MANAGER_DATA`, and `DOT_MANAGER_LEGACY` to separate fixture data from the desktop during testing. `DOT_MANAGER_LEGACY` accepts colon-separated legacy roots or an empty string to disable legacy discovery.


## Contributing and security

See [CONTRIBUTING.md](CONTRIBUTING.md) for development and testing and [SECURITY.md](SECURITY.md) for private reporting. The [changelog](CHANGELOG.md) summarizes the public snapshot.

## Licence

The project has no designated open-source licence. See [LICENSE](LICENSE). Qt and Python are system dependencies installed through the distribution.

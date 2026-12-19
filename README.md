# Dot File Manager

Save and switch between desktop configurations on Arch Linux and Omarchy. Switching profiles saves your edits and backs up the files it replaces.

![Dot File Manager Home with a sample desktop profile](docs/overview.png)

## Install on Arch Linux or Omarchy

```sh
sudo pacman -S --needed base-devel git python qt6-base qt6-declarative qt6-wayland xdg-desktop-portal xdg-desktop-portal-gtk

mkdir -p "$HOME/Projects" &&
git clone https://github.com/hridaykalra/Dot-file-manager.git "$HOME/Projects/dot-file-manager" &&
cd "$HOME/Projects/dot-file-manager" &&
./bin/install
```

Launch **Dot File Manager** from the app launcher or run `dot-file-manager`.

## Quick start

1. Open **Profiles → Capture stock** to save your current configuration.
2. Choose **Import**, paste a GitHub repository URL, and select **Import profile**. For a folder on disk, change the source to **Local folder**.
3. Select **Switch to profile** to replace the previous profile with the new one. Review the complete change and approve any required packages. **Apply theme** activates a standalone Omarchy palette through Omarchy.

Use **Configurations** to compare or edit files and **Backups** to restore them. The app keeps the latest three automatic backups as well as your manual backups.

### What can be applied

- **Omarchy themes** use a `colors.toml` palette. Dot File Manager installs reviewed appearance files and wallpapers into their own directory under `~/.config/omarchy/themes`. Omarchy generates the remaining files and applies the theme through its native command. When a theme supplies native bar styling and a custom bar is active, the preview includes switching to the built-in bar. Clear that change to keep the custom layout. Rollback restores the previous theme and bar settings. Bundled scripts, Lua, terminal launch settings, and editor extension installers are omitted.
- **Omarchy and Hyprland dotfiles** activate every supported mapping together. When leaving a profile, files it introduced are removed and earlier contents are restored for files it replaced. User protections still apply. Hyprland reloads and rejects invalid configuration through the rollback path.
- **Dependencies** are checked before configuration changes. Supported manifests and known desktop layouts provide package names. Review the package list before proceeding with Arch or AUR installation. Packages remain installed when configuration files are rolled back.
- **Desktop shells** use their repository's desktop files and supported dependencies. Session startup hooks run when the target compositor starts. Repository installer scripts and custom package build files require their own review.

For a repository with extra requirements, put literal Arch or AUR package names and required executable names in `dotfiles.toml`:

```toml
[dependencies]
packages = ["waybar", "hyprpaper"]
commands = ["waybar", "hyprpaper"]

[[mappings]]
source = "desktop/waybar"
destination = ".config/waybar"
```

Omit `[[mappings]]` to use discovery. When supplied, list each supported file or directory that belongs to the profile.

## Update or uninstall

To update, rebuild from your checkout:

```sh
cd "$HOME/Projects/dot-file-manager" && git pull --ff-only && ./bin/install
```

To uninstall, run `sudo pacman -R dot-file-manager`. Profiles and backups are stored separately in `${XDG_DATA_HOME:-$HOME/.local/share}/dot-file-manager`.

[Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [Changelog](CHANGELOG.md) · [MIT License](LICENSE)

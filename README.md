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
3. Open **Apply theme** for an Omarchy theme or **Switch to profile** for dotfiles. Review the files and select any local replacements you want to make before confirming.

Use **Configurations** to compare or edit files and **Backups** to restore them. The app keeps the latest three automatic backups as well as your manual backups.

### What can be applied

- **Omarchy themes** use a `colors.toml` palette. Dot File Manager installs reviewed appearance files and wallpapers into their own directory under `~/.config/omarchy/themes`. Omarchy generates the remaining files and applies the theme through its native command. The previous native theme is recorded for rollback. Bundled scripts, Lua, terminal launch settings, and editor extension installers are omitted.
- **Omarchy and Hyprland dotfiles** are mapped to user configuration paths. On Omarchy, an imported compositor entry point must use the installed format and load Omarchy defaults. Where a foreign setup ships standalone btop or fastfetch settings, those can be applied independently.
- **Desktop shells** such as HyDE, Caelestia, and Illogical Impulse require upstream dependencies and setup. A full shell installation is outside the apply workflow. The manager shows which standalone settings it can apply and leaves third-party installers untouched.

## Update or uninstall

To update, rebuild from your checkout:

```sh
cd "$HOME/Projects/dot-file-manager" && git pull --ff-only && ./bin/install
```

To uninstall, run `sudo pacman -R dot-file-manager`. Profiles and backups are stored separately in `${XDG_DATA_HOME:-$HOME/.local/share}/dot-file-manager`.

[Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [Changelog](CHANGELOG.md) · [MIT License](LICENSE)

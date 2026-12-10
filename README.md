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
2. Choose **New profile** to add a GitHub repository, or **Import** for a local folder.
3. Select **Switch to profile** to apply it. Use **Plugin** beside the switch button to manage its Omarchy plugins and widgets.

Use **Configurations** to compare or edit files and **Backups** to restore them. The app keeps the latest three automatic backups as well as your manual backups.

## Update or uninstall

To update, rebuild from your checkout:

```sh
cd "$HOME/Projects/dot-file-manager" && git pull --ff-only && ./bin/install
```

To uninstall, run `sudo pacman -R dot-file-manager`. Profiles and backups are stored separately in `${XDG_DATA_HOME:-$HOME/.local/share}/dot-file-manager`.

[Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [Changelog](CHANGELOG.md) · [MIT License](LICENSE)

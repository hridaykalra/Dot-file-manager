# Contributing

Use the Arch dependencies in the [installation guide](README.md#install-on-arch-linux-or-omarchy). Build with `./bin/build`. Run `./bin/test` before submitting changes. The tests work in temporary home and data directories.

The Qt Quick interface lives in `src/`. The C++ bridge runs `app/engine.py` for each configuration operation. Profile imports, path handling, backup storage, transactions and shell components have separate modules in `app/`. The Arch package recipe and launcher assets live in `pkgbuild/`.

For a bug report, include the app version, distribution, steps to reproduce and what you expected. Create a minimal example with invented configuration values. For security issues, follow [SECURITY.md](SECURITY.md).

Keep pull requests focused. Include a regression test for a behaviour change and a screenshot from a temporary profile for a visible change. Run `./bin/test /tmp/dot-file-manager-screenshots` to capture the test interface.

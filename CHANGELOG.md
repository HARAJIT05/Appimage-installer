# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.0.0] - 2026-02-23

### Added
- GTK4 main window with drag-and-drop zone for `.AppImage`, `.tar.gz`, and `.tar.xz` files
- Browse button as an alternative to drag-and-drop
- Confirmation dialog before every install (name, version, file type)
- AppImage installer: copies to `~/Applications/`, sets executable bit, extracts embedded metadata via `--appimage-extract-desktop-integration`
- Tarball installer: extracts archive, discovers or generates `.desktop` entry and icon
- Update detection: matches dropped file against registry by `X-AppImage-Name` / `Name`; shows update dialog with old vs new version
- Installed apps list with icon, name, version, install date, and per-app Remove button
- Uninstall: removes binary, `.desktop`, and icon; refreshes desktop database
- Background worker threads for installs; progress spinner keeps UI responsive
- JSON app registry at `~/.local/share/appinstaller/registry.json`
- Desktop integration helpers: `.desktop` file writer, icon installer, `update-desktop-database` refresh
- SVG application icon + PNG rasters at 16, 24, 32, 48, 64, 96, 128, 256, 512 px
- `make_icon.py` for regenerating icons from SVG source
- `install.sh` dependency installer for apt / dnf / pacman / zypper

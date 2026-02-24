# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.1.0] - 2026-02-24

### Added
- AppImage icon extraction now searches `squashfs-root/usr/share/icons/hicolor/<size>/apps/` for all available icon sizes, in addition to the existing root-level fallback (`squashfs-root/*.png/svg/xpm`)
- All found icons are installed into the XDG hicolor icon theme hierarchy (`~/.local/share/icons/hicolor/<size>x<size>/apps/`) rather than a flat directory
- SVG icons are placed in `hicolor/scalable/apps/`; PNG bucket size is auto-detected by reading the PNG IHDR header (no extra dependencies)
- `Icon=` in generated and patched `.desktop` files is now set to a bare theme name (e.g. `myapp`) instead of an absolute path, allowing DEs to resolve the correct size through their icon theme engine
- `gtk-update-icon-cache -f -t ~/.local/share/icons/hicolor` is called after every install and removal to keep the icon cache current
- App registry entries now include `icon_paths` — a list of every installed icon file path across all sizes — for complete cleanup on uninstall
- `desktop_integration.remove_desktop_entry` accepts an `icon_paths` list and removes all associated icon files

### Changed
- `desktop_integration.install_desktop_entry` and `generate_desktop_entry` now return a 3-tuple `(desktop_path, representative_icon_path, all_icon_paths)` instead of a 2-tuple
- `app_registry.register` accepts a new optional `icon_paths` parameter; `icon_path` is retained for backward compatibility with existing registry entries
- Uninstall path in the UI reads `icon_paths` from the registry entry (falls back to `icon_path` for entries created before 1.1.0)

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
- SVG application icon + PNG rasters at 16, 24, 32, 48, 64, 96, 128, 256, 512 px in `appicon/`
- `install.sh` dependency installer for apt / dnf / pacman / zypper

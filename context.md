# AppInstaller — Project Context

This file exists to give any AI assistant (or new contributor) full working context
about the project without needing to read every source file.

---

## What this project is

A Linux desktop application written in **Python + GTK4** that lets users install
applications by dragging and dropping files onto a GUI window.
No terminal, no package manager commands — just drop and install.

---

## Tech stack

| Layer | Choice | Notes |
|---|---|---|
| Language | Python 3.10+ | f-strings, `match` not used, compatible with 3.10+ |
| GUI toolkit | GTK4 via PyGObject | `gi.require_version("Gtk", "4.0")` |
| GIO | Used for file drops, MIME detection | `Gio.File`, `Gio.FileQueryInfoFlags` |
| Threading | `threading.Thread` + `GLib.idle_add` | Background installs, UI stays responsive |
| Icon rendering | `GdkPixbuf.Pixbuf` | Loads PNG icons in the app list |
| Desktop integration | XDG spec | `.desktop` files, `hicolor` icon theme |
| Registry | JSON file | `~/.local/share/appinstaller/registry.json` |

---

## Supported file types

| Format | Detection | Install method |
|---|---|---|
| `.AppImage` | Extension or MIME `application/x-iso9660-appimage` | Copy to `~/Applications/`, `chmod +x`, extract metadata |
| `.tar.gz` `.tar.xz` `.tar.bz2` `.tgz` | Extension or MIME | Extract to `~/Applications/<name>/`, discover/generate `.desktop` |

---

## Project structure

```
appinstaller/
├── main.py                    # Entry point — Gtk.Application subclass
├── ui/
│   ├── __init__.py
│   ├── window.py              # AppInstallerWindow (main GTK4 window)
│   └── dialogs.py             # All dialogs (confirm, update, progress, error, name prompt)
├── installer/
│   ├── __init__.py
│   ├── appimage.py            # AppImage install() / update() / peek_metadata()
│   └── tarball.py             # Tarball install()
├── desktop_integration.py     # install_desktop_entry(), generate_desktop_entry(),
│                              # remove_desktop_entry(), read_desktop_name/version()
├── app_registry.py            # register(), unregister(), all_apps(), find_by_name()
├── appicon/
│   ├── appinstaller.svg       # Source icon (blue rounded box + down arrow)
│   └── appinstaller-*.png     # Rasterised at 16,24,32,48,64,96,128,256,512 px
├── make_icon.py               # Regenerates appicon/ from SVG using ImageMagick
├── install.sh                 # System dependency installer (apt/dnf/pacman/zypper)
├── appinstaller.desktop       # XDG desktop entry template (Exec= is a template path)
├── requirements.txt           # PyGObject (usually installed via system packages)
├── README.md
├── CHANGELOG.md
├── LICENSE                    # MIT
└── .gitignore                 # Excludes __pycache__, generated PNGs, runtime JSON
```

---

## Key design decisions

### Install locations (user-level, no sudo required)
- App binaries / extracted dirs → `~/Applications/`
- Desktop entries → `~/.local/share/applications/`
- Icons → `~/.local/share/icons/hicolor/<size>x<size>/apps/`
- Registry → `~/.local/share/appinstaller/registry.json`
- CLI launcher → `~/.local/bin/appinstaller`
- App files (for system install) → `~/.local/lib/appinstaller/`

### AppImage metadata extraction
Uses the AppImage runtime flag `--appimage-extract-desktop-integration` which
extracts only the `.desktop` file and icon into `./squashfs-root/` without
unpacking the full AppImage payload. Falls back to `--appimage-extract` if the
first method fails. Both are run via `subprocess` in a temp directory.

### Update detection
1. Peek at the dropped file's embedded `.desktop` (via `peek_metadata()`)
2. Read `X-AppImage-Name` (preferred) or `Name` from it
3. Call `app_registry.find_by_name()` — case-insensitive match
4. If found → show `ConfirmUpdateDialog`; if not → show `ConfirmInstallDialog`
5. On update: old binary removed, new one copied to **same path**, same `.desktop`
   filename reused so launcher pins remain valid

### Threading model
All file I/O (copy, extract, chmod, subprocess) runs in `threading.Thread(daemon=True)`.
Results are posted back to the GTK main loop via `GLib.idle_add()`.
`ProgressDialog.set_message()` is also safe to call from a worker thread
because it wraps `GLib.idle_add` internally.

### CSS styling
Injected via `Gtk.CssProvider` in `ui/window.py:_load_css()`.
Classes used:
- `.drop-zone` — dashed border, subtle accent background
- `.drop-zone-hover` — stronger highlight while file is dragged over
- `.app-row` — padding for each installed-app row
- `.app-name` — bold font
- `.version-label` — smaller, dimmed metadata line
- `.section-title` — bold section header

---

## Module API summary

### `app_registry`
```python
register(name, exec_path, desktop_path, icon_path, version, file_type)
unregister(name)
all_apps() -> list[dict]           # sorted by name
find_by_name(name) -> dict | None  # case-insensitive
```
Registry key is `name.strip().lower().replace(" ", "_")`.

### `desktop_integration`
```python
install_desktop_entry(desktop_src, exec_path, icon_src, app_name=None) -> (desktop_dest, icon_dest)
generate_desktop_entry(name, exec_path, icon_src, comment, categories, terminal) -> (desktop_dest, icon_dest)
remove_desktop_entry(desktop_path, icon_path)
read_desktop_name(desktop_path) -> str | None
read_desktop_version(desktop_path) -> str | None
```
Constants: `APPS_DIR = ~/.local/share/applications`, `ICONS_DIR = ~/.local/share/icons`.

### `installer.appimage`
```python
install(src_path, progress_cb=None) -> dict   # {name, version, exec_path, desktop_path, icon_path}
update(new_src_path, existing_entry, progress_cb=None) -> dict
peek_metadata(src_path) -> dict               # {name, version} — no side effects
```

### `installer.tarball`
```python
install(src_path, progress_cb=None) -> dict
_guess_app_name(src_path) -> str   # strips extensions + version suffixes
```

### `ui.window.AppInstallerWindow`
Main window. Public surface:
- `_handle_file(path)` — classify and route a dropped/browsed file
- `_refresh_app_list()` — reload the installed apps list from registry

### `ui.dialogs`
- `ConfirmInstallDialog(parent, name, version, file_type)`
- `ConfirmUpdateDialog(parent, name, old_version, new_version)`
- `ProgressDialog(parent, title)` — `.set_message(str)` thread-safe, `.close()` to dismiss
- `ErrorDialog(parent, message)`
- `NamePromptDialog(parent, suggested)` — `.get_name() -> str`

---

## Known limitations / future work

- `.deb`, `.rpm`, `.flatpakref`, `.snap` not yet supported
- Auto-update via `appimageupdatetool` not implemented (manual re-drop only)
- No system-wide install (requires sudo — out of scope by design)
- Type 1 AppImages (very old, rare) may fail metadata extraction silently
- No sandboxing — installed AppImages run with full user permissions
- Icon resolution: only the first icon found in the AppImage is used;
  multi-resolution icon sets are not handled

---

## Running the app

```bash
# Direct (from project root)
python3 main.py

# Via installed launcher
appinstaller
```

## Regenerating icons

```bash
python3 make_icon.py   # requires ImageMagick (convert)
```

## Installing system dependencies

```bash
bash install.sh        # auto-detects apt / dnf / pacman / zypper
```

---

## Git history

- `main` branch, single initial commit `399a21a`
- Commit message: `feat: initial release of AppInstaller v1.0.0`
- 17 tracked files, 1972 lines of code

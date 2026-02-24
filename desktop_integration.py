"""
Desktop integration helpers:
- Copy icons into ~/.local/share/icons/hicolor/<size>x<size>/apps/
  (or hicolor/scalable/apps/ for SVGs)
- Write patched .desktop to ~/.local/share/applications/
- Run update-desktop-database and gtk-update-icon-cache
"""

import configparser
import os
import shutil
import struct
import subprocess
from typing import Optional

APPS_DIR = os.path.expanduser("~/.local/share/applications")
ICONS_DIR = os.path.expanduser("~/.local/share/icons")
HICOLOR_DIR = os.path.join(ICONS_DIR, "hicolor")

# Standard hicolor size buckets (used when we need to guess from pixel dims)
_HICOLOR_SIZES = [16, 22, 24, 32, 36, 48, 64, 72, 96, 128, 192, 256, 512]


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def install_desktop_entry(
    desktop_src: str,
    exec_path: str,
    icon_src: Optional[str],
    app_name: Optional[str] = None,
    icon_files: Optional[list[tuple[str, str]]] = None,
) -> tuple[str, Optional[str], list[str]]:
    """
    Patch and install a .desktop file.

    icon_files: list of (size_str, path) tuples from _extract_metadata,
                e.g. [("256x256", "/tmp/…/myapp.png"), ("scalable", "/tmp/…/myapp.svg")]
                When provided these are all installed into the hicolor tree.
    icon_src:   legacy single-icon path (used when icon_files is empty/None).

    Returns (desktop_dest_path, representative_icon_path, all_icon_paths).
    """
    os.makedirs(APPS_DIR, exist_ok=True)

    config = configparser.RawConfigParser()
    config.optionxform = str  # preserve key case
    config.read(desktop_src)

    if "Desktop Entry" not in config:
        config["Desktop Entry"] = {}

    section = config["Desktop Entry"]

    # Patch Exec= to point to the installed binary
    section["Exec"] = exec_path

    # Override name if provided (e.g. for tarballs)
    if app_name:
        section["Name"] = app_name

    # Determine icon stem from existing Icon= field if present, else fall back
    # to the filename of the first available icon source.
    existing_icon_name = section.get("Icon", "")
    icon_stem = _icon_stem(existing_icon_name, icon_src, icon_files)

    # Install icons into hicolor hierarchy
    all_icon_paths = _install_icons(icon_stem, icon_src, icon_files)

    # Set Icon= to the bare theme name (no path, no extension)
    if icon_stem:
        section["Icon"] = icon_stem

    # Write .desktop file
    desktop_dest = os.path.join(APPS_DIR, os.path.basename(desktop_src))
    with open(desktop_dest, "w") as f:
        config.write(f)

    _refresh_desktop_db()
    _refresh_icon_cache()

    representative = all_icon_paths[0] if all_icon_paths else None
    return desktop_dest, representative, all_icon_paths


def generate_desktop_entry(
    name: str,
    exec_path: str,
    icon_src: Optional[str] = None,
    comment: str = "",
    categories: str = "Utility;",
    terminal: bool = False,
    icon_files: Optional[list[tuple[str, str]]] = None,
) -> tuple[str, Optional[str], list[str]]:
    """
    Generate a minimal .desktop file when the package doesn't include one.

    Returns (desktop_dest_path, representative_icon_path, all_icon_paths).
    """
    os.makedirs(APPS_DIR, exist_ok=True)

    safe_name = name.lower().replace(" ", "-")
    icon_stem = _icon_stem("", icon_src, icon_files) or safe_name

    all_icon_paths = _install_icons(icon_stem, icon_src, icon_files)

    desktop_dest = os.path.join(APPS_DIR, f"{safe_name}.desktop")
    lines = [
        "[Desktop Entry]",
        "Type=Application",
        f"Name={name}",
        f"Exec={exec_path}",
        f"Icon={icon_stem if all_icon_paths else ''}",
        f"Comment={comment}",
        f"Categories={categories}",
        f"Terminal={'true' if terminal else 'false'}",
    ]
    with open(desktop_dest, "w") as f:
        f.write("\n".join(lines) + "\n")

    _refresh_desktop_db()
    _refresh_icon_cache()

    representative = all_icon_paths[0] if all_icon_paths else None
    return desktop_dest, representative, all_icon_paths


def remove_desktop_entry(
    desktop_path: str,
    icon_path: Optional[str],
    icon_paths: Optional[list[str]] = None,
):
    """
    Delete .desktop and all associated icon files.

    icon_paths (preferred): explicit list of all installed icon paths.
    icon_path (legacy): single icon path used by older registry entries.
    """
    # Build a de-duplicated set of paths to remove
    to_remove: set[str] = set()
    if icon_paths:
        to_remove.update(p for p in icon_paths if p)
    elif icon_path:
        to_remove.add(icon_path)

    for path in (desktop_path, *to_remove):
        if path and os.path.exists(path):
            try:
                os.remove(path)
            except OSError:
                pass

    _refresh_desktop_db()
    _refresh_icon_cache()


def read_desktop_name(desktop_path: str) -> Optional[str]:
    """Read the Name= (or X-AppImage-Name=) from a .desktop file."""
    config = configparser.RawConfigParser()
    config.optionxform = str
    config.read(desktop_path)
    if "Desktop Entry" not in config:
        return None
    section = config["Desktop Entry"]
    return section.get("X-AppImage-Name") or section.get("Name")


def read_desktop_version(desktop_path: str) -> Optional[str]:
    config = configparser.RawConfigParser()
    config.optionxform = str
    config.read(desktop_path)
    if "Desktop Entry" not in config:
        return None
    return (
        config["Desktop Entry"].get("X-AppImage-Version")
        or config["Desktop Entry"].get("Version")
    )


# ---------------------------------------------------------------------------
# Icon helpers
# ---------------------------------------------------------------------------

def _icon_stem(
    existing_name: str,
    icon_src: Optional[str],
    icon_files: Optional[list[tuple[str, str]]],
) -> str:
    """
    Derive the bare icon theme name (no path, no extension) to use for Icon=.

    Priority:
      1. existing_name if it is already a bare name (no path separators, no ext)
      2. stem of the first icon in icon_files
      3. stem of icon_src
      4. empty string
    """
    if existing_name and os.sep not in existing_name and "." not in existing_name:
        return existing_name

    # Try to get a stem from the icon_files list
    if icon_files:
        first_path = icon_files[0][1]
        stem = os.path.splitext(os.path.basename(first_path))[0]
        if stem:
            return stem

    if icon_src:
        stem = os.path.splitext(os.path.basename(icon_src))[0]
        if stem:
            return stem

    return ""


def _install_icons(
    icon_stem: str,
    icon_src: Optional[str],
    icon_files: Optional[list[tuple[str, str]]],
) -> list[str]:
    """
    Install icons into the XDG hicolor theme hierarchy.

    icon_files entries: (size_str, src_path)
      size_str examples: "256x256", "scalable", "48x48"

    Returns a list of all destination paths that were successfully installed.
    """
    installed: list[str] = []

    sources: list[tuple[str, str]] = []

    if icon_files:
        sources.extend(icon_files)

    # If we also have a flat icon_src that wasn't already covered, add it
    if icon_src and os.path.exists(icon_src):
        already = any(p == icon_src for _, p in sources)
        if not already:
            size_str = _size_str_for_icon(icon_src)
            sources.append((size_str, icon_src))

    if not sources:
        return installed

    # Use the stem of the first source as icon name if not provided
    stem = icon_stem or os.path.splitext(os.path.basename(sources[0][1]))[0]

    for size_str, src_path in sources:
        if not src_path or not os.path.exists(src_path):
            continue
        ext = os.path.splitext(src_path)[1].lower()
        dest_dir = os.path.join(HICOLOR_DIR, size_str, "apps")
        os.makedirs(dest_dir, exist_ok=True)
        dest_path = os.path.join(dest_dir, f"{stem}{ext}")
        try:
            shutil.copy2(src_path, dest_path)
            installed.append(dest_path)
        except OSError:
            pass

    return installed


def _size_str_for_icon(icon_path: str) -> str:
    """
    Return the hicolor size bucket string for a single icon file.
    e.g. "256x256", "scalable", "48x48"
    """
    ext = os.path.splitext(icon_path)[1].lower()
    if ext == ".svg":
        return "scalable"
    if ext == ".png":
        w, h = _png_dimensions(icon_path)
        if w and h:
            bucket = _nearest_hicolor_bucket(max(w, h))
            return f"{bucket}x{bucket}"
    # fallback: try to parse size from the filename itself
    name = os.path.splitext(os.path.basename(icon_path))[0]
    for part in name.replace("_", "x").split("x"):
        try:
            n = int(part)
            if 8 <= n <= 1024:
                bucket = _nearest_hicolor_bucket(n)
                return f"{bucket}x{bucket}"
        except ValueError:
            pass
    return "48x48"  # safe default


def _png_dimensions(path: str) -> tuple[Optional[int], Optional[int]]:
    """Read PNG width/height from the IHDR chunk without any extra libs."""
    try:
        with open(path, "rb") as f:
            sig = f.read(8)
            if sig != b"\x89PNG\r\n\x1a\n":
                return None, None
            f.read(4)   # IHDR chunk length
            chunk_type = f.read(4)
            if chunk_type != b"IHDR":
                return None, None
            w, h = struct.unpack(">II", f.read(8))
            return w, h
    except Exception:
        return None, None


def _nearest_hicolor_bucket(size: int) -> int:
    """Return the nearest standard hicolor bucket for the given pixel size."""
    best = _HICOLOR_SIZES[0]
    for s in _HICOLOR_SIZES:
        if s <= size:
            best = s
        else:
            break
    # If size is larger than all known buckets, use it as-is
    if size > _HICOLOR_SIZES[-1]:
        return size
    return best


# ---------------------------------------------------------------------------
# Refresh helpers
# ---------------------------------------------------------------------------

def _refresh_desktop_db():
    try:
        subprocess.run(
            ["update-desktop-database", APPS_DIR],
            check=False,
            capture_output=True,
        )
    except FileNotFoundError:
        pass  # update-desktop-database not installed — non-fatal


def _refresh_icon_cache():
    try:
        subprocess.run(
            ["gtk-update-icon-cache", "-f", "-t", HICOLOR_DIR],
            check=False,
            capture_output=True,
        )
    except FileNotFoundError:
        pass  # gtk-update-icon-cache not installed — non-fatal

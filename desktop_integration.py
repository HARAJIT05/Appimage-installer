"""
Desktop integration helpers:
- Copy icon to ~/.local/share/icons/
- Write patched .desktop to ~/.local/share/applications/
- Run update-desktop-database
"""

import configparser
import os
import shutil
import subprocess
from typing import Optional

APPS_DIR = os.path.expanduser("~/.local/share/applications")
ICONS_DIR = os.path.expanduser("~/.local/share/icons")


def install_desktop_entry(
    desktop_src: str,
    exec_path: str,
    icon_src: Optional[str],
    app_name: Optional[str] = None,
) -> tuple[str, Optional[str]]:
    """
    Patch and install a .desktop file.

    Returns (desktop_dest_path, icon_dest_path).
    """
    os.makedirs(APPS_DIR, exist_ok=True)
    os.makedirs(ICONS_DIR, exist_ok=True)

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

    # Copy icon
    icon_dest: Optional[str] = None
    if icon_src and os.path.exists(icon_src):
        icon_dest = os.path.join(ICONS_DIR, os.path.basename(icon_src))
        shutil.copy2(icon_src, icon_dest)
        section["Icon"] = icon_dest

    # Write .desktop file
    desktop_dest = os.path.join(APPS_DIR, os.path.basename(desktop_src))
    with open(desktop_dest, "w") as f:
        config.write(f)

    _refresh_desktop_db()
    return desktop_dest, icon_dest


def generate_desktop_entry(
    name: str,
    exec_path: str,
    icon_src: Optional[str] = None,
    comment: str = "",
    categories: str = "Utility;",
    terminal: bool = False,
) -> tuple[str, Optional[str]]:
    """
    Generate a minimal .desktop file when the package doesn't include one.

    Returns (desktop_dest_path, icon_dest_path).
    """
    os.makedirs(APPS_DIR, exist_ok=True)
    os.makedirs(ICONS_DIR, exist_ok=True)

    icon_dest: Optional[str] = None
    if icon_src and os.path.exists(icon_src):
        icon_dest = os.path.join(ICONS_DIR, os.path.basename(icon_src))
        shutil.copy2(icon_src, icon_dest)

    safe_name = name.lower().replace(" ", "-")
    desktop_dest = os.path.join(APPS_DIR, f"{safe_name}.desktop")

    lines = [
        "[Desktop Entry]",
        "Type=Application",
        f"Name={name}",
        f"Exec={exec_path}",
        f"Icon={icon_dest or ''}",
        f"Comment={comment}",
        f"Categories={categories}",
        f"Terminal={'true' if terminal else 'false'}",
    ]
    with open(desktop_dest, "w") as f:
        f.write("\n".join(lines) + "\n")

    _refresh_desktop_db()
    return desktop_dest, icon_dest


def remove_desktop_entry(desktop_path: str, icon_path: Optional[str]):
    """Delete .desktop and icon files."""
    for path in (desktop_path, icon_path):
        if path and os.path.exists(path):
            try:
                os.remove(path)
            except OSError:
                pass
    _refresh_desktop_db()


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
    return config["Desktop Entry"].get("X-AppImage-Version") or config["Desktop Entry"].get("Version")


def _refresh_desktop_db():
    try:
        subprocess.run(
            ["update-desktop-database", APPS_DIR],
            check=False,
            capture_output=True,
        )
    except FileNotFoundError:
        pass  # update-desktop-database not installed — non-fatal

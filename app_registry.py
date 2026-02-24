"""
App Registry — tracks apps installed by AppInstaller.
Stored at ~/.local/share/appinstaller/registry.json
"""

import json
import os
from datetime import datetime
from typing import Optional

REGISTRY_DIR = os.path.expanduser("~/.local/share/appinstaller")
REGISTRY_FILE = os.path.join(REGISTRY_DIR, "registry.json")


def _load() -> dict:
    if not os.path.exists(REGISTRY_FILE):
        return {}
    try:
        with open(REGISTRY_FILE, "r") as f:
            return json.load(f)
    except Exception:
        return {}


def _save(data: dict):
    os.makedirs(REGISTRY_DIR, exist_ok=True)
    with open(REGISTRY_FILE, "w") as f:
        json.dump(data, f, indent=2)


def register(
    name: str,
    exec_path: str,
    desktop_path: str,
    icon_path: Optional[str],
    version: Optional[str],
    file_type: str,
    icon_paths: Optional[list[str]] = None,
):
    """Add or update a registry entry."""
    data = _load()
    key = _make_key(name)
    data[key] = {
        "name": name,
        "exec_path": exec_path,
        "desktop_path": desktop_path,
        # icon_path: representative single icon (kept for backward compat)
        "icon_path": icon_path or "",
        # icon_paths: all installed icon files across hicolor size dirs
        "icon_paths": icon_paths or ([icon_path] if icon_path else []),
        "version": version or "",
        "file_type": file_type,
        "installed_at": datetime.now().isoformat(timespec="seconds"),
    }
    _save(data)


def unregister(name: str):
    """Remove a registry entry by app name."""
    data = _load()
    key = _make_key(name)
    data.pop(key, None)
    _save(data)


def all_apps() -> list[dict]:
    """Return a list of all registered apps, sorted by name."""
    data = _load()
    apps = list(data.values())
    apps.sort(key=lambda a: a.get("name", "").lower())
    return apps


def find_by_name(name: str) -> Optional[dict]:
    """Find an installed app by display name (case-insensitive)."""
    data = _load()
    key = _make_key(name)
    if key in data:
        return data[key]
    # Fuzzy fallback: check all entries
    name_lower = name.strip().lower()
    for entry in data.values():
        if entry.get("name", "").strip().lower() == name_lower:
            return entry
    return None


def _make_key(name: str) -> str:
    return name.strip().lower().replace(" ", "_")

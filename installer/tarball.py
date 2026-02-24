"""
Tarball (tar.gz / tar.xz) installer.

Steps:
1. Extract archive to ~/Applications/<app-name>/
2. Find executable(s) inside
3. Find / generate .desktop file
4. Install desktop entry + icon
5. Register in app_registry
"""

import glob
import os
import shutil
import stat
import tarfile
from typing import Callable, Optional

import app_registry
import desktop_integration


APPS_DIR = os.path.expanduser("~/Applications")


class TarballInstallError(Exception):
    pass


def install(
    src_path: str,
    progress_cb: Optional[Callable[[str], None]] = None,
) -> dict:
    """
    Install a .tar.gz / .tar.xz archive.
    Returns a dict with installation info.
    """
    os.makedirs(APPS_DIR, exist_ok=True)

    def _progress(msg: str):
        if progress_cb:
            progress_cb(msg)

    app_name = _guess_app_name(src_path)
    extract_dir = os.path.join(APPS_DIR, app_name)

    # Remove old extraction if present
    if os.path.exists(extract_dir):
        shutil.rmtree(extract_dir)
    os.makedirs(extract_dir, exist_ok=True)

    # --- Extract ---
    _progress(f"Extracting archive to ~/Applications/{app_name}/...")
    try:
        with tarfile.open(src_path, "r:*") as tar:
            tar.extractall(extract_dir)
    except tarfile.TarError as exc:
        raise TarballInstallError(f"Extraction failed: {exc}") from exc

    # Flatten single top-level directory (common pattern)
    entries = os.listdir(extract_dir)
    if len(entries) == 1:
        inner = os.path.join(extract_dir, entries[0])
        if os.path.isdir(inner):
            # Move contents up one level
            for item in os.listdir(inner):
                shutil.move(os.path.join(inner, item), extract_dir)
            os.rmdir(inner)

    # --- Find executable ---
    _progress("Locating executable...")
    exec_path = _find_executable(extract_dir, app_name)
    if exec_path:
        _make_executable(exec_path)

    # --- Find icon ---
    icon_src = _find_icon(extract_dir)

    # --- Find or generate .desktop ---
    _progress("Setting up desktop entry...")
    desktop_files = glob.glob(
        os.path.join(extract_dir, "**", "*.desktop"), recursive=True
    )
    if desktop_files:
        desktop_dest, icon_dest, all_icon_paths = desktop_integration.install_desktop_entry(
            desktop_src=desktop_files[0],
            exec_path=exec_path or extract_dir,
            icon_src=icon_src,
            app_name=app_name,
        )
    else:
        desktop_dest, icon_dest, all_icon_paths = desktop_integration.generate_desktop_entry(
            name=app_name,
            exec_path=exec_path or extract_dir,
            icon_src=icon_src,
        )

    # --- Register ---
    app_registry.register(
        name=app_name,
        exec_path=exec_path or extract_dir,
        desktop_path=desktop_dest,
        icon_path=icon_dest,
        icon_paths=all_icon_paths,
        version=None,
        file_type="tarball",
    )

    _progress("Done.")
    return {
        "name": app_name,
        "version": "",
        "exec_path": exec_path or extract_dir,
        "desktop_path": desktop_dest,
        "icon_path": icon_dest or "",
        "icon_paths": all_icon_paths,
    }


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _guess_app_name(src_path: str) -> str:
    """Strip extensions and version numbers to get a clean app name."""
    import re
    base = os.path.basename(src_path)
    for ext in (".tar.gz", ".tar.xz", ".tar.bz2", ".tar.zst", ".tgz", ".txz"):
        if base.lower().endswith(ext):
            base = base[: -len(ext)]
            break
    else:
        base = os.path.splitext(base)[0]
    # Remove version-like suffixes: -1.2.3, _1.2, -v1.0, etc.
    base = re.sub(r"[-_]v?\d[\d.\-_]*$", "", base, flags=re.IGNORECASE)
    return base or "app"


def _find_executable(root: str, preferred_name: str) -> Optional[str]:
    """
    Return the most likely main executable inside the extracted dir.
    Priority:
      1. bin/<preferred_name>
      2. Any file in bin/ that is executable
      3. A file at root level matching the app name
      4. Any executable file at the root level
    """
    # bin/ sub-dir
    bin_dir = os.path.join(root, "bin")
    if os.path.isdir(bin_dir):
        candidate = os.path.join(bin_dir, preferred_name)
        if os.path.isfile(candidate):
            return candidate
        for f in sorted(os.listdir(bin_dir)):
            fp = os.path.join(bin_dir, f)
            if os.path.isfile(fp) and _is_executable(fp):
                return fp

    # Root-level match by name
    name_candidate = os.path.join(root, preferred_name)
    if os.path.isfile(name_candidate):
        return name_candidate

    # Any executable at root
    for f in sorted(os.listdir(root)):
        fp = os.path.join(root, f)
        if os.path.isfile(fp) and _is_executable(fp):
            return fp

    # Deep search for executables
    for dirpath, _, files in os.walk(root):
        for fname in sorted(files):
            fp = os.path.join(dirpath, fname)
            if _is_executable(fp):
                return fp

    return None


def _is_executable(path: str) -> bool:
    try:
        return bool(os.stat(path).st_mode & stat.S_IXUSR)
    except OSError:
        return False


def _make_executable(path: str):
    mode = os.stat(path).st_mode
    os.chmod(path, mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def _find_icon(root: str) -> Optional[str]:
    """Look for a usable icon file within the extracted directory."""
    patterns = [
        os.path.join(root, "*.png"),
        os.path.join(root, "*.svg"),
        os.path.join(root, "share", "icons", "**", "*.png"),
        os.path.join(root, "share", "pixmaps", "*.png"),
        os.path.join(root, "**", "*.png"),
    ]
    for pattern in patterns:
        hits = glob.glob(pattern, recursive=True)
        if hits:
            return hits[0]
    return None

"""
AppImage installer.

Steps:
1. Copy AppImage to ~/Applications/
2. chmod +x
3. Extract desktop integration metadata (--appimage-extract-desktop-integration)
4. Install .desktop + icons via desktop_integration module
5. Register in app_registry
"""

import glob
import os
import shutil
import stat
import subprocess
import tempfile
from typing import Callable, Optional

import app_registry
import desktop_integration

APPS_DIR = os.path.expanduser("~/Applications")


class AppImageInstallError(Exception):
    pass


def install(
    src_path: str,
    progress_cb: Optional[Callable[[str], None]] = None,
) -> dict:
    """
    Install an AppImage.

    Returns a dict with installation info:
    {name, version, exec_path, desktop_path, icon_path, icon_paths}
    """
    os.makedirs(APPS_DIR, exist_ok=True)

    def _progress(msg: str):
        if progress_cb:
            progress_cb(msg)

    basename = os.path.basename(src_path)
    dest_path = os.path.join(APPS_DIR, basename)

    # --- Copy ---
    _progress(f"Copying {basename} to ~/Applications/...")
    shutil.copy2(src_path, dest_path)

    # --- chmod +x ---
    _progress("Setting executable permission...")
    _make_executable(dest_path)

    # --- Extract desktop metadata ---
    _progress("Extracting metadata from AppImage...")
    name, version, desktop_src, icon_src, icon_files = _extract_metadata(dest_path)

    # --- Desktop integration ---
    _progress("Installing desktop entry and icons...")
    if desktop_src:
        desktop_dest, icon_dest, all_icon_paths = desktop_integration.install_desktop_entry(
            desktop_src=desktop_src,
            exec_path=dest_path,
            icon_src=icon_src,
            icon_files=icon_files,
        )
    else:
        # No .desktop found — generate a minimal one
        name = name or os.path.splitext(basename)[0]
        desktop_dest, icon_dest, all_icon_paths = desktop_integration.generate_desktop_entry(
            name=name,
            exec_path=dest_path,
            icon_src=icon_src,
            icon_files=icon_files,
        )

    # --- Register ---
    app_registry.register(
        name=name or basename,
        exec_path=dest_path,
        desktop_path=desktop_dest,
        icon_path=icon_dest,
        icon_paths=all_icon_paths,
        version=version,
        file_type="appimage",
    )

    _progress("Done.")
    return {
        "name": name or basename,
        "version": version or "",
        "exec_path": dest_path,
        "desktop_path": desktop_dest,
        "icon_path": icon_dest or "",
        "icon_paths": all_icon_paths,
    }


def update(
    new_src_path: str,
    existing_entry: dict,
    progress_cb: Optional[Callable[[str], None]] = None,
) -> dict:
    """
    Update an existing AppImage installation with a new version.
    Replaces the binary and refreshes desktop integration.
    """
    def _progress(msg: str):
        if progress_cb:
            progress_cb(msg)

    old_exec = existing_entry.get("exec_path", "")
    old_desktop = existing_entry.get("desktop_path", "")
    old_icon = existing_entry.get("icon_path", "")
    old_icon_paths = existing_entry.get("icon_paths") or ([old_icon] if old_icon else [])

    _progress("Removing old binary...")
    if old_exec and os.path.exists(old_exec):
        os.remove(old_exec)

    # Determine destination path — reuse old filename if possible, else use new
    dest_path = old_exec if old_exec else os.path.join(
        APPS_DIR, os.path.basename(new_src_path)
    )

    _progress("Copying new AppImage...")
    os.makedirs(os.path.dirname(dest_path), exist_ok=True)
    shutil.copy2(new_src_path, dest_path)
    _make_executable(dest_path)

    _progress("Extracting updated metadata...")
    name, version, desktop_src, icon_src, icon_files = _extract_metadata(dest_path)

    _progress("Updating desktop entry and icons...")
    # Remove old desktop/icon files
    desktop_integration.remove_desktop_entry(old_desktop, old_icon, old_icon_paths)

    if desktop_src:
        # Re-use same .desktop filename for continuity
        if old_desktop:
            import configparser
            dest_desktop_name = os.path.basename(old_desktop)
            config = configparser.RawConfigParser()
            config.optionxform = str
            config.read(desktop_src)
            if "Desktop Entry" in config:
                config["Desktop Entry"]["Exec"] = dest_path
                # Let install_desktop_entry handle icon installation properly
                _os = os
                _os.makedirs(desktop_integration.APPS_DIR, exist_ok=True)
                desktop_dest_tmp = os.path.join(
                    desktop_integration.APPS_DIR, dest_desktop_name
                )
                with open(desktop_dest_tmp, "w") as f:
                    config.write(f)
                # Now do full icon install via the helper
                desktop_dest, icon_dest, all_icon_paths = desktop_integration.install_desktop_entry(
                    desktop_src=desktop_dest_tmp,
                    exec_path=dest_path,
                    icon_src=icon_src,
                    icon_files=icon_files,
                )
            else:
                desktop_dest, icon_dest, all_icon_paths = desktop_integration.install_desktop_entry(
                    desktop_src, dest_path, icon_src, icon_files=icon_files
                )
        else:
            desktop_dest, icon_dest, all_icon_paths = desktop_integration.install_desktop_entry(
                desktop_src, dest_path, icon_src, icon_files=icon_files
            )
    else:
        name = name or existing_entry.get("name", os.path.basename(dest_path))
        desktop_dest, icon_dest, all_icon_paths = desktop_integration.generate_desktop_entry(
            name=name,
            exec_path=dest_path,
            icon_src=icon_src,
            icon_files=icon_files,
        )

    app_registry.register(
        name=name or existing_entry.get("name", ""),
        exec_path=dest_path,
        desktop_path=desktop_dest,
        icon_path=icon_dest,
        icon_paths=all_icon_paths,
        version=version,
        file_type="appimage",
    )

    _progress("Update complete.")
    return {
        "name": name or existing_entry.get("name", ""),
        "version": version or "",
        "exec_path": dest_path,
        "desktop_path": desktop_dest,
        "icon_path": icon_dest or "",
        "icon_paths": all_icon_paths,
    }


def peek_metadata(src_path: str) -> dict:
    """
    Extract name/version from an AppImage without installing it.
    Used to check for existing installs before showing a dialog.
    """
    try:
        name, version, desktop_src, _, _ = _extract_metadata(src_path)
        return {"name": name or "", "version": version or ""}
    except Exception:
        return {"name": "", "version": ""}


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _make_executable(path: str):
    mode = os.stat(path).st_mode
    os.chmod(path, mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def _extract_metadata(
    appimage_path: str,
) -> tuple[
    Optional[str],
    Optional[str],
    Optional[str],
    Optional[str],
    list[tuple[str, str]],
]:
    """
    Run --appimage-extract-desktop-integration in a temp dir.

    Returns:
        (name, version, desktop_file_path, best_icon_path, icon_files)

    Where:
        desktop_file_path  — path to a stable copy of the .desktop file (or None)
        best_icon_path     — path to the "best" single icon (largest PNG or SVG) (or None)
        icon_files         — list of (size_str, path) tuples for ALL found icons,
                             copied to a stable tmp location so callers may use them
                             after this function returns.
                             size_str examples: "256x256", "scalable", "48x48"
    """
    with tempfile.TemporaryDirectory() as tmpdir:
        try:
            result = subprocess.run(
                [appimage_path, "--appimage-extract-desktop-integration"],
                cwd=tmpdir,
                capture_output=True,
                timeout=30,
                env={**os.environ, "APPIMAGE": appimage_path},
            )
        except (subprocess.TimeoutExpired, PermissionError, OSError):
            # Fallback: try full extract just to get .desktop
            try:
                subprocess.run(
                    [appimage_path, "--appimage-extract"],
                    cwd=tmpdir,
                    capture_output=True,
                    timeout=60,
                    env={**os.environ, "APPIMAGE": appimage_path},
                )
            except Exception:
                return None, None, None, None, []

        squashfs_root = os.path.join(tmpdir, "squashfs-root")
        if not os.path.isdir(squashfs_root):
            return None, None, None, None, []

        # ------------------------------------------------------------------
        # Find .desktop file
        # ------------------------------------------------------------------
        desktop_files = glob.glob(os.path.join(squashfs_root, "*.desktop"))
        if not desktop_files:
            desktop_files = glob.glob(
                os.path.join(squashfs_root, "**", "*.desktop"), recursive=True
            )

        # ------------------------------------------------------------------
        # Collect icons from the hicolor theme tree first (preferred),
        # then fall back to root-level icons.
        # ------------------------------------------------------------------
        # icon_candidates: list of (size_str, abs_path)
        icon_candidates: list[tuple[str, str]] = []

        hicolor_root = os.path.join(squashfs_root, "usr", "share", "icons", "hicolor")
        if os.path.isdir(hicolor_root):
            for size_dir in sorted(os.listdir(hicolor_root)):
                apps_dir = os.path.join(hicolor_root, size_dir, "apps")
                if not os.path.isdir(apps_dir):
                    continue
                for fname in os.listdir(apps_dir):
                    fpath = os.path.join(apps_dir, fname)
                    if os.path.isfile(fpath) and _is_icon(fname):
                        icon_candidates.append((size_dir, fpath))

        # Also check the AppImage root for standalone icon files (common in
        # older AppImages that don't use the hicolor tree)
        root_icons = (
            glob.glob(os.path.join(squashfs_root, "*.png"))
            + glob.glob(os.path.join(squashfs_root, "*.svg"))
            + glob.glob(os.path.join(squashfs_root, "*.xpm"))
        )
        for fpath in root_icons:
            # Avoid duplicates if somehow the hicolor search already found it
            already = any(p == fpath for _, p in icon_candidates)
            if not already:
                size_str = desktop_integration._size_str_for_icon(fpath)
                icon_candidates.append((size_str, fpath))

        # ------------------------------------------------------------------
        # Parse name/version from .desktop
        # ------------------------------------------------------------------
        name: Optional[str] = None
        version: Optional[str] = None
        desktop_dest: Optional[str] = None

        if desktop_files:
            import configparser as _cp
            cfg = _cp.RawConfigParser()
            cfg.optionxform = str
            cfg.read(desktop_files[0])
            if "Desktop Entry" in cfg:
                sec = cfg["Desktop Entry"]
                name = sec.get("X-AppImage-Name") or sec.get("Name")
                version = sec.get("X-AppImage-Version") or sec.get("Version")

        # ------------------------------------------------------------------
        # Copy everything to a stable temp location (the tmpdir TemporaryDirectory
        # is about to be cleaned up when the `with` block exits).
        # ------------------------------------------------------------------
        stable_tmp = tempfile.mkdtemp(prefix="appinstaller_")

        if desktop_files:
            desktop_dest = os.path.join(stable_tmp, os.path.basename(desktop_files[0]))
            shutil.copy2(desktop_files[0], desktop_dest)

        stable_icon_files: list[tuple[str, str]] = []
        for size_str, src_path in icon_candidates:
            fname = os.path.basename(src_path)
            dest = os.path.join(stable_tmp, f"{size_str}__{fname}")
            try:
                shutil.copy2(src_path, dest)
                stable_icon_files.append((size_str, dest))
            except OSError:
                pass

        # Best single icon: prefer largest PNG, then SVG, then anything
        best_icon: Optional[str] = _best_icon(stable_icon_files)

        return name, version, desktop_dest, best_icon, stable_icon_files


def _is_icon(filename: str) -> bool:
    return filename.lower().endswith((".png", ".svg", ".xpm"))


def _best_icon(icon_files: list[tuple[str, str]]) -> Optional[str]:
    """
    Pick the single best icon from a list of (size_str, path) tuples.
    Preference: largest PNG > SVG > XPM.
    """
    if not icon_files:
        return None

    pngs = [(s, p) for s, p in icon_files if p.lower().endswith(".png")]
    svgs = [(s, p) for s, p in icon_files if p.lower().endswith(".svg")]

    if pngs:
        def _png_sort_key(item: tuple[str, str]) -> int:
            size_str = item[0]
            # "256x256" → 256, "scalable" → 0
            try:
                return int(size_str.split("x")[0])
            except ValueError:
                return 0
        pngs.sort(key=_png_sort_key, reverse=True)
        return pngs[0][1]

    if svgs:
        return svgs[0][1]

    return icon_files[0][1]

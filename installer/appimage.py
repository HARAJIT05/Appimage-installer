"""
AppImage installer.

Steps:
1. Copy AppImage to ~/Applications/
2. chmod +x
3. Extract desktop integration metadata (--appimage-extract-desktop-integration)
4. Install .desktop + icon via desktop_integration module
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
    {name, version, exec_path, desktop_path, icon_path}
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
    name, version, desktop_src, icon_src = _extract_metadata(dest_path)

    # --- Desktop integration ---
    _progress("Installing desktop entry...")
    if desktop_src:
        desktop_dest, icon_dest = desktop_integration.install_desktop_entry(
            desktop_src=desktop_src,
            exec_path=dest_path,
            icon_src=icon_src,
        )
    else:
        # No .desktop found — generate a minimal one
        name = name or os.path.splitext(basename)[0]
        desktop_dest, icon_dest = desktop_integration.generate_desktop_entry(
            name=name,
            exec_path=dest_path,
            icon_src=icon_src,
        )

    # --- Register ---
    app_registry.register(
        name=name or basename,
        exec_path=dest_path,
        desktop_path=desktop_dest,
        icon_path=icon_dest,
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
    name, version, desktop_src, icon_src = _extract_metadata(dest_path)

    _progress("Updating desktop entry...")
    # Remove old desktop/icon files
    desktop_integration.remove_desktop_entry(old_desktop, old_icon)

    if desktop_src:
        # Re-use same .desktop filename for continuity
        if old_desktop:
            dest_desktop_name = os.path.basename(old_desktop)
            import configparser
            config = configparser.RawConfigParser()
            config.optionxform = str
            config.read(desktop_src)
            if "Desktop Entry" in config:
                config["Desktop Entry"]["Exec"] = dest_path
                if icon_src and os.path.exists(icon_src):
                    import shutil as _sh
                    icon_dest_path = os.path.join(
                        desktop_integration.ICONS_DIR, os.path.basename(icon_src)
                    )
                    _sh.copy2(icon_src, icon_dest_path)
                    config["Desktop Entry"]["Icon"] = icon_dest_path
                else:
                    icon_dest_path = None
                import os as _os
                _os.makedirs(desktop_integration.APPS_DIR, exist_ok=True)
                desktop_dest = os.path.join(
                    desktop_integration.APPS_DIR, dest_desktop_name
                )
                with open(desktop_dest, "w") as f:
                    config.write(f)
                desktop_integration._refresh_desktop_db()
                icon_dest = icon_dest_path
            else:
                desktop_dest, icon_dest = desktop_integration.install_desktop_entry(
                    desktop_src, dest_path, icon_src
                )
        else:
            desktop_dest, icon_dest = desktop_integration.install_desktop_entry(
                desktop_src, dest_path, icon_src
            )
    else:
        name = name or existing_entry.get("name", os.path.basename(dest_path))
        desktop_dest, icon_dest = desktop_integration.generate_desktop_entry(
            name=name,
            exec_path=dest_path,
            icon_src=icon_src,
        )

    app_registry.register(
        name=name or existing_entry.get("name", ""),
        exec_path=dest_path,
        desktop_path=desktop_dest,
        icon_path=icon_dest,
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
    }


def peek_metadata(src_path: str) -> dict:
    """
    Extract name/version from an AppImage without installing it.
    Used to check for existing installs before showing a dialog.
    """
    try:
        name, version, desktop_src, _ = _extract_metadata(src_path)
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
) -> tuple[Optional[str], Optional[str], Optional[str], Optional[str]]:
    """
    Run --appimage-extract-desktop-integration in a temp dir.
    Returns (name, version, desktop_file_path, icon_file_path).
    All values may be None if extraction fails.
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
                return None, None, None, None

        squashfs_root = os.path.join(tmpdir, "squashfs-root")
        if not os.path.isdir(squashfs_root):
            return None, None, None, None

        # Find .desktop
        desktop_files = glob.glob(os.path.join(squashfs_root, "*.desktop"))
        if not desktop_files:
            desktop_files = glob.glob(
                os.path.join(squashfs_root, "**", "*.desktop"), recursive=True
            )

        # Find icon
        icon_files = (
            glob.glob(os.path.join(squashfs_root, "*.png"))
            + glob.glob(os.path.join(squashfs_root, "*.svg"))
            + glob.glob(os.path.join(squashfs_root, "*.xpm"))
        )

        name: Optional[str] = None
        version: Optional[str] = None
        desktop_dest: Optional[str] = None
        icon_dest: Optional[str] = None

        if desktop_files:
            import configparser as _cp
            cfg = _cp.RawConfigParser()
            cfg.optionxform = str
            cfg.read(desktop_files[0])
            if "Desktop Entry" in cfg:
                sec = cfg["Desktop Entry"]
                name = sec.get("X-AppImage-Name") or sec.get("Name")
                version = sec.get("X-AppImage-Version") or sec.get("Version")

            # Copy .desktop to a stable temp location (tmpdir will be deleted,
            # but we need caller to use it before that — so copy to a new tmp)
            import tempfile as _tf
            stable_tmp = _tf.mkdtemp(prefix="appinstaller_")
            desktop_dest = os.path.join(stable_tmp, os.path.basename(desktop_files[0]))
            shutil.copy2(desktop_files[0], desktop_dest)

            if icon_files:
                icon_dest = os.path.join(stable_tmp, os.path.basename(icon_files[0]))
                shutil.copy2(icon_files[0], icon_dest)

        elif icon_files:
            import tempfile as _tf
            stable_tmp = _tf.mkdtemp(prefix="appinstaller_")
            icon_dest = os.path.join(stable_tmp, os.path.basename(icon_files[0]))
            shutil.copy2(icon_files[0], icon_dest)

        return name, version, desktop_dest, icon_dest

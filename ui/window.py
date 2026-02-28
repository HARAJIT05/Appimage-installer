"""
Main application window.

Layout:
  ┌─────────────────────────────────────────┐
  │  AppInstaller                           │
  ├─────────────────────────────────────────┤
  │  ┌─────────────────────────────────┐    │
  │  │  Drop zone (AppImage / tar.gz)  │    │
  │  └─────────────────────────────────┘    │
  │                                         │
  │  Installed Apps                         │
  │  ┌─────────────────────────────────┐    │
  │  │  [icon] Name  version  [Remove] │    │
  │  └─────────────────────────────────┘    │
  └─────────────────────────────────────────┘
"""

import os
import threading
from typing import Optional

import gi
gi.require_version("Gtk", "4.0")
from gi.repository import Gtk, Gdk, Gio, GLib, GdkPixbuf

import app_registry
from ui.dialogs import (
    ConfirmInstallDialog,
    ConfirmUpdateDialog,
    ConfirmRemoveDialog,
    ProgressDialog,
    ErrorDialog,
    NamePromptDialog,
)


# ---------------------------------------------------------------------------
# CSS
# ---------------------------------------------------------------------------

_CSS = b"""
.drop-zone {
    border: 3px dashed alpha(@accent_color, 0.5);
    border-radius: 16px;
    background: alpha(@accent_color, 0.04);
    transition: background 200ms, border-color 200ms;
}
.drop-zone-hover {
    border-color: @accent_color;
    background: alpha(@accent_color, 0.12);
}
.app-row {
    padding: 8px 4px;
}
.app-name {
    font-weight: bold;
}
.version-label {
    font-size: 0.85em;
}
.section-title {
    font-weight: bold;
    font-size: 1.05em;
}
"""


def _load_css():
    provider = Gtk.CssProvider()
    provider.load_from_data(_CSS)
    Gtk.StyleContext.add_provider_for_display(
        Gdk.Display.get_default(),
        provider,
        Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION,
    )


# ---------------------------------------------------------------------------
# File type classification
# ---------------------------------------------------------------------------

def _classify_file(path: str) -> Optional[str]:
    """Return 'appimage', 'tar', or None for unsupported."""
    name = os.path.basename(path).lower()
    if name.endswith(".appimage"):
        return "appimage"
    for ext in (".tar.gz", ".tar.xz", ".tar.bz2", ".tar.zst", ".tgz", ".txz"):
        if name.endswith(ext):
            return "tar"
    # MIME fallback via GIO
    try:
        gfile = Gio.File.new_for_path(path)
        info = gfile.query_info("standard::content-type", Gio.FileQueryInfoFlags.NONE, None)
        mime = info.get_content_type() or ""
        if "appimage" in mime:
            return "appimage"
        if any(k in mime for k in ("tar", "gzip", "xz", "bzip")):
            return "tar"
    except Exception:
        pass
    return None


# ---------------------------------------------------------------------------
# App Row Widget
# ---------------------------------------------------------------------------

class AppRow(Gtk.Box):
    """A single row in the installed apps list."""

    def __init__(self, entry: dict, on_remove):
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        self.add_css_class("app-row")
        self._entry = entry
        self._on_remove = on_remove

        # Icon
        icon_widget = self._build_icon(entry.get("icon_path", ""))
        self.append(icon_widget)

        # Info
        info_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        info_box.set_hexpand(True)

        name_label = Gtk.Label(label=entry.get("name", "Unknown"))
        name_label.set_xalign(0.0)
        name_label.add_css_class("app-name")
        info_box.append(name_label)

        meta_parts = []
        if entry.get("version"):
            meta_parts.append(f"v{entry['version']}")
        if entry.get("file_type"):
            meta_parts.append(entry["file_type"].upper())
        if entry.get("installed_at"):
            meta_parts.append(f"installed {entry['installed_at'][:10]}")

        if meta_parts:
            meta_label = Gtk.Label(label="  ·  ".join(meta_parts))
            meta_label.set_xalign(0.0)
            meta_label.add_css_class("dim-label")
            meta_label.add_css_class("version-label")
            info_box.append(meta_label)

        self.append(info_box)

        # Remove button
        remove_btn = Gtk.Button(label="Remove")
        remove_btn.add_css_class("destructive-action")
        remove_btn.set_valign(Gtk.Align.CENTER)
        remove_btn.connect("clicked", self._on_remove_clicked)
        self.append(remove_btn)

    def _build_icon(self, icon_path: str) -> Gtk.Widget:
        size = 40
        if icon_path and os.path.exists(icon_path):
            try:
                pixbuf = GdkPixbuf.Pixbuf.new_from_file_at_size(icon_path, size, size)
                image = Gtk.Image.new_from_pixbuf(pixbuf)
                image.set_size_request(size, size)
                return image
            except Exception:
                pass
        icon = Gtk.Image.new_from_icon_name("application-x-executable")
        icon.set_pixel_size(size)
        return icon

    def _on_remove_clicked(self, _btn):
        self._on_remove(self._entry)


# ---------------------------------------------------------------------------
# Main Window
# ---------------------------------------------------------------------------

class AppInstallerWindow(Gtk.ApplicationWindow):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.set_title("AppInstaller")
        self.set_default_size(640, 560)
        self.set_resizable(True)

        _load_css()

        # Root scroll
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.set_child(scroll)

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        root.set_margin_top(24)
        root.set_margin_bottom(24)
        root.set_margin_start(24)
        root.set_margin_end(24)
        scroll.set_child(root)

        # Header
        header_label = Gtk.Label()
        header_label.set_markup("<b><big>AppInstaller</big></b>")
        header_label.set_xalign(0.0)
        header_label.set_margin_bottom(4)
        root.append(header_label)

        sub_label = Gtk.Label(label="Drag and drop an AppImage or tar.gz/tar.xz to install it")
        sub_label.set_xalign(0.0)
        sub_label.add_css_class("dim-label")
        sub_label.set_margin_bottom(20)
        root.append(sub_label)

        # Drop zone
        self._drop_zone = self._build_drop_zone()
        root.append(self._drop_zone)

        # Separator
        sep = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
        sep.set_margin_top(24)
        sep.set_margin_bottom(16)
        root.append(sep)

        # Search state
        self._search_query = ""

        # Installed apps section header
        apps_header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        apps_header.set_margin_bottom(8)
        apps_title = Gtk.Label(label="Installed Apps")
        apps_title.add_css_class("section-title")
        apps_title.set_xalign(0.0)
        apps_title.set_hexpand(True)
        apps_header.append(apps_title)

        refresh_btn = Gtk.Button(label="Refresh")
        refresh_btn.connect("clicked", lambda _: self._refresh_app_list())
        apps_header.append(refresh_btn)
        root.append(apps_header)

        # Search entry
        self._search_entry = Gtk.SearchEntry()
        self._search_entry.set_placeholder_text("Search installed apps…")
        self._search_entry.set_margin_bottom(8)
        self._search_entry.connect("search-changed", self._on_search_changed)
        self._search_entry.connect("stop-search", lambda _: self._clear_search())
        root.append(self._search_entry)

        # Apps list container
        self._apps_list_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        root.append(self._apps_list_box)

        self._empty_label = Gtk.Label(label="No apps installed yet.")
        self._empty_label.add_css_class("dim-label")
        self._empty_label.set_margin_top(8)
        self._apps_list_box.append(self._empty_label)

        # Status bar
        self._status_label = Gtk.Label(label="")
        self._status_label.set_xalign(0.0)
        self._status_label.add_css_class("dim-label")
        self._status_label.set_margin_top(12)
        root.append(self._status_label)

        self._refresh_app_list()

    # ------------------------------------------------------------------
    # Drop Zone
    # ------------------------------------------------------------------

    def _build_drop_zone(self) -> Gtk.Widget:
        frame = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        frame.add_css_class("drop-zone")
        frame.set_size_request(-1, 160)
        frame.set_halign(Gtk.Align.FILL)
        frame.set_valign(Gtk.Align.CENTER)
        frame.set_margin_bottom(0)

        icon = Gtk.Image.new_from_icon_name("document-open-symbolic")
        icon.set_pixel_size(48)
        icon.set_margin_top(24)
        frame.append(icon)

        label = Gtk.Label()
        label.set_markup("<b>Drop your application here</b>")
        frame.append(label)

        sub = Gtk.Label(label=".AppImage  ·  .tar.gz  ·  .tar.xz")
        sub.add_css_class("dim-label")
        sub.set_margin_bottom(24)
        frame.append(sub)

        # Also provide a "Browse" button
        browse_btn = Gtk.Button(label="Browse for file...")
        browse_btn.set_halign(Gtk.Align.CENTER)
        browse_btn.set_margin_bottom(20)
        browse_btn.connect("clicked", self._on_browse_clicked)
        frame.append(browse_btn)

        # Drag-and-drop controller
        drop_target = Gtk.DropTarget.new(Gio.File, Gdk.DragAction.COPY)
        drop_target.connect("drop", self._on_file_dropped)
        drop_target.connect("enter", self._on_drop_enter)
        drop_target.connect("leave", self._on_drop_leave)
        frame.add_controller(drop_target)

        self._drop_frame = frame
        return frame

    def _on_drop_enter(self, _target, _x, _y):
        self._drop_frame.add_css_class("drop-zone-hover")
        return Gdk.DragAction.COPY

    def _on_drop_leave(self, _target):
        self._drop_frame.remove_css_class("drop-zone-hover")

    def _on_file_dropped(self, _target, value, _x, _y) -> bool:
        self._drop_frame.remove_css_class("drop-zone-hover")
        if not isinstance(value, Gio.File):
            return False
        file_path = value.get_path()
        if not file_path:
            return False
        self._handle_file(file_path)
        return True

    def _on_browse_clicked(self, _btn):
        dialog = Gtk.FileDialog()
        dialog.set_title("Select Application File")
        filter_store = Gio.ListStore.new(Gtk.FileFilter)

        f_all = Gtk.FileFilter()
        f_all.set_name("Supported Files (AppImage, tar.gz, tar.xz)")
        f_all.add_pattern("*.AppImage")
        f_all.add_pattern("*.appimage")
        f_all.add_pattern("*.tar.gz")
        f_all.add_pattern("*.tar.xz")
        f_all.add_pattern("*.tar.bz2")
        f_all.add_pattern("*.tgz")
        filter_store.append(f_all)

        f_any = Gtk.FileFilter()
        f_any.set_name("All Files")
        f_any.add_pattern("*")
        filter_store.append(f_any)

        dialog.set_filters(filter_store)
        dialog.open(self, None, self._on_browse_result)

    def _on_browse_result(self, dialog, result):
        try:
            gfile = dialog.open_finish(result)
            if gfile:
                self._handle_file(gfile.get_path())
        except GLib.Error:
            pass

    # ------------------------------------------------------------------
    # File handling — classify, detect update, confirm, install
    # ------------------------------------------------------------------

    def _handle_file(self, file_path: str):
        file_type = _classify_file(file_path)
        if file_type is None:
            self._show_error(
                f"Unsupported file type.\n\nSupported: .AppImage, .tar.gz, .tar.xz\n\nFile: {os.path.basename(file_path)}"
            )
            return

        if file_type == "appimage":
            self._handle_appimage(file_path)
        elif file_type == "tar":
            self._handle_tarball(file_path)

    def _handle_appimage(self, file_path: str):
        from installer.appimage import peek_metadata, install, update, AppImageInstallError

        # Peek at metadata in a thread to avoid blocking the UI
        self._set_status("Reading AppImage metadata...")

        def _peek():
            meta = peek_metadata(file_path)
            GLib.idle_add(self._appimage_after_peek, file_path, meta)

        threading.Thread(target=_peek, daemon=True).start()

    def _appimage_after_peek(self, file_path: str, meta: dict):
        self._set_status("")
        name = meta.get("name", "") or os.path.splitext(os.path.basename(file_path))[0]
        version = meta.get("version", "")

        # Check for existing install
        existing = app_registry.find_by_name(name) if name else None

        if existing:
            dlg = ConfirmUpdateDialog(
                self,
                name=name,
                old_version=existing.get("version", ""),
                new_version=version,
            )
            dlg.connect("response", lambda d, r: (
                d.destroy(),
                self._run_appimage_update(file_path, existing)
                if r == Gtk.ResponseType.OK else None
            ))
            dlg.present()
        else:
            dlg = ConfirmInstallDialog(self, name=name, version=version, file_type="AppImage")
            dlg.connect("response", lambda d, r: (
                d.destroy(),
                self._run_appimage_install(file_path)
                if r == Gtk.ResponseType.OK else None
            ))
            dlg.present()

    def _run_appimage_install(self, file_path: str):
        from installer.appimage import install, AppImageInstallError

        progress = ProgressDialog(self, "Installing AppImage...")
        progress.present()

        def _work():
            try:
                result = install(file_path, progress_cb=progress.set_message)
                GLib.idle_add(self._on_install_success, progress, result)
            except Exception as exc:
                GLib.idle_add(self._on_install_error, progress, str(exc))

        threading.Thread(target=_work, daemon=True).start()

    def _run_appimage_update(self, file_path: str, existing: dict):
        from installer.appimage import update, AppImageInstallError

        progress = ProgressDialog(self, "Updating...")
        progress.present()

        def _work():
            try:
                result = update(file_path, existing, progress_cb=progress.set_message)
                GLib.idle_add(self._on_install_success, progress, result, True)
            except Exception as exc:
                GLib.idle_add(self._on_install_error, progress, str(exc))

        threading.Thread(target=_work, daemon=True).start()

    def _handle_tarball(self, file_path: str):
        from installer.tarball import _guess_app_name

        suggested_name = _guess_app_name(file_path)
        existing = app_registry.find_by_name(suggested_name)

        if existing:
            # Treat re-drop of same-named tarball as update
            dlg = ConfirmUpdateDialog(
                self,
                name=suggested_name,
                old_version=existing.get("version", ""),
                new_version="",
            )
            dlg.connect("response", lambda d, r: (
                d.destroy(),
                self._run_tarball_install(file_path)
                if r == Gtk.ResponseType.OK else None
            ))
            dlg.present()
        else:
            dlg = ConfirmInstallDialog(
                self, name=suggested_name, version="", file_type="tar.gz/xz"
            )
            dlg.connect("response", lambda d, r: (
                d.destroy(),
                self._run_tarball_install(file_path)
                if r == Gtk.ResponseType.OK else None
            ))
            dlg.present()

    def _run_tarball_install(self, file_path: str):
        from installer.tarball import install, TarballInstallError

        progress = ProgressDialog(self, "Installing archive...")
        progress.present()

        def _work():
            try:
                result = install(file_path, progress_cb=progress.set_message)
                GLib.idle_add(self._on_install_success, progress, result)
            except Exception as exc:
                GLib.idle_add(self._on_install_error, progress, str(exc))

        threading.Thread(target=_work, daemon=True).start()

    # ------------------------------------------------------------------
    # Install callbacks (run on main thread via idle_add)
    # ------------------------------------------------------------------

    def _on_install_success(self, progress: ProgressDialog, result: dict, is_update: bool = False):
        progress.close()
        name = result.get("name", "Application")
        verb = "updated" if is_update else "installed"
        self._set_status(f"{name} {verb} successfully.")
        self._refresh_app_list()

    def _on_install_error(self, progress: ProgressDialog, message: str):
        progress.close()
        self._show_error(message)

    # ------------------------------------------------------------------
    # Installed apps list
    # ------------------------------------------------------------------

    def _refresh_app_list(self):
        # Clear existing rows
        child = self._apps_list_box.get_first_child()
        while child:
            nxt = child.get_next_sibling()
            self._apps_list_box.remove(child)
            child = nxt

        apps = app_registry.all_apps()

        # Apply search filter
        query = self._search_query
        if query:
            apps = [
                a for a in apps
                if query in a.get("name", "").lower()
                or query in a.get("file_type", "").lower()
                or query in a.get("version", "").lower()
            ]

        if not apps:
            if query:
                no_results = Gtk.Label(label=f'No results for "{self._search_entry.get_text().strip()}"')
            else:
                no_results = self._empty_label
            no_results.add_css_class("dim-label")
            no_results.set_margin_top(8)
            self._apps_list_box.append(no_results)
            return

        for entry in apps:
            row = AppRow(entry, on_remove=self._on_remove_app)
            separator = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
            self._apps_list_box.append(row)
            self._apps_list_box.append(separator)

    def _on_search_changed(self, entry):
        self._search_query = entry.get_text().strip().lower()
        self._refresh_app_list()

    def _clear_search(self):
        self._search_entry.set_text("")
        self._search_query = ""
        self._refresh_app_list()

    def _on_remove_app(self, entry: dict):
        dlg = ConfirmRemoveDialog(self, name=entry.get("name", ""))

        def _on_response(d, response):
            d.destroy()
            if response == Gtk.ResponseType.OK:
                self._do_remove(entry)

        dlg.connect("response", _on_response)
        dlg.present()

    def _do_remove(self, entry: dict):
        import desktop_integration

        exec_path = entry.get("exec_path", "")
        desktop_path = entry.get("desktop_path", "")
        icon_path = entry.get("icon_path", "")

        # Remove binary / extracted dir
        if exec_path and os.path.exists(exec_path):
            try:
                if os.path.isdir(exec_path):
                    import shutil
                    shutil.rmtree(exec_path)
                else:
                    os.remove(exec_path)
                    # For AppImages also try to remove parent dir if empty
                    parent = os.path.dirname(exec_path)
                    try:
                        if parent != os.path.expanduser("~/Applications"):
                            os.rmdir(parent)
                    except OSError:
                        pass
            except OSError as e:
                self._show_error(f"Could not remove application file:\n{e}")
                return

        icon_paths = entry.get("icon_paths") or ([icon_path] if icon_path else [])
        desktop_integration.remove_desktop_entry(desktop_path, icon_path, icon_paths)
        app_registry.unregister(entry.get("name", ""))
        self._set_status(f"{entry.get('name', 'App')} removed.")
        self._refresh_app_list()

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _set_status(self, msg: str):
        self._status_label.set_text(msg)

    def _show_error(self, message: str):
        dlg = ErrorDialog(self, message)
        dlg.connect("response", lambda d, _: d.destroy())
        dlg.present()

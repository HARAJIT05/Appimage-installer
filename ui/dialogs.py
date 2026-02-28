"""
Dialogs used by AppInstaller:
- ConfirmInstallDialog  — ask user to confirm a fresh install
- ConfirmUpdateDialog   — ask user to confirm an update (shows old vs new)
- ProgressDialog        — spinner + message while work runs in background
- ErrorDialog           — simple error message
- NamePromptDialog      — ask user for an app name (tarball fallback)
"""

import gi
gi.require_version("Gtk", "4.0")
from gi.repository import Gtk, GLib


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_dialog(parent, title: str, modal: bool = True) -> Gtk.Dialog:
    dlg = Gtk.Dialog(title=title, transient_for=parent, modal=modal)
    dlg.set_default_size(400, -1)
    return dlg


# ---------------------------------------------------------------------------
# Confirm Install
# ---------------------------------------------------------------------------

class ConfirmInstallDialog(Gtk.Dialog):
    """Show app info and ask the user to confirm installation."""

    def __init__(self, parent, name: str, version: str, file_type: str):
        super().__init__(title="Install Application", transient_for=parent, modal=True)
        self.set_default_size(420, -1)
        self.add_button("Cancel", Gtk.ResponseType.CANCEL)
        install_btn = self.add_button("Install", Gtk.ResponseType.OK)
        install_btn.add_css_class("suggested-action")

        box = self.get_content_area()
        box.set_spacing(12)
        box.set_margin_top(20)
        box.set_margin_bottom(20)
        box.set_margin_start(24)
        box.set_margin_end(24)

        icon_label = Gtk.Label(label="")
        icon_label.set_markup('<span font="32">📦</span>')
        box.append(icon_label)

        title_label = Gtk.Label()
        title_label.set_markup(f"<b><big>Install {GLib.markup_escape_text(name or 'Application')}</big></b>")
        title_label.set_wrap(True)
        title_label.set_xalign(0.5)
        box.append(title_label)

        grid = Gtk.Grid()
        grid.set_row_spacing(4)
        grid.set_column_spacing(16)
        grid.set_halign(Gtk.Align.CENTER)

        def _add_row(row, key, val):
            if not val:
                return
            k = Gtk.Label(label=key)
            k.add_css_class("dim-label")
            k.set_xalign(1.0)
            v = Gtk.Label(label=val)
            v.set_xalign(0.0)
            grid.attach(k, 0, row, 1, 1)
            grid.attach(v, 1, row, 1, 1)

        _add_row(0, "Type:", file_type.upper() if file_type else "")
        _add_row(1, "Version:", version)

        note = Gtk.Label(label="The application will be installed to ~/Applications/\nand added to your application menu.")
        note.set_wrap(True)
        note.set_xalign(0.5)
        note.add_css_class("dim-label")

        box.append(grid)
        box.append(note)


# ---------------------------------------------------------------------------
# Confirm Update
# ---------------------------------------------------------------------------

class ConfirmUpdateDialog(Gtk.Dialog):
    """Show old vs new version and ask the user to confirm an update."""

    def __init__(self, parent, name: str, old_version: str, new_version: str):
        super().__init__(title="Update Application", transient_for=parent, modal=True)
        self.set_default_size(420, -1)
        self.add_button("Cancel", Gtk.ResponseType.CANCEL)
        update_btn = self.add_button("Update", Gtk.ResponseType.OK)
        update_btn.add_css_class("suggested-action")

        box = self.get_content_area()
        box.set_spacing(12)
        box.set_margin_top(20)
        box.set_margin_bottom(20)
        box.set_margin_start(24)
        box.set_margin_end(24)

        icon_label = Gtk.Label()
        icon_label.set_markup('<span font="32">🔄</span>')
        box.append(icon_label)

        title_label = Gtk.Label()
        title_label.set_markup(
            f"<b><big>Update {GLib.markup_escape_text(name)}</big></b>"
        )
        title_label.set_xalign(0.5)
        box.append(title_label)

        grid = Gtk.Grid()
        grid.set_row_spacing(4)
        grid.set_column_spacing(16)
        grid.set_halign(Gtk.Align.CENTER)

        def _row(r, key, val):
            k = Gtk.Label(label=key)
            k.add_css_class("dim-label")
            k.set_xalign(1.0)
            v = Gtk.Label(label=val or "unknown")
            v.set_xalign(0.0)
            grid.attach(k, 0, r, 1, 1)
            grid.attach(v, 1, r, 1, 1)

        _row(0, "Installed version:", old_version or "unknown")
        _row(1, "New version:", new_version or "unknown")
        box.append(grid)

        note = Gtk.Label(label="The old version will be replaced.")
        note.add_css_class("dim-label")
        note.set_xalign(0.5)
        box.append(note)


# ---------------------------------------------------------------------------
# Progress Dialog
# ---------------------------------------------------------------------------

class ProgressDialog(Gtk.Dialog):
    """Non-closeable spinner dialog shown while background work runs."""

    def __init__(self, parent, title: str = "Installing..."):
        super().__init__(title=title, transient_for=parent, modal=True)
        self.set_deletable(False)
        self.set_default_size(320, -1)

        box = self.get_content_area()
        box.set_spacing(16)
        box.set_margin_top(24)
        box.set_margin_bottom(24)
        box.set_margin_start(24)
        box.set_margin_end(24)

        self._spinner = Gtk.Spinner()
        self._spinner.set_size_request(48, 48)
        self._spinner.start()
        box.append(self._spinner)

        self._label = Gtk.Label(label="Please wait...")
        self._label.set_wrap(True)
        self._label.set_xalign(0.5)
        box.append(self._label)

    def set_message(self, msg: str):
        GLib.idle_add(self._label.set_text, msg)

    def close(self):
        self._spinner.stop()
        self.response(Gtk.ResponseType.OK)
        self.destroy()


# ---------------------------------------------------------------------------
# Error Dialog
# ---------------------------------------------------------------------------

class ErrorDialog(Gtk.Dialog):
    def __init__(self, parent, message: str):
        super().__init__(title="Error", transient_for=parent, modal=True)
        self.set_default_size(400, -1)
        self.add_button("OK", Gtk.ResponseType.OK)

        box = self.get_content_area()
        box.set_spacing(12)
        box.set_margin_top(20)
        box.set_margin_bottom(20)
        box.set_margin_start(24)
        box.set_margin_end(24)

        icon_label = Gtk.Label()
        icon_label.set_markup('<span font="32">⚠</span>')
        box.append(icon_label)

        title_label = Gtk.Label()
        title_label.set_markup("<b>An error occurred</b>")
        title_label.set_xalign(0.5)
        box.append(title_label)

        msg_label = Gtk.Label(label=message)
        msg_label.set_wrap(True)
        msg_label.set_xalign(0.5)
        msg_label.add_css_class("dim-label")
        box.append(msg_label)


# ---------------------------------------------------------------------------
# Confirm Remove Dialog
# ---------------------------------------------------------------------------

class ConfirmRemoveDialog(Gtk.Dialog):
    """Ask the user to confirm removal of an installed app."""

    def __init__(self, parent, name: str):
        super().__init__(title="Remove Application", transient_for=parent, modal=True)
        self.set_default_size(420, -1)
        self.add_button("Cancel", Gtk.ResponseType.CANCEL)
        remove_btn = self.add_button("Remove", Gtk.ResponseType.OK)
        remove_btn.add_css_class("destructive-action")

        box = self.get_content_area()
        box.set_spacing(12)
        box.set_margin_top(20)
        box.set_margin_bottom(20)
        box.set_margin_start(24)
        box.set_margin_end(24)

        icon_label = Gtk.Label()
        icon_label.set_markup('<span font="32">🗑</span>')
        box.append(icon_label)

        title_label = Gtk.Label()
        title_label.set_markup(
            f"<b><big>Remove {GLib.markup_escape_text(name or 'this app')}?</big></b>"
        )
        title_label.set_wrap(True)
        title_label.set_xalign(0.5)
        box.append(title_label)

        note = Gtk.Label(label="This will remove the application file, desktop entry, and icon.")
        note.set_wrap(True)
        note.set_xalign(0.5)
        note.add_css_class("dim-label")
        box.append(note)


# ---------------------------------------------------------------------------
# Name Prompt Dialog (tarball fallback)
# ---------------------------------------------------------------------------

class NamePromptDialog(Gtk.Dialog):
    """Ask the user for an application name."""

    def __init__(self, parent, suggested: str = ""):
        super().__init__(title="Application Name", transient_for=parent, modal=True)
        self.set_default_size(360, -1)
        self.add_button("Cancel", Gtk.ResponseType.CANCEL)
        ok_btn = self.add_button("OK", Gtk.ResponseType.OK)
        ok_btn.add_css_class("suggested-action")

        box = self.get_content_area()
        box.set_spacing(12)
        box.set_margin_top(20)
        box.set_margin_bottom(20)
        box.set_margin_start(24)
        box.set_margin_end(24)

        label = Gtk.Label(label="Enter a name for this application:")
        label.set_xalign(0.0)
        box.append(label)

        self._entry = Gtk.Entry()
        self._entry.set_text(suggested)
        self._entry.set_placeholder_text("Application Name")
        self._entry.connect("activate", lambda _: self.response(Gtk.ResponseType.OK))
        box.append(self._entry)

    def get_name(self) -> str:
        return self._entry.get_text().strip()

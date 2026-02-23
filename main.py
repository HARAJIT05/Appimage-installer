#!/usr/bin/env python3
"""AppInstaller — drag-and-drop Linux application installer."""

import sys
import gi

gi.require_version("Gtk", "4.0")
try:
    gi.require_version("Adw", "1")
    from gi.repository import Adw
    HAS_ADW = True
except Exception:
    HAS_ADW = False

from gi.repository import Gtk, Gio
from ui.window import AppInstallerWindow


class AppInstallerApp(Gtk.Application):
    def __init__(self):
        super().__init__(
            application_id="io.github.appinstaller",
            flags=Gio.ApplicationFlags.FLAGS_NONE,
        )
        self.connect("activate", self._on_activate)

    def _on_activate(self, app):
        win = AppInstallerWindow(application=app)
        win.present()


def main():
    app = AppInstallerApp()
    return app.run(sys.argv)


if __name__ == "__main__":
    sys.exit(main())

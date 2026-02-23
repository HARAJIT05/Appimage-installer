#!/usr/bin/env bash
# install.sh — Install system dependencies for AppInstaller
set -e

if command -v apt-get &>/dev/null; then
    echo "[AppInstaller] Detected Debian/Ubuntu — installing dependencies via apt..."
    sudo apt-get update -qq
    sudo apt-get install -y python3-gi python3-gi-cairo gir1.2-gtk-4.0 desktop-file-utils
elif command -v dnf &>/dev/null; then
    echo "[AppInstaller] Detected Fedora/RHEL — installing dependencies via dnf..."
    sudo dnf install -y python3-gobject gtk4 desktop-file-utils
elif command -v pacman &>/dev/null; then
    echo "[AppInstaller] Detected Arch Linux — installing dependencies via pacman..."
    sudo pacman -S --noconfirm python-gobject gtk4 desktop-file-utils
elif command -v zypper &>/dev/null; then
    echo "[AppInstaller] Detected openSUSE — installing dependencies via zypper..."
    sudo zypper install -y python3-gobject python3-gobject-Gdk typelib-1_0-Gtk-4_0 desktop-file-utils
else
    echo "[AppInstaller] Could not detect package manager."
    echo "Please install manually: python3-gi (PyGObject), GTK4 GIR typelibs, desktop-file-utils"
    exit 1
fi

echo ""
echo "[AppInstaller] Dependencies installed."
echo "Run the app with:  python3 main.py"

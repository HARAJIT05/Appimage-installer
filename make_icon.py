#!/usr/bin/env python3
"""Generate the AppInstaller icon as SVG and PNGs at standard sizes."""

# SVG source — a box with a downward arrow (install metaphor)
SVG = """\
<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" width="64" height="64">
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#5B8AF0"/>
      <stop offset="100%" stop-color="#3B5FCC"/>
    </linearGradient>
    <linearGradient id="arrow" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#FFFFFF" stop-opacity="1"/>
      <stop offset="100%" stop-color="#D0DCFF" stop-opacity="1"/>
    </linearGradient>
  </defs>

  <!-- Rounded background -->
  <rect x="2" y="2" width="60" height="60" rx="14" ry="14" fill="url(#bg)"/>

  <!-- Subtle inner shadow rim -->
  <rect x="2" y="2" width="60" height="60" rx="14" ry="14"
        fill="none" stroke="rgba(255,255,255,0.18)" stroke-width="1.5"/>

  <!-- Box / tray bottom -->
  <rect x="10" y="40" width="44" height="14" rx="4" ry="4" fill="url(#arrow)" opacity="0.92"/>

  <!-- Box flaps open -->
  <path d="M10 40 L18 30 L46 30 L54 40 Z" fill="white" opacity="0.75"/>
  <line x1="32" y1="30" x2="32" y2="40" stroke="rgba(60,90,200,0.25)" stroke-width="1"/>

  <!-- Down arrow shaft -->
  <rect x="28.5" y="13" width="7" height="18" rx="3" ry="3" fill="url(#arrow)"/>

  <!-- Arrow head -->
  <polygon points="20,28 32,42 44,28" fill="white"/>

  <!-- Highlight dot on box -->
  <circle cx="47" cy="47" r="2.5" fill="rgba(255,255,255,0.45)"/>
</svg>
"""

import os
import subprocess
import sys

OUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "appicon")
os.makedirs(OUT_DIR, exist_ok=True)
SVG_PATH = os.path.join(OUT_DIR, "appinstaller.svg")

# Write SVG
with open(SVG_PATH, "w") as f:
    f.write(SVG)
print(f"Written: {SVG_PATH}")

# Rasterize to PNG at standard icon sizes using ImageMagick
SIZES = [16, 24, 32, 48, 64, 96, 128, 256, 512]

for size in SIZES:
    out_png = os.path.join(OUT_DIR, f"appinstaller-{size}.png")
    result = subprocess.run(
        [
            "convert",
            "-background", "none",
            "-resize", f"{size}x{size}",
            SVG_PATH,
            out_png,
        ],
        capture_output=True,
    )
    if result.returncode == 0:
        print(f"  PNG {size}x{size}: {out_png}")
    else:
        print(f"  WARN: failed {size}px — {result.stderr.decode().strip()}", file=sys.stderr)

print("Icon generation complete.")

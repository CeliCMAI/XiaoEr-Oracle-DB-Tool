"""
Build assets/icon.icns for the macOS .app from assets/logo.png.

Run on a Mac (needs Pillow and the built-in `iconutil` tool):
    python build/make_icns.py
"""

import shutil
import subprocess
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "assets" / "logo.png"
ICONSET = ROOT / "build" / "AppIcon.iconset"
OUT = ROOT / "assets" / "icon.icns"

# (file name in the iconset, pixel size)
SIZES = [
    ("icon_16x16.png", 16), ("icon_16x16@2x.png", 32),
    ("icon_32x32.png", 32), ("icon_32x32@2x.png", 64),
    ("icon_128x128.png", 128), ("icon_128x128@2x.png", 256),
    ("icon_256x256.png", 256), ("icon_256x256@2x.png", 512),
    ("icon_512x512.png", 512), ("icon_512x512@2x.png", 1024),
]


def main():
    src = Image.open(SRC).convert("RGBA")
    if ICONSET.exists():
        shutil.rmtree(ICONSET)
    ICONSET.mkdir(parents=True)
    for name, px in SIZES:
        # LANCZOS gives clean downscales; small upscales for the 512/1024 sizes are unavoidable
        src.resize((px, px), Image.LANCZOS).save(ICONSET / name)
    subprocess.run(["iconutil", "-c", "icns", str(ICONSET), "-o", str(OUT)], check=True)
    shutil.rmtree(ICONSET)
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()

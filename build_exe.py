import os
import shutil
import subprocess
import sys


BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ASSETS_DIR = os.path.join(BASE_DIR, "assets")
ICON_PATH = os.path.join(ASSETS_DIR, "app_icon.ico")
DIST_EXE = os.path.join(BASE_DIR, "dist", "YeTrackerStudio.exe")


def ensure_icon() -> str:
    if os.path.isfile(ICON_PATH):
        return ICON_PATH
    emblem = os.path.join(ASSETS_DIR, "app_emblem.png")
    if os.path.isfile(emblem):
        from PIL import Image
        with Image.open(emblem) as img:
            rgba = img.convert("RGBA")
            rgba.save(
                ICON_PATH,
                format="ICO",
                sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
            )
    return ICON_PATH


def stage_clean_assets() -> str:
    staged = os.path.join(BASE_DIR, "build", "staged_assets")
    if os.path.exists(staged):
        shutil.rmtree(staged)
    os.makedirs(staged, exist_ok=True)
    skip = {"studio_bg_active.png"}
    for root, _dirs, files in os.walk(ASSETS_DIR):
        rel_root = os.path.relpath(root, ASSETS_DIR)
        out_root = staged if rel_root == "." else os.path.join(staged, rel_root)
        os.makedirs(out_root, exist_ok=True)
        for fn in files:
            if fn in skip:
                continue
            shutil.copy2(os.path.join(root, fn), os.path.join(out_root, fn))
    return staged


def build() -> str:
    icon = ensure_icon()
    staged_assets = stage_clean_assets()
    sep = ";" if os.name == "nt" else ":"

    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "-y",
        "-F",
        "-w",
        "-n",
        "YeTrackerStudio",
        "-i",
        icon,
        "--clean",
        "--add-data",
        f"{staged_assets}{sep}assets",
        "--collect-data",
        "imageio_ffmpeg",
        "--exclude-module",
        "tkinter",
        "--exclude-module",
        "matplotlib",
        "--exclude-module",
        "numpy",
        "--exclude-module",
        "scipy",
        "--exclude-module",
        "pytest",
        "--exclude-module",
        "PyQt6.QtWebEngineCore",
        "--exclude-module",
        "PyQt6.QtWebEngineWidgets",
        "--exclude-module",
        "PyQt6.QtQml",
        "--exclude-module",
        "PyQt6.QtQuick",
        "--exclude-module",
        "PyQt6.Qt3DCore",
        "--exclude-module",
        "PyQt6.QtMultimedia",
        os.path.join(BASE_DIR, "gui.py"),
    ]
    subprocess.run(cmd, cwd=BASE_DIR, check=True)
    if not os.path.isfile(DIST_EXE):
        raise FileNotFoundError(f"Expected built executable at {DIST_EXE}")
    size_mb = os.path.getsize(DIST_EXE) / (1024 * 1024)
    print(f"[OK] Built {DIST_EXE} ({size_mb:.1f} MB)")
    return DIST_EXE


if __name__ == "__main__":
    build()

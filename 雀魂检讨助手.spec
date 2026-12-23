# -*- mode: python ; coding: utf-8 -*-
# PyInstaller 规格文件：把 雀魂检讨助手 打成单个 exe 目录（onedir）
import os

BASE = os.path.dirname(os.path.abspath(SPEC))
TILE_DIR = os.path.join(BASE, "assets", "tiles_real")
ICON_DIR = os.path.join(BASE, "assets", "icon.ico")

# 精简：打包时剔除用不到的大文件
def _keep(entry):
    name = os.path.basename(entry[0]).lower()
    if name.startswith("opencv_videoio_ffmpeg"):
        return False
    if name.startswith("_avif") or name.startswith("_webp"):
        return False
    return True

a = Analysis(
    ["mahjong_helper_gui.py"],
    pathex=[BASE],
    binaries=[],
    datas=[
        (TILE_DIR, os.path.join("assets", "tiles_real")),
        (os.path.join(BASE, "assets", "icon.png"), os.path.join("assets", "icon.png")),
        (os.path.join(BASE, "assets", "icon.ico"), os.path.join("assets", "icon.ico")),
    ],
    hiddenimports=[
        "PIL", "PIL.Image", "PIL.ImageTk", "PIL.ImageGrab",
        "cv2", "numpy", "mortal_review", "record", "vision",
        "analyzer_py", "mahjong_core", "screen_capture", "auto_region",
        "meld_advisor",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter.test", "test", "unittest", "pydoc_data"],
    noarchive=False,
)
filtered_binaries = [b for b in a.binaries if _keep(b)]
filtered_datas = [d for d in a.datas if _keep(d)]

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="雀魂检讨助手",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=ICON_DIR,
)
coll = COLLECT(
    exe,
    filtered_binaries,
    filtered_datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="雀魂检讨助手",
)

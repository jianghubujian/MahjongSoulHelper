# -*- coding: utf-8 -*-
"""从源 ICO 生成项目各端图标：
- assets/icon.ico（多尺寸 Windows exe 图标）
- assets/icon.png（256，README/通用）
- android/app/src/main/res/mipmap-*/ic_launcher.png（安卓启动图标）
运行：python build_icon.py
"""
import os
import sys

from PIL import Image

BASE = os.path.dirname(os.path.abspath(__file__))
SRC_CANDIDATES = [
    r"C:\Users\江湖\Downloads\22-41-16-1611180091.ico",
    os.path.join(BASE, "assets", "icon.png"),
]


def load_source():
    for p in SRC_CANDIDATES:
        if os.path.isfile(p):
            im = Image.open(p)
            im = im.convert("RGBA")
            return im
    raise SystemExit("找不到源图标")


def main():
    im = load_source()
    if im.size != (256, 256):
        im = im.resize((256, 256), Image.LANCZOS)

    # 1) 通用 PNG
    png = os.path.join(BASE, "assets", "icon.png")
    im.save(png)
    print("wrote", png)

    # 2) Windows 多尺寸 ICO
    ico = os.path.join(BASE, "assets", "icon.ico")
    sizes = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
    im.save(ico, format="ICO", sizes=sizes)
    print("wrote", ico)

    # 3) 安卓启动图标（5 档 mipmap）
    res = os.path.join(BASE, "android", "app", "src", "main", "res")
    mipmaps = {
        "mipmap-mdpi": 48,
        "mipmap-hdpi": 72,
        "mipmap-xhdpi": 96,
        "mipmap-xxhdpi": 144,
        "mipmap-xxxhdpi": 192,
    }
    for folder, px in mipmaps.items():
        d = os.path.join(res, folder)
        os.makedirs(d, exist_ok=True)
        out = os.path.join(d, "ic_launcher.png")
        im.resize((px, px), Image.LANCZOS).save(out)
        print("wrote", out)

    # 4) 安卓 512 高分辨率（商店/文档用）
    d = os.path.join(res, "mipmap-xxxhdpi")
    os.makedirs(d, exist_ok=True)
    im.resize((512, 512), Image.LANCZOS).save(os.path.join(d, "ic_launcher_512.png"))
    print("wrote ic_launcher_512.png")


if __name__ == "__main__":
    main()

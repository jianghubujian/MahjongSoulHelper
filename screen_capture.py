# -*- coding: utf-8 -*-
"""截取指定窗口的客户区（只用屏幕像素，不读取任何游戏进程数据）。"""
from __future__ import annotations

import ctypes
from ctypes import wintypes

from PIL import ImageGrab

user32 = ctypes.windll.user32
user32.SetProcessDPIAware()


class RECT(ctypes.Structure):
    _fields_ = [("left", wintypes.LONG), ("top", wintypes.LONG),
                ("right", wintypes.LONG), ("bottom", wintypes.LONG)]


class POINT(ctypes.Structure):
    _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]


def list_windows(keywords=("雀魂", "MahjongSoul", "Jantama", "Mahjong Soul")):
    """返回匹配的可见窗口 [(hwnd, title, pid, rect)]。"""
    result = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
    def cb(hwnd, lparam):
        if not user32.IsWindowVisible(hwnd):
            return True
        length = user32.GetWindowTextLengthW(hwnd)
        if length <= 0:
            return True
        buf = ctypes.create_unicode_buffer(length + 2)
        user32.GetWindowTextW(hwnd, buf, length + 2)
        title = buf.value
        if any(k.lower() in title.lower() for k in keywords):
            pid = wintypes.DWORD(0)
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            rc = RECT()
            user32.GetClientRect(hwnd, ctypes.byref(rc))
            pt = POINT(0, 0)
            user32.ClientToScreen(hwnd, ctypes.byref(pt))
            w = rc.right - rc.left
            h = rc.bottom - rc.top
            if w > 200 and h > 150:
                result.append((int(hwnd), title, int(pid.value), (pt.x, pt.y, w, h)))
        return True

    user32.EnumWindows(cb, 0)
    return result


def capture_client(hwnd: int, rect=None):
    """截取窗口客户区；返回 (PIL.Image, rect)。"""
    if rect is None:
        rc = RECT()
        user32.GetClientRect(hwnd, ctypes.byref(rc))
        pt = POINT(0, 0)
        user32.ClientToScreen(hwnd, ctypes.byref(pt))
        rect = (pt.x, pt.y, rc.right - rc.left, rc.bottom - rc.top)
    x, y, w, h = rect
    img = ImageGrab.grab(bbox=(x, y, x + w, y + h), all_screens=True)
    return img, rect


def capture_fullscreen():
    return ImageGrab.grab(all_screens=True)


if __name__ == "__main__":
    for item in list_windows():
        print(item)

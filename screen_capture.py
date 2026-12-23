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


# 雀魂 Steam 客户端（Unity）的窗口类名；Web 版/启动器可能用别的类
GAME_CLASS_HINTS = ("unitywndclass",)
# 这些类名不是游戏画面（资源管理器、压缩软件、浏览器、自绘窗口等），
# 标题里带“雀魂”也不能当游戏窗口。
EXCLUDE_CLASSES = (
    "cabinetwclass", "winrarwindow", "tktop", "tktopLevel".lower(),
    "chrome_widgetwin_1", "applicationframewindow", "windows.ui.core.corewindow",
    "progman", "shell_traywnd", "qt5156qwindowicon",
)


def _window_info(hwnd):
    length = user32.GetWindowTextLengthW(hwnd)
    if length <= 0:
        return None
    buf = ctypes.create_unicode_buffer(length + 2)
    user32.GetWindowTextW(hwnd, buf, length + 2)
    title = buf.value
    cls = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, cls, 256)
    pid = wintypes.DWORD(0)
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    rc = RECT()
    user32.GetClientRect(hwnd, ctypes.byref(rc))
    pt = POINT(0, 0)
    user32.ClientToScreen(hwnd, ctypes.byref(pt))
    w = rc.right - rc.left
    h = rc.bottom - rc.top
    return {
        "hwnd": int(hwnd), "title": title, "class": cls.value,
        "pid": int(pid.value), "rect": (pt.x, pt.y, w, h),
    }


def list_windows(keywords=("雀魂", "MahjongSoul", "Jantama", "Mahjong Soul")):
    """返回匹配的可见窗口 [(hwnd, title, pid, rect, class_name)]。"""
    result = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
    def cb(hwnd, lparam):
        if not user32.IsWindowVisible(hwnd):
            return True
        info = _window_info(hwnd)
        if not info:
            return True
        title = info["title"]
        if not any(k.lower() in title.lower() for k in keywords):
            return True
        if info["class"].lower() in EXCLUDE_CLASSES:
            return True
        w, h = info["rect"][2], info["rect"][3]
        # 最小化时 GetClientRect 会返回 0x0 或负坐标，窗口仍然存在；
        # 保留它，让 GUI 能提示“窗口最小化了，请切回游戏”（而不是一直显示没找到窗口）。
        if w < 200 or h < 150:
            if user32.IsIconic(hwnd) or info["rect"][0] <= -16000:
                result.append((info["hwnd"], title, info["pid"], info["rect"], info["class"]))
                return True
            return True
        result.append((info["hwnd"], title, info["pid"], info["rect"], info["class"]))
        return True

    user32.EnumWindows(cb, 0)
    return result


def find_game_window(keywords=("雀魂", "MahjongSoul", "Jantama", "Mahjong Soul")):
    """自动检测雀魂窗口：优先 UnityWndClass 窗口，其次标题匹配的非系统窗口。"""
    wins = list_windows(keywords)
    if not wins:
        # 标题被改过 / 非中文客户端：兜底找可见的 Unity 窗口（雀魂 Steam 客户端就是 UnityWndClass）
        wins = []

        @ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
        def cb(hwnd, lparam):
            if not user32.IsWindowVisible(hwnd):
                return True
            info = _window_info(hwnd)
            if not info:
                return True
            if (info["class"] or "").lower() not in GAME_CLASS_HINTS:
                return True
            wins.append((info["hwnd"], info["title"], info["pid"], info["rect"], info["class"]))
            return True

        user32.EnumWindows(cb, 0)
    if not wins:
        return None

    def score(win):
        cls = (win[4] or "").lower()
        r = win[3]
        is_unity = 1 if cls in GAME_CLASS_HINTS else 0
        return (is_unity, r[2] * r[3])

    wins.sort(key=score, reverse=True)
    return wins[0]


def is_minimized(hwnd: int) -> bool:
    try:
        return bool(user32.IsIconic(hwnd))
    except Exception:
        return False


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

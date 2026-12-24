# -*- coding: utf-8 -*-
"""雀魂打牌检讨助手（贴合游戏窗口的侧栏版）

两条必须满足的产品约束：
  1. 侧栏贴在雀魂游戏窗口旁边（不是独立大窗口），游戏一启动就跟着它；
  2. 整窗自动识别手牌，不需要用户调区域、自己框选。

交互逻辑（"打完再评"，不是"打前报牌"）：
  - 每 0.25s 截一次雀魂客户区，自动定位手牌条带并识别出 14 张；
  - 监测手牌从 14 张变 13 张（或自家牌河新增牌）→ 判定"刚刚打出了哪张"；
  - 用打出前的 14 张算牌效，侧栏显示：你打了 X / 最优是 Y / 结论排名 / 全部候选；
  - 每次自动记入牌谱。
"""
from __future__ import annotations

import ctypes
import json
import os
import sys
import time
import tkinter as tk
from collections import Counter
from tkinter import ttk, filedialog, messagebox
from ctypes import wintypes

if getattr(sys, "frozen", False):
    BASE_DIR = os.path.dirname(sys.executable)
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

import cv2
import numpy as np
from PIL import Image, ImageTk

import vision
import auto_region
import analyzer_py as ha
import meld_advisor
import screen_capture
from record import RecordBook
import mortal_review

TILE_DISPLAY = {"E": "东", "S": "南", "W": "西", "N": "北", "P": "白", "F": "发", "C": "中"}

SIDE_W = 430          # 侧栏宽度
POLL_MS = 250         # 轮询间隔：识别本身已优化到 ~0.1s，缩短间隔让“刚打完”能立刻被捕捉到

user32 = ctypes.windll.user32
user32.SetProcessDPIAware()


def display_label(label: str) -> str:
    if label.endswith("r") and len(label) == 3:
        return "赤" + label[0] + label[1]
    if label in TILE_DISPLAY:
        return TILE_DISPLAY[label]
    return label


def norm_tile(text: str):
    """把用户输入/识别结果归一到 34 牌标签（支持 1m/5pr/东/E 等）。"""
    text = (text or "").strip()
    alias = {"东": "E", "南": "S", "西": "W", "北": "N", "白": "P", "发": "F", "中": "C"}
    text = alias.get(text, text)
    if text.endswith("r") and len(text) == 3:
        text = text[:-1]
    if text in ha.LABEL_TO_INDEX:
        return text
    if text.endswith("z"):
        try:
            n = int(text[:-1])
        except ValueError:
            return None
        if 1 <= n <= 7:
            return ["E", "S", "W", "N", "P", "F", "C"][n - 1]
    return None


class SidePanel(tk.Tk):
    def __init__(self):
        super().__init__()
        self.overrideredirect(True)          # 无边框，像贴在游戏窗口边上
        self.attributes("-topmost", True)
        self.configure(bg="#111418")
        # 窗口图标（任务栏/Alt+Tab 也用它）
        try:
            ico = os.path.join(BASE_DIR, "assets", "icon.ico")
            if os.path.isfile(ico):
                self.iconbitmap(ico)
        except Exception:
            pass

        self.hwnd_game = None
        self.game_rect = None                # (x, y, w, h) 屏幕坐标
        self.last_hand_14 = None
        self.last_n = 0
        self._last_dock_rect = None
        self.last_melds = []          # 当前识别到的自家副露 [{"kind","tiles","sideways","boxes"}, ...]
        self.last_meld_groups = []
        self._prev_meld_sig = ()
        self._last_concealed = []
        self._prev_concealed13 = None        # 上一巡结束时的 13 张暗手（用于快速出牌的兜底推断）
        self._prev_concealed_melds = -1
        self._cand13 = None                  # 连续两帧一致的 13 张候选（防 OCR 抖动）
        self._cand13_hits = 0
        self._meld_cand_sig = ()              # 副露连续帧确认（防结算画面/横置牌偶发误识别）
        self._meld_cand_hits = 0
        self.prev_player_river = None
        self.last_hand_text = ""
        self.pending_snapshot = None         # 打牌前那一刻的 14 张
        self.record_book = RecordBook()
        self._last_round_records = None
        self.polling = True

        self._build_ui()
        # 启动就显示（还没找到游戏窗口时停在屏幕右侧，找到后自动贴过去）
        sw = self.winfo_screenwidth()
        self.geometry(f"{SIDE_W}x780+{max(0, sw - SIDE_W - 20)}+40")
        self.deiconify()
        self.lift()
        self.after(500, self._tick)

    # ---------------- UI ----------------
    def _build_ui(self):
        wrap = tk.Frame(self, bg="#111418")
        wrap.pack(fill="both", expand=True)

        # 标题条（可拖动侧栏）
        bar = tk.Frame(wrap, bg="#1b2027", height=30)
        bar.pack(fill="x")
        title = tk.Label(bar, text=" 雀魂 · 打牌检讨", bg="#1b2027", fg="#e8eef5",
                         font=("Microsoft YaHei UI", 10, "bold"), anchor="w")
        title.pack(side="left", fill="y")
        self.btn_pin = tk.Button(bar, text="固定", command=self._toggle_pin,
                                 bg="#26303b", fg="#cfe2ff", relief="flat", font=("Microsoft YaHei UI", 8))
        self.btn_pin.pack(side="right", padx=2, pady=3)
        btn_close = tk.Button(bar, text="×", command=self._quit,
                              bg="#26303b", fg="#ffb4b4", relief="flat", font=("Microsoft YaHei UI", 10, "bold"), width=2)
        btn_close.pack(side="right", padx=2, pady=3)
        for w in (bar, title):
            w.bind("<Button-1>", self._start_drag)
            w.bind("<B1-Motion>", self._on_drag)

        # 状态栏直接放在标题下面：之前放在最底部，780 高的窗口把它挤出了可视区，
        # 用户看不到“没找到窗口 / 识别到几张手牌”，会以为工具坏了。
        self.status = tk.Label(wrap, text="等待雀魂窗口…", bg="#1b2027", fg="#ffd166",
                               font=("Microsoft YaHei UI", 9), anchor="w", padx=10, pady=3)
        self.status.pack(fill="x")

        # 最近一手：结论
        tk.Label(wrap, text="这一手打得怎么样", bg="#111418", fg="#8fa4ba",
                 font=("Microsoft YaHei UI", 9), anchor="w", padx=10, pady=4).pack(fill="x")
        self.verdict_label = tk.Label(wrap, text="等一下，等你打出一张牌", bg="#111418", fg="#e8eef5",
                                      font=("Microsoft YaHei UI", 15, "bold"), anchor="w", padx=10)
        self.verdict_label.pack(fill="x")
        self.played_label = tk.Label(wrap, text="", bg="#111418", fg="#ffd166",
                                     font=("Microsoft YaHei UI", 11), anchor="w", padx=10)
        self.played_label.pack(fill="x", pady=(2, 6))

        self.card = tk.Text(wrap, height=5, bg="#171c22", fg="#dbe6f0", relief="flat",
                            font=("Microsoft YaHei UI", 10), wrap="word", padx=8, pady=6)
        self.card.pack(fill="x", padx=8)

        tk.Label(wrap, text="全部候选（打牌前那 14 张）", bg="#111418", fg="#8fa4ba",
                 font=("Microsoft YaHei UI", 9), anchor="w", padx=10, pady=4).pack(fill="x")
        self.options = tk.Text(wrap, height=9, bg="#0f1318", fg="#c9d6e3", relief="flat",
                               font=("Consolas", 9), wrap="none", padx=8, pady=6)
        self.options.pack(fill="x", padx=8)

        tk.Label(wrap, text="当前手牌", bg="#111418", fg="#8fa4ba",
                 font=("Microsoft YaHei UI", 9), anchor="w", padx=10, pady=4).pack(fill="x")
        self.hand_view = tk.Label(wrap, text="", bg="#111418", fg="#e8eef5", justify="left",
                                  font=("Microsoft YaHei UI", 10), anchor="w", padx=10, wraplength=SIDE_W - 24)
        self.hand_view.pack(fill="x")

        # 牌谱
        tk.Label(wrap, text="牌谱（每手自动记录）", bg="#111418", fg="#8fa4ba",
                 font=("Microsoft YaHei UI", 9), anchor="w", padx=10, pady=4).pack(fill="x")
        lf = tk.Frame(wrap, bg="#0f1318")
        lf.pack(fill="both", expand=True, padx=8, pady=(0, 4))
        self.tree = ttk.Treeview(lf, columns=("t", "d", "v"), show="headings", height=5,
                                 style="Side.Treeview")
        self.tree.heading("t", text="时间")
        self.tree.heading("d", text="打出")
        self.tree.heading("v", text="结论")
        self.tree.column("t", width=120, anchor="w")
        self.tree.column("d", width=70, anchor="center")
        self.tree.column("v", width=200, anchor="w")
        self.tree.pack(fill="both", expand=True)
        self.tree.tag_configure("good", foreground="#5fd38d")
        self.tree.tag_configure("bad", foreground="#ff7b72")

        msgbar = tk.Frame(wrap, bg="#111418")
        msgbar.pack(fill="x", padx=8, pady=(0, 4))
        tk.Button(msgbar, text="导出", command=self._export, bg="#1e2731", fg="#cfe2ff",
                  relief="flat", font=("Microsoft YaHei UI", 8)).pack(side="left", padx=2)
        tk.Button(msgbar, text="清空", command=self._clear, bg="#1e2731", fg="#cfe2ff",
                  relief="flat", font=("Microsoft YaHei UI", 8)).pack(side="left", padx=2)
        tk.Button(msgbar, text="Mortal复盘", command=self._load_mortal, bg="#1e2731", fg="#cfe2ff",
                  relief="flat", font=("Microsoft YaHei UI", 8)).pack(side="left", padx=2)

        callbar = tk.Frame(wrap, bg="#111418")
        callbar.pack(fill="x", padx=8, pady=(0, 4))
        tk.Label(callbar, text="如果别人打了:", bg="#111418", fg="#8fa4ba",
                 font=("Microsoft YaHei UI", 8)).pack(side="left")
        self.call_entry = tk.Entry(callbar, width=6, bg="#0f1318", fg="#e8eef5", relief="flat",
                                   insertbackground="#e8eef5", font=("Consolas", 9))
        self.call_entry.pack(side="left", padx=2)
        tk.Button(callbar, text="评估吃碰", command=self._eval_call_clicked, bg="#1e2731", fg="#cfe2ff",
                  relief="flat", font=("Microsoft YaHei UI", 8)).pack(side="left", padx=2)

        self.geometry(f"{SIDE_W}x{780}")
        self._refresh_records()

    # ---------------- 窗口跟随 ----------------
    def _find_game(self):
        win = screen_capture.find_game_window()
        if not win:
            return None
        hwnd, title, pid, rect, cls = win
        return (hwnd, title, pid, rect)

    def _game_rect_now(self):
        """实时读取游戏窗口客户区（窗口移动/缩放后也能拿到最新位置）。"""
        rc = screen_capture.RECT()
        user32.GetClientRect(self.hwnd_game, ctypes.byref(rc))
        pt = screen_capture.POINT(0, 0)
        user32.ClientToScreen(self.hwnd_game, ctypes.byref(pt))
        return (pt.x, pt.y, rc.right - rc.left, rc.bottom - rc.top)

    def _window_alive(self):
        try:
            return bool(user32.IsWindow(self.hwnd_game))
        except Exception:
            return False

    def _dock_to_game(self):
        x, y, w, h = self.game_rect
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        px = x + w + 4
        if px + SIDE_W > sw:
            px = sw - SIDE_W
        py = y
        if py + 780 > sh:
            py = max(0, sh - 780)
        self.geometry(f"{SIDE_W}x{min(780, sh)}+{max(0, int(px))}+{max(0, int(py))}")
        if not self.winfo_ismapped():
            self.deiconify()

    def _start_drag(self, event):
        self._drag_off = (event.x_root - self.winfo_x(), event.y_root - self.winfo_y())

    def _on_drag(self, event):
        off = getattr(self, "_drag_off", (0, 0))
        self.geometry(f"+{event.x_root - off[0]}+{event.y_root - off[1]}")

    def _toggle_pin(self):
        self.attributes("-topmost", not bool(self.attributes("-topmost")))

    # ---------------- 主循环 ----------------
    def _tick(self):
        try:
            t0 = time.time()
            if self.polling:
                self._poll()
            elapsed_ms = (time.time() - t0) * 1000.0
            delay = int(max(30, POLL_MS - elapsed_ms))
        except Exception as e:
            try:
                self.status.config(text="轮询出错: " + str(e)[:80])
            except Exception:
                pass
            delay = POLL_MS
        # 无论本轮是否出错，都必须继续调度，否则轮询会永久停掉
        self.after(delay, self._tick)

    def _poll(self):
        if self.hwnd_game is None or not self._window_alive():
            w = self._find_game()
            if w:
                self.hwnd_game, title, pid, rect = w
                self.game_rect = rect
                self.status.config(text="找到雀魂窗口，正在贴靠…")
            else:
                if self.status.cget("text") != "没找到雀魂窗口":
                    self.status.config(text="没找到雀魂窗口")
                return
        # 窗口找到了但被最小化/拖出屏幕时，截图会是黑图/0 尺寸，先提示用户切回游戏
        try:
            if screen_capture.is_minimized(self.hwnd_game) or (self.game_rect and self.game_rect[2] < 100):
                self.status.config(text="雀魂窗口最小化了，请切回游戏窗口（不要最小化）")
                return
        except Exception:
            pass
        # 游戏窗口可能被移动/缩放：每次都重新读一次客户区矩形
        try:
            self.game_rect = self._game_rect_now()
        except Exception:
            pass
        if self._need_dock():
            self._dock_to_game()
            self._last_dock_rect = self.game_rect

        img, rect = screen_capture.capture_client(self.hwnd_game, self.game_rect)
        self.game_rect = rect
        w, h = img.size
        rgb = np.array(img)
        gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)

        # 1) 整窗自动定位手牌行
        r = auto_region.find_tile_row(gray)
        if r is None:
            # 画面里没有手牌行：可能是结算画面/等待发牌。副露也一并清空，
            # 否则上一局的副露会残留到下一局（表现为“打完一局副露区出错”）。
            self._clear_round_state()
            self.status.config(text="画面里暂未识别到手牌（等待发牌/对局中）")
            return
        x1, y1, x2, y2 = r
        hand_gray = gray[y1:y2, x1:x2]
        labels, hits = vision.find_hand_tiles(hand_gray, expected=14, min_score=0.5)
        n = len(labels)
        # 自家副露（吃碰杠）识别
        try:
            meld_groups = meld_advisor.recognize_melds(rgb, hand_rect=(x1, y1, x2, y2))
        except Exception:
            meld_groups = []

        # 局末/结算画面：手牌区识别不出牌（n 很小）。这时如果把旧副露留着，
        # 下一局就会拿着上一局的副露去算 expected_before=13-3*melds，越算越错。
        if n <= 3:
            self._finish_round_if_any("结算/等待画面")
            self._clear_round_state()
            self.status.config(text=f"已自动识别手牌：{n} 张（局末/结算画面，已清空副露）")
            return

        # 防“多识别出别的牌组”/残局副露：
        # 1) 暗手满 13/14 张 = 本局没有副露（有副露时暗手只有 13-3*g 张）。
        #    结算画面、新一局开始时副露区还残留上一局的牌，这帧不采信识别结果。
        # 2) 手牌张数 + 3*副露组数 必须等于 13 或 14，否则说明这一帧副露/手牌
        #    至少有一边认错（多认/漏认），这帧也不更新副露，维持上一次正确状态。
        meld_ok = True
        if n >= 13:
            meld_ok = False
            meld_groups = []
            new_hand = (self.last_melds or self._meld_cand_sig
                        or (self.last_n and self.last_n < 13))
            if new_hand:
                self._finish_round_if_any("新一局（暗手恢复到 13/14 张）")
            if new_hand:
                self.last_melds = []
                self._prev_meld_sig = ()
                self._meld_cand_sig = ()
                self._meld_cand_hits = 0
                self.last_hand_text = " ".join(display_label(x) for x in labels)
                self.hand_view.config(text=self.last_hand_text)
        else:
            allowed = {g for t in (13, 14) if t >= n and (t - n) % 3 == 0 for g in [(t - n) // 3]}
            if meld_groups and len(meld_groups) not in allowed:
                meld_ok = False

        # 副露识别要连续两帧一致才采信：避免横置牌/结算阴影偶发误识别
        # 把上一局或上一巡的副露替换掉。
        if meld_ok:
            meld_sig = tuple(tuple(m["tiles"]) for m in meld_groups)
            if meld_sig != self._meld_cand_sig:
                self._meld_cand_sig = meld_sig
                self._meld_cand_hits = 1
            else:
                self._meld_cand_hits += 1
            if self._meld_cand_hits >= 2:
                if meld_groups:
                    self.last_melds = meld_groups
                elif n < 13:
                    # 副露区真的空了（但手牌不足 13 张）→ 清掉
                    self.last_melds = []
        self.status.config(text=f"已自动识别手牌：{n} 张" + (f" · 副露 {len(self.last_melds)} 组" if self.last_melds else ""))

        # 2) 副露变化检测（要在覆盖 _last_concealed 之前做，用的是鸣牌前的暗手）
        meld_sig = tuple(tuple(m["tiles"]) for m in self.last_melds)
        if meld_sig != self._prev_meld_sig:
            prev_melds = [list(g) for g in self._prev_meld_sig]
            self._on_melds_changed(self.last_melds[-1], prev_melds)
            self._prev_meld_sig = meld_sig

        # 3) 更新当前手牌显示
        if n >= 7:
            self.last_hand_text = " ".join(display_label(x) for x in labels)
            self.hand_view.config(text=self.last_hand_text)
            if self.last_melds:
                parts = []
                for m in self.last_melds:
                    tag = "杠" if m.get("kan") else m.get("kind", "副露")
                    parts.append(tag + " [" + " ".join(display_label(x) for x in m["tiles"]) + "]")
                self.hand_view.config(text=self.last_hand_text + "  |  副露: " +
                                      "  ".join(parts))

        # 4) 检测“打出一张”
        new_discard = None
        hand14_for_eval = None
        # 有副露时暗手张数不同（13-3*melds），但“打一张”= 暗手张数减 1
        meld_count = len(self.last_melds)
        expected_before = 13 - meld_count * 3
        if self.last_n == expected_before + 1 and n == expected_before and self.last_hand_14 is not None:
            missing = self._missing_tile(self.last_hand_14, labels)
            if missing:
                new_discard = missing
                hand14_for_eval = self.last_hand_14
        # 稳定帧计数：连续两帧识别到同一组手牌才认为画面稳定（防 OCR 抖动）
        if n == expected_before:
            if self._cand13 == labels:
                self._cand13_hits += 1
            else:
                self._cand13 = labels[:]
                self._cand13_hits = 1
        # 兜底：出牌太快、没截到 14 张那一刻时，用“上一巡 13 张”与“现在 13 张”对比推断：
        #   上一巡 P → 摸 t → 打 d → 现在 C = P + t - d，所以 C 里少掉的那张就是打出的 d，
        #   而打牌前的 14 张 = C + d。
        if (new_discard is None and n == expected_before and self._prev_concealed13
                and self._prev_concealed_melds == meld_count and self._cand13_hits >= 2):
            pc = Counter(self._prev_concealed13)
            cc = Counter(labels)
            removed = list((pc - cc).elements())
            added = list((cc - pc).elements())
            if len(removed) == 1 and len(added) <= 1:
                new_discard = removed[0]
                hand14_for_eval = labels + [removed[0]]
        if n == expected_before + 1:
            self.last_hand_14 = labels[:]
        if n == expected_before:
            self._last_concealed = labels[:]
        self.last_n = n

        if new_discard is not None:
            if hand14_for_eval is not None:
                self.last_hand_14 = hand14_for_eval
            self._on_discard(new_discard)
            # 记录本次确认后的 13 张暗手，供下一巡兜底对比
            self._prev_concealed13 = labels[:]
            self._prev_concealed_melds = meld_count
            self._cand13_hits = 0
        elif n == expected_before and self._cand13_hits >= 2:
            # 稳定观察到 13 张但没发生打牌（比如开场/副露后），同步基准
            self._prev_concealed13 = labels[:]
            self._prev_concealed_melds = meld_count
            self._cand13_hits = 0

    def _clear_round_state(self, keep_hand=False):
        """清空本局的副露/手牌状态（局末、结算画面、新开一局都走这里）。"""
        self.last_melds = []
        self._prev_meld_sig = ()
        self._meld_cand_sig = ()
        self._meld_cand_hits = 0
        self._last_concealed = []
        self._prev_concealed13 = None
        self._prev_concealed_melds = -1
        self._cand13 = None
        self._cand13_hits = 0
        if not keep_hand:
            self.last_hand_14 = None
            self.last_n = 0
            self.last_hand_text = ""
            self.hand_view.config(text="")

    def _finish_round_if_any(self, reason=""):
        """一局结束：把本局记录单独存成 round_*.json 并重置局号。

        只有本局确实记录过内容才落盘，避免发牌/等待画面反复触发产生空文件。
        """
        try:
            n, path = self.record_book.finish_round(reason)
        except Exception:
            return
        if n:
            self._refresh_records()
            who = os.path.basename(path) if path else "未写入磁盘（保留在总记录中）"
            self.status.config(text=f"本局结束：{n} 条记录已存档 → {who}，已重置，开始新一局")

    def _need_dock(self):
        if not self.winfo_ismapped():
            return True
        # 只在游戏窗口位置/大小变化、或侧栏还没贴过时重新贴靠；
        # 这样用户可以手动把侧栏拖到别处，不会每帧被拉回去。
        return self._last_dock_rect != self.game_rect

    def _missing_tile(self, prev14, now13):
        pc, cc = Counter(prev14), Counter(now13)
        diff = []
        for k, v in pc.items():
            d = v - cc.get(k, 0)
            if d > 0:
                diff.extend([k] * d)
        if len(diff) == 1:
            return diff[0]
        # 识别误差兜底：用牌河再核一遍
        return None

    def _on_discard(self, tile_label):
        hand14 = self.last_hand_14 or []
        norm = tile_label[:-1] if (tile_label.endswith("r") and len(tile_label) == 3) else tile_label
        if norm not in ha.LABEL_TO_INDEX:
            return
        idx = ha.LABEL_TO_INDEX[norm]
        try:
            analysis = ha.analyze(hand14, melds=len(self.last_melds),
                                  meld_sets=[m["tiles"] for m in self.last_melds])
        except Exception as e:
            self.status.config(text="分析失败: " + str(e)[:60])
            return
        if analysis.get("mode") != "14":
            return
        options = analysis["options"]
        chosen = next((o for o in options if o["discard"] == idx), None)
        if chosen is None:
            return
        verdict = ha.verdict_for(analysis, idx)
        self._render(hand14, options, chosen, verdict)
        self.record_book.add({
            "hand": [display_label(x) for x in hand14],
            "discard": display_label(chosen["label"]),
            "discard_raw": chosen["label"],
            "verdict": verdict["verdict"],
            "rank": verdict["rank"],
            "total": verdict["total"],
            "best": [display_label(o["label"]) for o in options if o.get("is_best")],
            "worst": [display_label(o["label"]) for o in options if o.get("is_worst")],
            "chosen_ukeire": chosen["ukeire"],
            "best_ukeire": verdict["best"]["ukeire"],
            "chosen_shanten": chosen["shanten"],
            "diff_ukeire": verdict["diff_ukeire"],
            "diff_shanten": verdict["diff_shanten"],
        })
        self._refresh_records()
        self.status.config(text=f"已记录：打 {display_label(chosen['label'])} → {verdict['verdict']}")

    def _render(self, hand14, options, chosen, verdict):
        self.verdict_label.config(text=verdict["verdict"])
        self.played_label.config(text=f"你打了 {display_label(chosen['label'])}  ·  第 {verdict['rank']} / {verdict['total']} 选择")
        self.card.delete("1.0", "end")
        best_labels = [o["label"] for o in options if o.get("is_best")]
        worst_labels = [o["label"] for o in options if o.get("is_worst")]
        b, w = options[0], options[-1]
        lines = [
            f"最优：{' / '.join(display_label(x) for x in best_labels)} → {b['shanten']} 向听，进张 {b['ukeire']}",
            f"最差：{' / '.join(display_label(x) for x in worst_labels)} → {w['shanten']} 向听，进张 {w['ukeire']}",
        ]
        if chosen.get("is_tenpai"):
            lines.append("听：" + " ".join(display_label(x) for x in chosen.get("waits_labels", [])))
        if not chosen.get("is_best"):
            lines.append(f"与最优相比：向听 {verdict['diff_shanten']:+d}，进张 {verdict['diff_ukeire']:+d}")
        self.card.insert("end", "\n".join(lines))
        self.options.delete("1.0", "end")
        for i, o in enumerate(options, 1):
            mark = "★" if o.get("is_best") else ("▲" if o.get("is_worst") else " ")
            waits = ""
            if o.get("is_tenpai"):
                waits = " 听 " + " ".join(display_label(x) for x in o.get("waits_labels", []))
            self.options.insert("end", f"{i:2d}. {mark} {display_label(o['label']):3s} {o['shanten']}向听 {o['ukeire']:2d}张{waits}\n")

    # ---------------- 副露 / 吃碰评估 ----------------
    def _on_melds_changed(self, new_meld, prev_melds):
        """检测到新增一组副露时，评估这次吃/碰是不是牌效最优。"""
        tiles = list(new_meld.get("tiles", []))
        if len(tiles) < 3:
            return
        called_idx = new_meld.get("sideways", -1)
        # 被鸣的牌：横置的那张。横置位未知时取顺子/刻子里任意一张
        called = tiles[called_idx] if 0 <= called_idx < len(tiles) else tiles[0]
        concealed = list(self._last_concealed or [])
        # 鸣牌前的暗手 = 上一次“可打牌”状态（13-3*已有副露 张），
        # 那两张被吃/碰的牌当时还在暗手里，所以直接拿来用，不能再加回去。
        hand13 = concealed
        expected = 13 - 3 * len(prev_melds)
        if len(hand13) != expected:
            self.status.config(text="副露评估：暗手张数对不上（%d/%d），先跳过" % (len(hand13), expected))
            return
        try:
            r = meld_advisor.evaluate_call(hand13, prev_melds, tiles, called)
        except Exception as e:
            self.status.config(text="吃碰评估失败: " + str(e)[:60])
            return
        if not r:
            return
        msg = (f"副露评估（{r['kind']} {display_label(called)}）\n"
               f"{r['verdict']}\n"
               f"  不鸣：{r['no_call_shanten']} 向听 / {r['no_call_ukeire']} 进张\n"
               f"  鸣牌：打 {display_label(r['call_best_discard'])} → {r['call_shanten']} 向听 / {r['call_ukeire']} 进张")
        self.card.delete("1.0", "end")
        self.card.insert("end", msg)
        self.record_book.add({
            "hand": [display_label(x) for x in hand13],
            "discard": f"{r['kind']} {display_label(called)}",
            "discard_raw": called,
            "verdict": r["verdict"],
            "rank": 1,
            "total": 1,
            "best": [display_label(x) for x in tiles],
            "worst": [],
            "chosen_ukeire": r["call_ukeire"],
            "best_ukeire": r["no_call_ukeire"],
            "chosen_shanten": r["call_shanten"],
            "diff_ukeire": r["delta_ukeire"],
            "diff_shanten": r["delta_shanten"],
            "kind": "call",
        })
        self._refresh_records()
        self.status.config(text=f"已记录副露评估：{r['kind']} → {r['verdict']}")

    def _eval_call_clicked(self):
        """用户手动输入“别人打了哪张”，评估能不能吃/碰、划不划算。"""
        tile = self.call_entry.get().strip()
        if not tile:
            self.status.config(text="先在输入框里填别人打出的牌，例如 5m / 3p / E")
            return
        norm = norm_tile(tile)
        if norm is None:
            self.status.config(text="牌名不认识：" + tile)
            return
        concealed = list(self._last_concealed or [])
        if len(concealed) == 13 - len(self.last_melds) * 3:
            pass
        elif self.last_hand_14 and len(self.last_hand_14) == 13 - len(self.last_melds) * 3 + 1:
            # 手上是摸了摸牌的一张，评估时就当 13 张处理（去掉刚摸的）
            pass
        if not concealed:
            self.status.config(text="还没识别到自己的暗手")
            return
        try:
            results = meld_advisor.evaluate_for_tile(
                concealed, [m["tiles"] for m in self.last_melds], norm)
        except Exception as e:
            self.status.config(text="评估失败: " + str(e)[:60])
            return
        if not results:
            self.card.delete("1.0", "end")
            self.card.insert("end", f"别人打 {display_label(norm)}：你手里没有能组成吃/碰的牌，只能过。")
            return
        self.card.delete("1.0", "end")
        self.card.insert("end", f"别人打 {display_label(norm)}，可鸣方案：\n")
        for r in results:
            self.card.insert("end", f"\n{r['kind']} [{' '.join(display_label(x) for x in r['group'][0])}]\n{r['verdict']}\n")
            self.card.insert("end", f"  不鸣 {r['no_call_shanten']}向听 {r['no_call_ukeire']}进张 | 鸣 {r['call_shanten']}向听 {r['call_ukeire']}进张\n")
        self.card.insert("end", "\n（牌效口径：向听优先，其次进张）")
        self.status.config(text=f"已评估吃碰 {display_label(norm)}")

    # ---------------- 牌谱 ----------------
    def _refresh_records(self):
        for i in self.tree.get_children():
            self.tree.delete(i)
        for r in reversed(self.record_book.records[-100:]):
            v = r.get("verdict", "")
            tag = "good" if v == "最优" else "bad"
            self.tree.insert("", "end", values=(r.get("ts", ""), r.get("discard", ""), v), tags=(tag,))

    def _export(self):
        p = filedialog.asksaveasfilename(defaultextension=".json", initialfile="mahjong_record.json")
        if p:
            self.record_book.export_json(p)

    def _clear(self):
        if messagebox.askyesno("清空", "清空本地牌谱？"):
            self.record_book.clear()
            self._refresh_records()

    def _load_mortal(self):
        p = filedialog.askopenfilename(title="选择 mjai-reviewer report JSON", filetypes=[("JSON", "*.json")])
        if not p:
            return
        try:
            with open(p, "r", encoding="utf-8") as f:
                report = json.load(f)
            table = mortal_review.build_verdict_table(report)
        except Exception as e:
            messagebox.showerror("读取失败", str(e))
            return
        self.card.delete("1.0", "end")
        self.card.insert("end", f"Mortal 裁定（{table.get('model_tag')}）\n"
                                f"打牌 {table['dahai_total']} 次，一致 {table['dahai_same']}，不一致 {table['dahai_wrong']}\n\n")
        for r in table["rows"][:20]:
            if not r["is_dahai"]:
                continue
            mark = "✓" if r["same"] else "✗"
            self.card.insert("end", f"{mark} {r['junme']}巡 我打 {r['actual']}  Mortal {r['best']}\n")

    def _quit(self):
        self.polling = False
        self.destroy()


def main():
    app = SidePanel()
    app.mainloop()


if __name__ == "__main__":
    main()

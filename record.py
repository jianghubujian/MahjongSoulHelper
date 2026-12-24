# -*- coding: utf-8 -*-
"""牌谱记录：每次“我打了哪张 -> 打得好不好”存一条，可导出。

按“局”（一手牌）组织：
  - 每局结束调用 finish_round()：把本局记录另存为 records/round_<时间>.json，
    然后重置局号，下一局从干净的记录开始；
  - record.json 仍然保存全部历史（向下兼容旧版本）。
"""
from __future__ import annotations

import json
import os
import sys
import time

if getattr(sys, "frozen", False):
    BASE_DIR = os.path.dirname(sys.executable)
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
RECORD_DIR = os.path.join(BASE_DIR, "records")
DEFAULT_PATH = os.path.join(RECORD_DIR, "record.json")


def _ensure_dir():
    os.makedirs(RECORD_DIR, exist_ok=True)


class RecordBook:
    def __init__(self, path: str = DEFAULT_PATH):
        self.path = path
        self.records = []
        self.round_no = 1
        self.round_started = time.strftime("%Y-%m-%d %H:%M:%S")
        self._round_active = False
        self.last_round_file = None
        self.load()

    def load(self):
        if os.path.isfile(self.path):
            try:
                with open(self.path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, dict) and isinstance(data.get("records"), list):
                    self.records = data["records"]
                    rounds = [r.get("round", 0) for r in self.records if isinstance(r, dict)]
                    if rounds:
                        self.round_no = max(rounds) + 1
            except Exception:
                self.records = []

    def save(self):
        _ensure_dir()
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump({"version": 1, "records": self.records}, f, ensure_ascii=False, indent=1)

    def add(self, entry: dict):
        entry = dict(entry)
        entry.setdefault("ts", time.strftime("%Y-%m-%d %H:%M:%S"))
        entry["round"] = self.round_no
        self._round_active = True
        self.records.append(entry)
        self.save()
        return entry

    def current_round_records(self):
        return [r for r in self.records if r.get("round") == self.round_no]

    def finish_round(self, reason: str = ""):
        """本局结束：把本局记录另存一份，然后重置局号。

        返回 (本局手数, 存档文件路径或 None)。本局没有记录时只重置、不产生文件。
        """
        cur = self.current_round_records()
        if not cur:
            # 本局没有记录：不落盘、不推进局号，避免等待画面反复触发把局号刷大
            return 0, None
        path = None
        _ensure_dir()
        stamp = time.strftime("%Y%m%d-%H%M%S")
        path = os.path.join(RECORD_DIR, "round_%s.json" % stamp)
        n = 2
        while os.path.exists(path):
            path = os.path.join(RECORD_DIR, "round_%s-%d.json" % (stamp, n))
            n += 1
        payload = {
            "version": 1,
            "round": self.round_no,
            "started": self.round_started,
            "ended": time.strftime("%Y-%m-%d %H:%M:%S"),
            "reason": reason,
            "records": cur,
        }
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False, indent=1)
            self.last_round_file = path
        except Exception:
            path = None
        self.round_no += 1
        self.round_started = time.strftime("%Y-%m-%d %H:%M:%S")
        self._round_active = False
        return len(cur), path

    def undo(self):
        if self.records:
            self.records.pop()
            self.save()

    def clear(self):
        self.records.clear()
        self.save()

    def wrong_ones(self):
        return [r for r in self.records if r.get("verdict") not in ("最优", None)]

    def export_json(self, path: str):
        with open(path, "w", encoding="utf-8") as f:
            json.dump(self.records, f, ensure_ascii=False, indent=1)

    def export_tenhou6(self, path: str):
        """导出一份简化 tenhou6 结构（仅含自己的摸打序列，便于线下复盘）。"""
        # 这个格式只做存档，不是完整对局（缺其他家动作），正式 Mortal 裁定请用牌谱 URL。
        log = []
        for r in self.records:
            log.append({"hand": r.get("hand"), "discard": r.get("discard"),
                        "verdict": r.get("verdict"), "best": r.get("best"),
                        "ts": r.get("ts")})
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"title": ["我的牌谱", "MaJong Helper"], "rule": {"disp": "自用"},
                       "log": log}, f, ensure_ascii=False, indent=1)

# -*- coding: utf-8 -*-
"""牌谱记录：每次“我打了哪张 -> 打得好不好”存一条，可导出。"""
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
        self.load()

    def load(self):
        if os.path.isfile(self.path):
            try:
                with open(self.path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, dict) and isinstance(data.get("records"), list):
                    self.records = data["records"]
            except Exception:
                self.records = []

    def save(self):
        _ensure_dir()
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump({"version": 1, "records": self.records}, f, ensure_ascii=False, indent=1)

    def add(self, entry: dict):
        entry = dict(entry)
        entry.setdefault("ts", time.strftime("%Y-%m-%d %H:%M:%S"))
        self.records.append(entry)
        self.save()
        return entry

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

# -*- coding: utf-8 -*-
"""Mortal 审查接入：解析 mjai-reviewer 输出的 report JSON，并与本地记录合并。"""
from __future__ import annotations

import json
import os
import re
import urllib.request

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def report_json_url(share_url: str) -> str:
    """把 killer_mortal_gui 的 report 页 URL 转成 report JSON 地址。

    https://mjai.ekyu.moe/killerducky/?data=/report/xxxx.json
      -> https://mjai.ekyu.moe/report/xxxx.json
    """
    m = re.search(r"data=([^&]+)", share_url)
    if not m:
        return share_url  # 已经是 JSON 地址或本地路径
    data_path = m.group(1)
    if data_path.startswith("http"):
        return data_path
    return "https://mjai.ekyu.moe" + (data_path if data_path.startswith("/") else "/" + data_path)


def fetch_report(share_url: str) -> dict:
    url = report_json_url(share_url.strip())
    if os.path.isfile(url):
        with open(url, "r", encoding="utf-8") as f:
            return json.load(f)
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        raw = resp.read().decode("utf-8")
    # 可能是 HTML 包着的 JSON（部分页面），取第一个 <body> 的文本
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        m = re.search(r"<body[^>]*>(.*?)</body>", raw, re.S)
        if m:
            text = re.sub(r"<[^>]+>", "", m.group(1))
            return json.loads(text)
        raise


def _action_text(action) -> str:
    if not isinstance(action, dict):
        return str(action)
    t = action.get("type")
    if t == "dahai":
        return "打 " + str(action.get("pai"))
    if t == "tsumo":
        return "自摸 " + str(action.get("pai"))
    if t == "none":
        return "跳过"
    if t in ("chi", "pon", "kan"):
        return t + " " + str(action.get("pai") or action.get("consumed"))
    return t or "?"


def summarize_report(report: dict) -> list[dict]:
    """抽出 Mortal 对“我的每一手打牌”的裁决。

    返回 [{kyoku, honba, junme, actual, best, prob, same, details}]。
    """
    player = report.get("player_id")
    review = report.get("review") or {}
    kyokus = review.get("kyokus") or []
    rows = []
    for ki, kyoku in enumerate(kyokus):
        entries = kyoku.get("entries") or []
        for e in entries:
            if e.get("last_actor") != player:
                continue
            details = e.get("details") or []
            if not details:
                continue
            actual_index = e.get("actual_index", 0)
            best_detail = details[0]
            actual_detail = details[actual_index] if actual_index < len(details) else best_detail
            actual_action = actual_detail.get("action") or e.get("actual")
            best_action = best_detail.get("action") or details[0].get("action")
            # 只看打牌决策，立直/其他也记录
            rows.append({
                "kyoku": kyoku.get("kyoku", ki),
                "honba": kyoku.get("honba", 0),
                "junme": e.get("junme", 0),
                "tile": e.get("tile"),
                "actual": _action_text(actual_action),
                "best": _action_text(best_action),
                "same": bool(e.get("is_equal")),
                "prob": best_detail.get("normProb", best_detail.get("prob")),
                "actual_prob": actual_detail.get("normProb", actual_detail.get("prob")),
                "shanten": e.get("shanten"),
                "is_dahai": (isinstance(actual_action, dict) and actual_action.get("type") == "dahai"),
            })
    return rows


def build_verdict_table(report: dict) -> dict:
    """统计：一致/不一致次数，按局列出。"""
    rows = summarize_report(report)
    dahai = [r for r in rows if r["is_dahai"]]
    same = sum(1 for r in dahai if r["same"])
    return {
        "rows": rows,
        "dahai_total": len(dahai),
        "dahai_same": same,
        "dahai_wrong": len(dahai) - same,
        "model_tag": (report.get("review") or {}).get("model_tag"),
        "rating": (report.get("review") or {}).get("rating"),
    }

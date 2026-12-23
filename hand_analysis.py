# -*- coding: utf-8 -*-
"""调用 Node 端的向听/进张计算（算法来自 killer_mortal_gui/shanten.js + efficiency.js）。"""
from __future__ import annotations

import json
import os
import shutil
import subprocess

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ANALYZE_JS = os.path.join(BASE_DIR, "analyze.mjs")

LABELS = [
    "1m","2m","3m","4m","5m","6m","7m","8m","9m",
    "1p","2p","3p","4p","5p","6p","7p","8p","9p",
    "1s","2s","3s","4s","5s","6s","7s","8s","9s",
    "E","S","W","N","P","F","C",
]
LABEL_TO_INDEX = {name: i for i, name in enumerate(LABELS)}


def find_node() -> str:
    for cand in (os.environ.get("NODE_EXE"), shutil.which("node"),
                 r"D:\node\node.exe", r"C:\Program Files\nodejs\node.exe"):
        if cand and os.path.isfile(cand):
            return cand
    raise RuntimeError("找不到 node.exe，请安装 Node.js 或设置环境变量 NODE_EXE")


def norm_label(label: str) -> str:
    """赤五/普通五归一化，用于 34 计数。"""
    label = label.strip()
    if label.endswith("r") and len(label) == 3:
        return label[:-1]
    return label


def labels_to_counts(labels) -> list[int]:
    counts = [0] * 34
    for lb in labels:
        lb = norm_label(lb)
        if lb in LABEL_TO_INDEX:
            counts[LABEL_TO_INDEX[lb]] += 1
    return counts


def parse_visible(text: str) -> list[int]:
    """把 '1m 5pr E 东 ...' 解析成 34 计数（用于扣减场上可见牌）。"""
    import re
    counts = [0] * 34
    alias = {"东": "E", "南": "S", "西": "W", "北": "N", "白": "P", "发": "F", "中": "C"}
    for tok in re.split(r"[\s,，]+", text.strip()):
        if not tok:
            continue
        if tok in alias:
            tok = alias[tok]
        if tok and tok[-1] in "mpsz":
            if tok[-1] == "z":
                # 1z..7z -> E..C
                try:
                    n = int(tok[:-1])
                except ValueError:
                    continue
                if 1 <= n <= 7:
                    counts[LABEL_TO_INDEX[["E","S","W","N","P","F","C"][n - 1]]] += 1
            else:
                lb = norm_label(tok)
                if lb in LABEL_TO_INDEX:
                    counts[LABEL_TO_INDEX[lb]] += 1
        elif tok in LABEL_TO_INDEX:
            counts[LABEL_TO_INDEX[tok]] += 1
    return counts


def analyze(hand_labels, visible_text: str = "", melds: int = 0) -> dict:
    counts = labels_to_counts(hand_labels)
    visible = parse_visible(visible_text) if visible_text else [0] * 34
    payload = {"hand": counts, "visible": visible, "melds": melds}
    node = find_node()
    proc = subprocess.run(
        [node, ANALYZE_JS],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    out = (proc.stdout or "").strip()
    if not out:
        raise RuntimeError("分析器无输出: " + (proc.stderr or "").strip())
    data = json.loads(out)
    if "error" in data:
        raise RuntimeError(data["error"])
    return data


def verdict_for(analysis: dict, chosen_index: int):
    """根据用户选择的切牌给出评价。返回 dict(rank, total, verdict, best...)。"""
    if analysis.get("mode") != "14":
        return None
    options = analysis["options"]
    chosen = None
    for i, o in enumerate(options):
        if o["discard"] == chosen_index:
            chosen = o
            break
    if chosen is None:
        return None
    best = options[0]
    worst = options[-1]
    if chosen["is_best"]:
        verdict = "最优"
    elif chosen["is_worst"] and not best["is_worst"]:
        verdict = "最差"
    else:
        diff_sh = chosen["shanten"] - best["shanten"]
        diff_uk = best["ukeire"] - chosen["ukeire"]
        if diff_sh > 0:
            verdict = "严重失误（向听落后 %d）" % diff_sh
        elif diff_uk >= 6:
            verdict = "失误（进张少 %d 张）" % diff_uk
        elif diff_uk >= 2:
            verdict = "欠佳（进张少 %d 张）" % diff_uk
        elif diff_uk == 1:
            verdict = "接近最优"
        else:
            verdict = "可接受"
    return {
        "chosen": chosen,
        "best": best,
        "worst": worst,
        "rank": options.index(chosen) + 1,
        "total": len(options),
        "verdict": verdict,
        "best_label": best["label"],
        "worst_label": worst["label"],
        "diff_ukeire": best["ukeire"] - chosen["ukeire"],
        "diff_shanten": chosen["shanten"] - best["shanten"],
    }


if __name__ == "__main__":
    import sys
    hand = sys.argv[1:] or ["5m","6m","8m","1p","2p","2p","6p","7p","5s","6s","E","E","P","4s"]
    result = analyze(hand)
    print(json.dumps(result, ensure_ascii=False, indent=1))

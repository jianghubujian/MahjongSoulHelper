# -*- coding: utf-8 -*-
"""牌效分析器（纯 Python 版，不依赖 Node.js）。

功能与 analyze.mjs 等价：
  - 13 张：给出当前向听、进张、是否听牌
  - 14 张：对每张可切牌算切后向听 + 进张，排序并标出最优/最差
  - 支持副露（用东刻子占位把张数补到 13）
  - 支持扣减场上可见牌
"""
from __future__ import annotations

from mahjong_core import (
    LABELS, LABEL_TO_INDEX, slot, to38, tile38_to_34,
    calculate_minimum_shanten, calculate_ukeire, norm_label,
)


def parse_visible(text: str) -> list:
    """把 '1m 5pr E 东 ...' 解析成 34 计数。"""
    import re
    counts = [0] * 34
    alias = {"东": "E", "南": "S", "西": "W", "北": "N", "白": "P", "发": "F", "中": "C"}
    for tok in re.split(r"[\s,，]+", (text or "").strip()):
        if not tok:
            continue
        tok = alias.get(tok, tok)
        if tok in LABEL_TO_INDEX:
            counts[LABEL_TO_INDEX[tok]] += 1
            continue
        if tok.endswith("z"):
            try:
                n = int(tok[:-1])
            except ValueError:
                continue
            if 1 <= n <= 7:
                counts[LABEL_TO_INDEX[["E", "S", "W", "N", "P", "F", "C"][n - 1]]] += 1
            continue
        if len(tok) >= 2 and tok[-1] in "mps":
            lb = norm_label(tok)
            if lb in LABEL_TO_INDEX:
                counts[LABEL_TO_INDEX[lb]] += 1
    return counts


def analyze(hand_labels, visible_text: str = "", melds=0, meld_sets=None) -> dict:
    """分析手牌。

    melds: 副露组数（0~4）。（兼容旧调用）
    meld_sets: 副露具体牌，[[\"5m\",\"5m\",\"5m\"], ...]，每组 3/4 张。
               给了它就按“刻子/顺子已固定”真正计入向听，而不用占位刻子。
    """
    hand = [0] * 34
    for lb in hand_labels:
        lb = norm_label(lb)
        if lb in LABEL_TO_INDEX:
            hand[LABEL_TO_INDEX[lb]] += 1

    visible = parse_visible(visible_text) if visible_text else [0] * 34
    meld_sets = [list(m) for m in (meld_sets or [])]
    melds = int(melds or 0) if not meld_sets else len(meld_sets)
    total = sum(hand)

    base = to38(hand)
    # 副露只需把“已完成的组数”告诉向听算法，不再用东刻子占位把牌数硬凑到 13
    extra_sets = len(meld_sets) if meld_sets else min(int(melds or 0), 4)
    if meld_sets:
        # 副露牌不在暗手里，扣掉它们在牌山里的可见张数
        for grp in meld_sets:
            for lb in grp:
                lb = norm_label(lb)
                if lb in LABEL_TO_INDEX:
                    visible[LABEL_TO_INDEX[lb]] += 1

    remaining = [4] * 38
    remaining[0] = remaining[10] = remaining[20] = remaining[30] = 0
    for i in range(34):
        remaining[slot(i)] -= hand[i] + visible[i]
        if remaining[slot(i)] < 0:
            remaining[slot(i)] = 0

    if total % 3 == 1:
        sh = calculate_minimum_shanten(base, -2, extra_sets)
        uk = calculate_ukeire(base, remaining, sh, extra_sets)
        tiles = [t for t in (tile38_to_34(x) for x in uk["tiles"]) if t >= 0]
        return {
            "mode": "13",
            "total": total,
            "shanten": sh,
            "ukeire": uk["value"],
            "ukeire_tiles": tiles,
            "ukeire_labels": [LABELS[t] for t in tiles],
            "is_tenpai": sh == 0,
            "waits_labels": [LABELS[t] for t in tiles] if sh == 0 else [],
        }

    if total % 3 == 2:
        options = []
        for i in range(34):
            if hand[i] <= 0:
                continue
            h = base[:]
            h[slot(i)] -= 1
            sh = calculate_minimum_shanten(h, -2, extra_sets)
            uk = calculate_ukeire(h, remaining, sh, extra_sets)
            tiles = [t for t in (tile38_to_34(x) for x in uk["tiles"]) if t >= 0]
            options.append({
                "discard": i,
                "label": LABELS[i],
                "shanten": sh,
                "ukeire": uk["value"],
                "ukeire_tiles": tiles,
                "ukeire_labels": [LABELS[t] for t in tiles],
                "is_tenpai": sh == 0,
                "waits": tiles,
                "waits_labels": [LABELS[t] for t in tiles] if sh == 0 else [],
            })
        options.sort(key=lambda o: (o["shanten"], -o["ukeire"]))
        best_sh, best_uk = options[0]["shanten"], options[0]["ukeire"]
        worst_sh, worst_uk = options[-1]["shanten"], options[-1]["ukeire"]
        for o in options:
            o["is_best"] = o["shanten"] == best_sh and o["ukeire"] == best_uk
            o["is_worst"] = o["shanten"] == worst_sh and o["ukeire"] == worst_uk
        if len(options) > 1 and best_sh == worst_sh and best_uk == worst_uk:
            for o in options:
                o["is_worst"] = False
        return {
            "mode": "14",
            "total": total,
            "shanten_before": options[0]["shanten"],
            "options": options,
        }

    raise ValueError("手牌张数不对：%d" % total)


def verdict_for(analysis: dict, chosen_index: int):
    if analysis.get("mode") != "14":
        return None
    options = analysis["options"]
    chosen = next((o for o in options if o["discard"] == chosen_index), None)
    if chosen is None:
        return None
    best = options[0]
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
        "worst": options[-1],
        "options": options,
        "rank": options.index(chosen) + 1,
        "total": len(options),
        "verdict": verdict,
        "best_label": best["label"],
        "worst_label": options[-1]["label"],
        "diff_ukeire": best["ukeire"] - chosen["ukeire"],
        "diff_shanten": chosen["shanten"] - best["shanten"],
    }

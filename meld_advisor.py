# -*- coding: utf-8 -*-
"""自家副露（吃/碰/杠）识别 + “吃碰是不是牌效最优”的评估。

只算自己的牌效：向听优先，其次进张，不考虑其他玩家。

识别方法（在雀魂实机截图验证过）：
  1. 在右下副露区找白色牌块（副露牌比手牌小一圈、常带透视）；
  2. 取白色牌面四边形透视拉正成 67x108；
  3. 取牌面墨迹 bbox 缩放到 48x48，与 37 张模板的墨迹做归一化相关，
     4 个旋转方向各试一次；横置牌先转 90° 再拉正；
  4. 相邻的 3~4 张合成一组，校验是碰/杠（同牌）或吃（同花色连续）；
  5. 横置的那张就是被鸣的牌（用户规则：上家横置第1张、对家第2张、下家第3张）。
"""
from __future__ import annotations

from collections import Counter

import cv2
import numpy as np

# ---------------------------------------------------------------- 识别

_TPL_CACHE = None


def _order_quad(pts):
    pts = np.asarray(pts, dtype=np.float32).reshape(4, 2)
    s = pts.sum(axis=1)
    d = pts[:, 0] - pts[:, 1]
    return np.array([pts[np.argmin(s)], pts[np.argmax(d)],
                     pts[np.argmax(s)], pts[np.argmin(d)]], dtype=np.float32)


def _white_quad(gray, thr=185):
    _, mask = cv2.threshold(gray, thr, 255, cv2.THRESH_BINARY)
    cs, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not cs:
        return None
    c = max(cs, key=cv2.contourArea)
    if cv2.contourArea(c) < 120:
        return None
    hull = cv2.convexHull(c)
    peri = cv2.arcLength(hull, True)
    ap = cv2.approxPolyDP(hull, 0.035 * peri, True)
    if len(ap) == 4:
        return _order_quad(ap.reshape(-1, 2))
    return _order_quad(cv2.boxPoints(cv2.minAreaRect(c)))


def _warp_face(crop, quad, out=(67, 108)):
    w, h = out
    dst = np.float32([[0, 0], [w - 1, 0], [w - 1, h - 1], [0, h - 1]])
    M = cv2.getPerspectiveTransform(quad, dst)
    return cv2.warpPerspective(crop, M, (w, h))


def _ink_norm(gray, size=(48, 48)):
    ink = (gray < 150).astype(np.uint8)
    ys, xs = np.where(ink > 0)
    if len(xs) < 8:
        return None
    sub = ink[ys.min():ys.max() + 1, xs.min():xs.max() + 1].astype(np.float32) * 255
    sub = cv2.resize(sub, size, interpolation=cv2.INTER_AREA)
    return (sub - sub.mean()) / (sub.std() + 1e-6)


def _templates():
    global _TPL_CACHE
    if _TPL_CACHE is None:
        import vision
        out = []
        for label, t in vision.templates():
            tg = t if t.ndim == 2 else cv2.cvtColor(t, cv2.COLOR_BGR2GRAY)
            for (x1, y1, x2, y2) in ((3, 8, 65, 102), (2, 6, 66, 100)):
                n = _ink_norm(tg[y1:y2, x1:x2])
                if n is not None:
                    out.append((label, n))
        _TPL_CACHE = out
    return _TPL_CACHE


def _norm_label(lb: str) -> str:
    return lb[:-1] if (lb.endswith("r") and len(lb) == 3) else lb


def classify_meld_tile(crop):
    """识别一块副露牌。返回 (label, score)。"""
    if crop is None or crop.size == 0:
        return "?", 0.0
    h0, w0 = crop.shape[:2]
    orientations = [crop]
    if w0 > h0 * 1.12:
        # 横置的牌（被鸣的那张）：转 90° 再拉正
        orientations = [cv2.rotate(crop, cv2.ROTATE_90_CLOCKWISE),
                        cv2.rotate(crop, cv2.ROTATE_90_COUNTERCLOCKWISE)]
    tpls = _templates()
    best = (-1.0, "?")
    for base in orientations:
        gray = cv2.cvtColor(base, cv2.COLOR_BGR2GRAY)
        quad = _white_quad(gray)
        if quad is None:
            continue
        wimg = _warp_face(base, quad)
        gw = cv2.cvtColor(wimg, cv2.COLOR_BGR2GRAY)
        for k in range(4):
            n = _ink_norm(np.rot90(gw, k).copy())
            if n is None:
                continue
            for label, tn in tpls:
                s = float((n * tn).mean())
                if s > best[0]:
                    best = (s, label)
    return best[1], best[0]


def _white_blocks(region_bgr, min_area=350, min_side=22, max_side=220):
    gray = cv2.cvtColor(region_bgr, cv2.COLOR_BGR2GRAY)
    # 阈值 180 且不做闭运算：实机截图里每张副露牌的白面各自独立
    # （190 以上会把缝隙抹平连成一整条）
    _, mask = cv2.threshold(gray, 180, 255, cv2.THRESH_BINARY)
    k = cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3))
    cs, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    out = []
    for c in cs:
        x, y, w, h = cv2.boundingRect(c)
        if w < min_side or h < min_side:
            continue
        if cv2.contourArea(c) < min_area:
            continue
        if max(w, h) > max_side:
            continue
        out.append((int(x), int(y), int(w), int(h)))
    return out


def _back_blocks(region_bgr, ref_w, ref_h, min_area=150):
    """牌背块（暗杠的背面、加杠叠放的那张也可能是背）。

    雀魂的牌背是带纹样的有色面（绿/蓝），不是白牌面；用高饱和 + 尺寸接近
    牌面来筛，配合“必须紧邻某张已识别牌面”的约束避免把桌布误当牌背。
    """
    hsv = cv2.cvtColor(region_bgr, cv2.COLOR_BGR2HSV)
    sat = ((hsv[:, :, 1] > 70) & (hsv[:, :, 2] > 45) & (hsv[:, :, 2] < 245)).astype(np.uint8) * 255
    k = cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3))
    sat = cv2.morphologyEx(sat, cv2.MORPH_CLOSE, k, iterations=1)
    n, _, stats, _ = cv2.connectedComponentsWithStats(sat, 8)
    out = []
    for i in range(1, n):
        x, y, w, h, a = stats[i]
        if a < min_area:
            continue
        # 牌背牌块尺寸应接近牌面（暗杠里是同一副牌），避免把桌布花纹当成牌背
        if not (0.70 * ref_w <= w <= 1.35 * ref_w and 0.70 * ref_h <= h <= 1.35 * ref_h):
            continue
        out.append((int(x), int(y), int(w), int(h)))
    return out


def _near_face(back_box, face_boxes, ref_w, ref_h):
    """牌背块是否紧贴某张牌面（同一行、紧挨着，不是隔了半个牌桌）。"""
    bx, by, bw, bh = back_box
    bcx, bcy = bx + bw / 2.0, by + bh / 2.0
    for (fx, fy, fw, fh) in face_boxes:
        fcx, fcy = fx + fw / 2.0, fy + fh / 2.0
        # 横向紧挨：两张牌水平中心距 ≤ 1.25 个牌宽；纵向中心偏差 ≤ 0.45 牌高
        if abs(bcx - fcx) < ref_w * 1.25 and abs(bcy - fcy) < ref_h * 0.45:
            return True
    return False


def _adjacent(a, b):
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    mw, mh = max(aw, bw), max(ah, bh)
    acx, acy = ax + aw / 2.0, ay + ah / 2.0
    bcx, bcy = bx + bw / 2.0, by + bh / 2.0
    dx, dy = abs(acx - bcx), abs(acy - bcy)
    return (dy < mh * 0.60 and dx < mw * 1.30) or (dx < mw * 0.60 and dy < mh * 1.30)


def _valid_group(labels):
    nrm = [_norm_label(l) for l in labels]
    if len(set(nrm)) == 1 and len(nrm) in (3, 4):
        return "杠" if len(nrm) == 4 else "碰"
    if len(nrm) != 3:
        return None
    if len({l[-1] for l in nrm}) != 1 or nrm[0][-1] == "z":
        return None
    try:
        nums = sorted(int(l[0]) for l in nrm)
    except ValueError:
        return None
    if len(set(nums)) != 3:
        return None
    if all(nums[i + 1] == nums[i] + 1 for i in range(2)):
        return "吃"
    return None


def recognize_melds(rgb, hand_rect=None, min_score=0.45):
    """识别自家副露。返回 [{"kind","tiles","sideways"}]（sideways = 横置牌的下标，-1 未知）。

    杠（明杠/暗杠/加杠）按“碰”输出并附 "kan": True，tiles 取 3 张同牌：
    牌效计算里碰和杠占用的一手副露组数相同、暗手可用张数也相同（13-3*组数），
    所以按碰处理不会把向听算错；4 张同牌组会被压缩成 3 张。
    """
    if rgb is None or rgb.size == 0:
        return []
    h, w = rgb.shape[:2]
    bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
    x1, y1 = int(w * 0.66), int(h * 0.58)
    region = bgr[y1:h, x1:w]
    if region.size == 0:
        return []
    cands = []
    for (bx, by, bw, bh) in _white_blocks(region):
        box = (bx + x1, by + y1, bw, bh)
        if hand_rect:
            cx, cy = box[0] + box[2] / 2.0, box[1] + box[3] / 2.0
            rx1, ry1, rx2, ry2 = hand_rect
            if rx1 <= cx <= rx2 and ry1 <= cy <= ry2:
                continue
        cands.append((box, bx, by, bw, bh))
    if not cands:
        return []
    # 去重叠（同一块牌被不同阈值切成多个）
    cands.sort(key=lambda c: -(c[3] * c[4]))
    kept = []
    for box, bx, by, bw, bh in cands:
        cx, cy = box[0] + bw / 2.0, box[1] + bh / 2.0
        if any(abs(cx - (o[0][0] + o[0][2] / 2.0)) < min(bw, o[0][2]) * 0.6 and
               abs(cy - (o[0][1] + o[0][3] / 2.0)) < min(bh, o[0][3]) * 0.6 for o in kept):
            continue
        kept.append((box, bx, by, bw, bh))

    hits = []
    for box, bx, by, bw, bh in kept:
        crop = region[by:by + bh, bx:bx + bw]
        label, score = classify_meld_tile(crop)
        if score < min_score:
            continue
        sideways = bw > bh * 1.12
        hits.append({"label": label, "score": score, "box": box, "sideways": sideways})
    if not hits:
        return []

    # 牌块尺寸过滤：副露牌与手牌大小接近；把明显偏小/偏大的亮块（文字、UI、桌布亮点）
    # 按尺寸中位数剔掉。真实副露组里同一组牌尺寸差异很小。
    med_h = float(np.median([h["box"][3] for h in hits]))
    med_w = float(np.median([h["box"][2] for h in hits]))
    hits = [h for h in hits
            if 0.62 * med_h <= h["box"][3] <= 1.45 * med_h
            and 0.60 * med_w <= h["box"][2] <= 1.60 * med_w]
    if not hits:
        return []

    # 暗杠/加杠里的牌背没有牌面文字，先在已有牌面附近补“背面占位块”，
    # 再由同组同牌补齐成 3/4 张。
    refw = float(np.median([h["box"][2] for h in hits]))
    refh = float(np.median([h["box"][3] for h in hits]))
    face_boxes = [h["box"] for h in hits]
    for bb in _back_blocks(region, refw, refh):
        # _back_blocks 返回的是 region 局部坐标，牌面 box 已偏移到整图坐标
        bb_full = (bb[0] + x1, bb[1] + y1, bb[2], bb[3])
        if not _near_face(bb_full, face_boxes, refw, refh):
            continue
        cx, cy = bb_full[0] + bb_full[2] / 2.0, bb_full[1] + bb_full[3] / 2.0
        if any(abs(cx - (f[0] + f[2] / 2.0)) < f[2] * 0.55 and
               abs(cy - (f[1] + f[3] / 2.0)) < f[3] * 0.55 for f in face_boxes):
            continue
        hits.append({"label": None, "score": 0.0, "box": bb_full,
                     "sideways": bb_full[2] > bb_full[3] * 1.12, "back": True})

    # 副露组是画面里连续相邻的几张牌：按 x 排序后找“合法副露”的连续窗口
    hits.sort(key=lambda t: (t["box"][0], t["box"][1]))
    # 相邻两张的中心距离不能太远（同一组内）
    groups = []
    i = 0
    n = len(hits)
    while i < n:
        matched = None
        # 先试 4 张（杠），再试 3 张（碰/吃）
        for size in (4, 3):
            if i + size <= n:
                window = hits[i:i + size]
                # 窗口内相邻两张必须紧挨
                ok_adj = all(_adjacent(window[k]["box"], window[k + 1]["box"])
                             for k in range(size - 1))
                if not ok_adj:
                    continue
                known = [t["label"] for t in window if not t.get("back")]
                if not known:
                    continue
                kind = _valid_group(known + [known[0]] * (size - len(known)))
                if kind is not None:
                    matched = (window, known, kind)
                    break
        if matched is None:
            i += 1
            continue
        window, known, kind = matched
        tiles = list(known)
        # 杠统一按碰输出（杠视为碰），tiles 保持 3 张
        is_kan = kind == "杠" or any(t.get("back") for t in window)
        if is_kan and len(tiles) < 3:
            tiles = tiles + [tiles[0]] * (3 - len(tiles))
        tiles = tiles[:3]
        side = [k for k, t in enumerate(window) if t["sideways"]]
        # 横置牌若落在被截掉的位置，按同牌索引就近处理
        side_idx = side[0] if side else -1
        if side_idx >= len(tiles):
            same = [k for k, lb in enumerate(tiles) if _norm_label(lb) == _norm_label(window[side_idx]["label"])]
            side_idx = same[0] if same else -1
        grp = {
            "kind": "碰",
            "tiles": tiles,
            "sideways": side_idx,
            "boxes": [t["box"] for t in window],
        }
        if is_kan:
            grp["kan"] = True
        groups.append(grp)
        i += len(window)
    return groups


# ---------------------------------------------------------------- 牌效评估

def _strip_red(hand, remove_labels):
    """从手牌（可能含赤牌）里按数量扣掉 remove_labels（已归一化）。"""
    hand = list(hand)
    for r in remove_labels:
        for i, h in enumerate(hand):
            if _norm_label(h) == r:
                hand.pop(i)
                break
        else:
            return None
    return hand


def call_options(hand13, tile):
    """13 张手牌 + 被鸣牌 → 可鸣方案 [(kind, group, called)]。"""
    from mahjong_core import LABEL_TO_INDEX
    counts = Counter(_norm_label(x) for x in hand13)
    t = _norm_label(tile)
    if t not in LABEL_TO_INDEX:
        return []
    ti = LABEL_TO_INDEX[t]
    out = []
    if counts.get(t, 0) >= 2:
        out.append(("碰", [t, t, t], t))
    if ti < 27:
        s, n = ti // 9, ti % 9
        for a, b in ((n - 2, n - 1), (n - 1, n + 1), (n + 1, n + 2)):
            if 0 <= a <= 8 and 0 <= b <= 8:
                la = f"{a + 1}{'mps'[s]}"
                lb = f"{b + 1}{'mps'[s]}"
                if counts.get(la, 0) >= 1 and counts.get(lb, 0) >= 1:
                    out.append(("吃", [la, lb, t], t))
    return out


def evaluate_call(hand13, melds, group, called):
    """比较“不鸣”与“鸣牌后最优打一张”的向听/进张。

    hand13: 鸣牌前的暗手（13-3*len(melds) 张）
    melds: 已有的副露列表
    group: 新副露的 3 张牌（含被鸣的牌）
    called: 被鸣的那张牌
    """
    import analyzer_py as ha
    old = [list(m) for m in (melds or [])]
    try:
        base = ha.analyze(hand13, meld_sets=old)
    except Exception:
        return None
    if base.get("mode") != "13":
        return None
    no_sh, no_uk = base["shanten"], base["ukeire"]

    called_n = _norm_label(called)
    remove = []
    taken_called = False
    for lb in group:
        if not taken_called and _norm_label(lb) == called_n:
            taken_called = True
            continue
        remove.append(_norm_label(lb))
    if len(remove) != 2:
        return None
    rest = _strip_red(hand13, remove)
    if rest is None:
        return None
    try:
        after = ha.analyze(rest, meld_sets=old + [list(group)])
    except Exception:
        return None
    if after.get("mode") != "14":
        return None
    opt = after["options"][0]
    call_sh, call_uk = opt["shanten"], opt["ukeire"]

    d_sh = call_sh - no_sh
    d_uk = call_uk - no_uk
    if d_sh < 0:
        verdict = "这次鸣牌是最优：鸣牌后向听更近（%+d）" % d_sh
    elif d_sh > 0:
        verdict = "这次鸣牌不是最优：不鸣更好（鸣牌向听落后 %d）" % d_sh
    elif d_uk > 0:
        verdict = "这次鸣牌是最优：进张多 %d 张" % d_uk
    elif d_uk < 0:
        verdict = "这次鸣牌不是最优：不鸣进张多 %d 张" % (-d_uk)
    else:
        verdict = "两可：鸣牌与不鸣牌效相同"
    kind = "碰" if len(group) >= 3 and len({_norm_label(x) for x in group}) == 1 else "吃"
    return {
        "kind": kind,
        "group": [list(group)],
        "called": called_n,
        "no_call_shanten": no_sh,
        "no_call_ukeire": no_uk,
        "call_shanten": call_sh,
        "call_ukeire": call_uk,
        "delta_shanten": d_sh,
        "delta_ukeire": d_uk,
        "call_best_discard": opt["label"],
        "verdict": verdict,
    }


def evaluate_for_tile(hand13, melds, tile):
    """别人打了 tile：列出所有可鸣方案并各自评估。"""
    out = []
    for kind, group, called in call_options(hand13, tile):
        r = evaluate_call(hand13, melds, group, called)
        if r:
            r["kind"] = kind
            out.append(r)
    return out

# -*- coding: utf-8 -*-
"""手牌识别：在截图上找出手牌区域里的每一张牌并识别。

经验（在雀魂 Steam 默认牌面上验证过）：
  先按白色牌面连通的宽度估出牌的缩放倍率（模板 67x108 → 实际牌宽约 90），
  再拿每张牌模板在整个手牌区域上做 TM_CCOEFF_NORMED 匹配、取高分峰、
  按水平距离去重。比“截单张牌再逐张比对”稳，因为连通域会把牌底部阴影切掉。
"""
from __future__ import annotations

import os
import sys
from dataclasses import dataclass

import cv2
import numpy as np

BASE_DIR = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
TEMPLATE_DIR = os.path.join(BASE_DIR, "assets", "tiles_real")

LABELS = [
    "1m","2m","3m","4m","5m","6m","7m","8m","9m",
    "1p","2p","3p","4p","5p","6p","7p","8p","9p",
    "1s","2s","3s","4s","5s","6s","7s","8s","9s",
    "E","S","W","N","P","F","C",
]
RED_LABELS = ["5mr", "5pr", "5sr"]
ALL_LABELS = LABELS + RED_LABELS
LABEL_TO_INDEX = {name: i for i, name in enumerate(LABELS)}


def imread_unicode(path: str):
    data = np.fromfile(path, dtype=np.uint8)
    if data.size == 0:
        return None
    return cv2.imdecode(data, cv2.IMREAD_COLOR)


def label_to_index(label: str) -> int:
    return LABEL_TO_INDEX[label[:-1] if label.endswith("r") else label]


@dataclass
class TileHit:
    label: str
    score: float
    box: tuple[int, int, int, int]


def _load_templates():
    out = []
    for fname in sorted(os.listdir(TEMPLATE_DIR)):
        if not fname.lower().endswith(".png"):
            continue
        label = fname[:-4]
        if label not in ALL_LABELS:
            continue
        raw = np.fromfile(os.path.join(TEMPLATE_DIR, fname), dtype=np.uint8)
        img = cv2.imdecode(raw, cv2.IMREAD_GRAYSCALE)
        if img is not None:
            out.append((label, img))
    return out


_TEMPLATES = None


def templates():
    global _TEMPLATES
    if _TEMPLATES is None:
        _TEMPLATES = _load_templates()
    return _TEMPLATES


_SCALED_TEMPLATES = {}


def scaled_templates(scale: float):
    """按缩放倍率取（缓存过的）模板，避免每次轮询都重新 resize 37 张模板。"""
    key = round(float(scale), 4)
    items = _SCALED_TEMPLATES.get(key)
    if items is None:
        items = []
        for label, tpl in templates():
            tw = max(8, int(round(tpl.shape[1] * scale)))
            th = max(8, int(round(tpl.shape[0] * scale)))
            t = cv2.resize(tpl, (tw, th), interpolation=cv2.INTER_AREA)
            items.append((label, t, tw, th))
        _SCALED_TEMPLATES[key] = items
    return items


def estimate_scale(gray: np.ndarray):
    """用白色牌面的连通宽度估算模板缩放倍率；找不到时返回 1.35。"""
    h_roi, w_roi = gray.shape[:2]
    _, binary = cv2.threshold(gray, 200, 255, cv2.THRESH_BINARY)
    n, labels, stats, _ = cv2.connectedComponentsWithStats(binary, 8)
    widths = []
    for i in range(1, n):
        x, y, w, h, area = stats[i]
        if h < h_roi * 0.5 or w < h * 0.4 or w > h * 0.95:
            continue
        widths.append(w)
    if not widths:
        return 1.35
    widths.sort()
    med = widths[len(widths) // 2]
    base_w = min(t[1].shape[1] for t in templates())
    return med / float(base_w)


def _match_scales(gray: np.ndarray, scale_set, min_score: float, expected: int):
    h_roi, w_roi = gray.shape[:2]
    cands = []
    for scale in scale_set:
        for label, t, tw, th in scaled_templates(scale):
            if tw > w_roi or th > h_roi:
                continue
            res = cv2.matchTemplate(gray, t, cv2.TM_CCOEFF_NORMED)
            ys, xs = np.where(res >= min_score)
            for y, x in zip(ys, xs):
                cands.append((float(res[y, x]), label, int(x), int(y), tw, th))

    cands.sort(key=lambda c: c[0], reverse=True)
    hits = []
    for score, label, x, y, tw, th in cands:
        cx = x + tw / 2.0
        cy = y + th / 2.0
        # 被明显更大的正确命中完全框住、且分数更低的，是错误尺度下的二次命中；
        # 但一张牌被相邻牌的正常命中部分覆盖时不能丢（否则会漏牌）。
        inner = False
        for h in hits:
            hx, hy, hw, hh = h.box
            if hw >= tw * 1.25 and hh >= th * 1.25 and score < h.score * 0.9:
                if hx <= x and hy <= y and hx + hw >= x + tw and hy + hh >= y + th:
                    inner = True
                    break
        if inner:
            continue
        if any(abs(cx - (h.box[0] + h.box[2] / 2.0)) < tw * 0.5 and
               abs(cy - (h.box[1] + h.box[3] / 2.0)) < th * 0.5 for h in hits):
            continue
        hits.append(TileHit(label=label, score=score, box=(x, y, tw, th)))
        if len(hits) >= expected:
            break
    hits.sort(key=lambda h: h.box[0])
    return [h.label for h in hits], hits


def find_hand_tiles(region_bgr: np.ndarray, expected: int = 14, min_score: float = 0.55,
                    scales=None):
    """在区域里识别牌。返回 (labels, hits)。

    默认（scales=None）走快路径：按白色牌面估出的缩放倍率量化到 0.05 后只匹配一遍，
    命中不足 7 张时才回退到多尺度。识别结果与多尺度一致，耗时约为原来的 1/4。
    """
    if region_bgr is None or region_bgr.size == 0:
        return [], []
    gray = cv2.cvtColor(region_bgr, cv2.COLOR_BGR2GRAY) if region_bgr.ndim == 3 else region_bgr

    if scales is None:
        est = estimate_scale(gray)
        q = max(0.30, min(1.95, round(est / 0.05) * 0.05))
        labels, hits = _match_scales(gray, [q], min_score, expected)
        if len(hits) >= 7:
            return labels, hits
        multi = [q, 0.75, 0.9, 1.0]
        seen = []
        for s in multi:
            if 0.3 < s < 2.0 and all(abs(s - o) > 1e-4 for o in seen):
                seen.append(s)
        return _match_scales(gray, seen, min_score, expected)

    scale_set = []
    for s in scales:
        if s not in scale_set and 0.3 < s < 2.0:
            scale_set.append(s)
    return _match_scales(gray, scale_set, min_score, expected)


def annotate(region_bgr: np.ndarray, hits) -> np.ndarray:
    out = region_bgr.copy()
    for h in hits:
        x, y, w, hh = h.box
        color = (0, 200, 0) if not h.label.startswith("?") else (0, 0, 255)
        cv2.rectangle(out, (x, y), (x + w, y + hh), color, 2)
        cv2.putText(out, h.label, (x + 3, max(20, y - 4)), cv2.FONT_HERSHEY_SIMPLEX, 0.9, color, 2)
    return out


def find_meld_tiles(region_bgr: np.ndarray, min_score: float = 0.5):
    """识别副露区（自家吃碰明暗杠）的牌。

    副露牌比手牌小，且有横置的（被吃/碰的那张侧转 90°）。
    做法：找亮色牌块连通域 → 竖直牌直接匹配；横置牌旋转 90° 后匹配。
    返回 (groups, hits)：groups = [[label, ...], ...] 按从左到右的副露组。
    """
    if region_bgr is None or region_bgr.size == 0:
        return [], []
    gray = cv2.cvtColor(region_bgr, cv2.COLOR_BGR2GRAY) if region_bgr.ndim == 3 else region_bgr
    h_roi, w_roi = gray.shape[:2]
    _, binary = cv2.threshold(gray, 170, 255, cv2.THRESH_BINARY)
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3))
    binary = cv2.morphologyEx(binary, cv2.MORPH_CLOSE, kernel, iterations=1)
    n, labels, stats, _ = cv2.connectedComponentsWithStats(binary, 8)

    hits = []
    for i in range(1, n):
        x, y, w, h, area = stats[i]
        if w < 20 or h < 20:
            continue
        if area < 900:
            continue
        # 副露牌比手牌小、而且可能横着叠放（自己牌河左下角是竖排的）
        if h < 30 or w < 30:
            continue
        aspect = w / float(h)
        if 0.45 < aspect < 0.95:
            crop = region_bgr[y:y + h, x:x + w]
            label, score = classify_single(crop)
        elif 1.15 < aspect < 2.2:
            # 横置的牌：转 90° 再认
            crop = region_bgr[y:y + h, x:x + w]
            crop = cv2.rotate(crop, cv2.ROTATE_90_COUNTERCLOCKWISE)
            label, score = classify_single(crop)
        else:
            continue
        if score is None or score < min_score:
            continue
        hits.append(TileHit(label=label, score=score, box=(int(x), int(y), int(w), int(h))))

    hits.sort(key=lambda t: t.box[0])

    # 分组：相邻牌中心距离 < 1.4 个牌宽视为同一组副露
    groups = []
    cur = []
    last_x = None
    for hit in hits:
        cx = hit.box[0] + hit.box[2] / 2.0
        if last_x is None or cx - last_x < hit.box[2] * 1.45:
            cur.append(hit)
        else:
            if cur:
                groups.append(cur)
            cur = [hit]
        last_x = cx
    if cur:
        groups.append(cur)
    return [[h.label for h in grp] for grp in groups], hits


def classify_single(crop_bgr: np.ndarray):
    """对单个牌块做模板匹配（多尺度，适配副露小牌）。返回 (label, score)。"""
    if crop_bgr is None or crop_bgr.size == 0:
        return "?", 0.0
    gray = cv2.cvtColor(crop_bgr, cv2.COLOR_BGR2GRAY) if crop_bgr.ndim == 3 else crop_bgr
    h, w = gray.shape[:2]
    best = (-1.0, "?")
    for label, tpl in templates():
        for scale in (0.9, 1.0, 1.1):
            tw = max(8, int(round(w * scale)))
            th = max(8, int(round(h * scale)))
            t = cv2.resize(tpl, (tw, th), interpolation=cv2.INTER_AREA)
            if t.shape[0] > h or t.shape[1] > w:
                continue
            res = cv2.matchTemplate(gray, t, cv2.TM_CCOEFF_NORMED)
            _, mx, _, _ = cv2.minMaxLoc(res)
            if mx > best[0]:
                best = (float(mx), label)
        t2 = cv2.resize(tpl, (w, h), interpolation=cv2.INTER_AREA)
        res2 = cv2.matchTemplate(gray, t2, cv2.TM_CCOEFF_NORMED)
        _, mx2, _, _ = cv2.minMaxLoc(res2)
        if mx2 > best[0]:
            best = (float(mx2), label)
    return best[1], best[0]


if __name__ == "__main__":
    import sys
    path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(BASE_DIR, "ref", "demo-discard.png")
    img = imread_unicode(path)
    if img is None:
        print("无法读取图片:", path); raise SystemExit(1)
    h, w = img.shape[:2]
    region = img[int(h * 0.82):int(h * 0.99), int(w * 0.08):int(w * 0.66)]
    labels, hits = find_hand_tiles(region)
    print("找到", len(hits), "张:", labels)
    for hit in hits:
        print(f"  {hit.label}  score={hit.score:.3f}  box={hit.box}")
    out = annotate(region, hits)
    from PIL import Image
    Image.fromarray(cv2.cvtColor(out, cv2.COLOR_BGR2RGB)).save(os.path.join(BASE_DIR, "ref", "annotated.png"))

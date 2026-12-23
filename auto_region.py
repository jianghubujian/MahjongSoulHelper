# -*- coding: utf-8 -*-
"""整窗自动定位手牌：不依赖用户框区域。

原理：手牌的牌面是亮色矩形，且成排出现（一排 2~14 张）。
在整张窗口截图里找所有“亮方块”（按连通域），按行聚类，
取数量最多/最靠下的一行作为手牌行，用该行 x/y/宽高自动推出手牌裁剪区。
识别失败时退回模板匹配找峰。
"""
from __future__ import annotations

import cv2
import numpy as np


def find_tile_row(gray: np.ndarray):
    """在整窗灰度图里找手牌行。返回 (x1, y1, x2, y2) 全图坐标，或 None。"""
    if gray is None or gray.size == 0:
        return None
    h, w = gray.shape[:2]

    # 牌面是亮色矩形；手牌常常连成一整片（间隙 2-3px 在阈值下被闭合），
    # 所以按竖直投影找“连续亮块”，再按宽度切成一张张牌。
    _, binary = cv2.threshold(gray, 185, 255, cv2.THRESH_BINARY)
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3))
    binary = cv2.morphologyEx(binary, cv2.MORPH_CLOSE, kernel, iterations=2)

    n, labels, stats, _ = cv2.connectedComponentsWithStats(binary, 8)
    boxes = []
    for i in range(1, n):
        x, y, bw, bh, area = stats[i]
        if bh <= 0 or bw <= 0:
            continue
        aspect = bw / float(bh)
        # 牌是竖长方形；多张连成一片时 aspect 会变大，也保留
        if not (0.30 < aspect < 12.0):
            continue
        # 只认“竖直的大牌”当暗手：副露牌比手牌小一圈（约 0.06~0.09h），不算手牌。
        if bh < h * 0.10 or bh > h * 0.22:
            continue
        if area < h * h * 0.0012:
            continue
        boxes.append((int(x), int(y), int(bw), int(bh)))

    if not boxes:
        return None

    # 按行聚合：y 中心相近（±0.03h）的算同一行
    boxes.sort(key=lambda b: (b[1] + b[3] / 2.0, b[0]))
    rows = []
    for b in boxes:
        cy = b[1] + b[3] / 2.0
        placed = False
        for row in rows:
            ry = sum(x[1] + x[3] / 2.0 for x in row) / len(row)
            if abs(cy - ry) < h * 0.035:
                row.append(b)
                placed = True
                break
        if not placed:
            rows.append([b])

    # 选“最靠下、宽度最大”的一行当手牌（自己的手牌在画面最下方）
    def row_score(row):
        xs = sorted(r[0] for r in row)
        y_center = sum(r[1] + r[3] / 2.0 for r in row) / len(row)
        width_sum = sum(r[2] for r in row)
        return (y_center / float(h), width_sum, len(row))

    rows.sort(key=row_score, reverse=True)
    best = rows[0]
    x1 = min(b[0] for b in best)
    y1 = min(b[1] for b in best)
    x2 = max(b[0] + b[2] for b in best)
    y2 = max(b[1] + b[3] for b in best)
    # 竖向上多留一点：手牌牌面高度里只有上 ~2/3 是白色，模板要完整牌面才能匹配
    pad_x = int((x2 - x1) * 0.02)
    pad_y = int((y2 - y1) * 0.35)
    return (max(0, x1 - pad_x), max(0, y1 - pad_y),
            min(w, x2 + pad_x), min(h, y2 + pad_y))

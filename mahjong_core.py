# -*- coding: utf-8 -*-
"""日麻向听与进张计算（Python 移植版，逻辑与 killer_mortal_gui 的 shanten.js / efficiency.js 一致）。

移植的目的：让打包后的 exe 不依赖 Node.js。
"""

LABELS = [
    "1m","2m","3m","4m","5m","6m","7m","8m","9m",
    "1p","2p","3p","4p","5p","6p","7p","8p","9p",
    "1s","2s","3s","4s","5s","6s","7s","8s","9s",
    "E","S","W","N","P","F","C",
]
LABEL_TO_INDEX = {name: i for i, name in enumerate(LABELS)}


def slot(i: int) -> int:
    """34 索引 -> 38 槽位（1-9m, 11-19p, 21-29s, 31-37 字牌）。"""
    if i < 9:
        return i + 1
    if i < 18:
        return i + 2
    if i < 27:
        return i + 3
    return i + 4


def to38(counts34):
    a = [0] * 38
    for i in range(34):
        a[slot(i)] = int(counts34[i])
    return a


def tile38_to_34(t: int) -> int:
    if 1 <= t <= 9:
        return t - 1
    if 11 <= t <= 19:
        return t - 2
    if 21 <= t <= 29:
        return t - 3
    if 31 <= t <= 37:
        return t - 4
    return -1


def calculate_chiitoitsu_shanten(hand) -> int:
    pair_count = 0
    unique = 0
    for i in range(1, len(hand)):
        if hand[i] == 0:
            continue
        unique += 1
        if hand[i] >= 2:
            pair_count += 1
    shanten = 6 - pair_count
    if unique < 7:
        shanten += 7 - unique
    return shanten


def calculate_kokushi_shanten(hand) -> int:
    unique = 0
    has_pair = 0
    for i in range(1, len(hand)):
        if i % 10 == 1 or i % 10 == 9 or i > 30:
            if hand[i] != 0:
                unique += 1
                if hand[i] >= 2:
                    has_pair = 1
    return 13 - unique - has_pair


class _StandardShanten:
    def __init__(self, hand, minimum_shanten=-2, extra_sets=0):
        self.hand = list(hand)
        self.complete_sets = int(extra_sets)
        self.partial_sets = 0
        self.pair = 0
        self.best = 8
        self.has_given_minimum = True
        self.minimum = minimum_shanten
        if minimum_shanten == -2:
            self.has_given_minimum = False
            self.minimum = -1

    def remove_completed_sets(self, i: int):
        if self.best <= self.minimum:
            return
        hand = self.hand
        n = len(hand)
        while i < n and hand[i] == 0:
            i += 1
        if i >= n:
            self.remove_potential_sets(1)
            return

        if hand[i] >= 3:
            self.complete_sets += 1
            hand[i] -= 3
            self.remove_completed_sets(i)
            hand[i] += 3
            self.complete_sets -= 1

        if i < 30 and hand[i + 1] != 0 and hand[i + 2] != 0:
            self.complete_sets += 1
            hand[i] -= 1; hand[i + 1] -= 1; hand[i + 2] -= 1
            self.remove_completed_sets(i)
            hand[i] += 1; hand[i + 1] += 1; hand[i + 2] += 1
            self.complete_sets -= 1

        self.remove_completed_sets(i + 1)

    def remove_potential_sets(self, i: int):
        if self.best <= self.minimum:
            return
        if self.has_given_minimum and self.complete_sets < 3 - self.minimum:
            return
        hand = self.hand
        n = len(hand)
        while i < n and hand[i] == 0:
            i += 1
        if i >= n:
            cur = 8 - (self.complete_sets * 2) - self.partial_sets - self.pair
            if cur < self.best:
                self.best = cur
            return

        if self.complete_sets + self.partial_sets < 4:
            if hand[i] == 2:
                self.partial_sets += 1
                hand[i] -= 2
                self.remove_potential_sets(i)
                hand[i] += 2
                self.partial_sets -= 1

            if i < 30 and hand[i + 1] != 0:
                self.partial_sets += 1
                hand[i] -= 1; hand[i + 1] -= 1
                self.remove_potential_sets(i)
                hand[i] += 1; hand[i + 1] += 1
                self.partial_sets -= 1

            if i < 30 and i % 10 <= 8 and hand[i + 2] != 0:
                self.partial_sets += 1
                hand[i] -= 1; hand[i + 2] -= 1
                self.remove_potential_sets(i)
                hand[i] += 1; hand[i + 2] += 1
                self.partial_sets -= 1

        self.remove_potential_sets(i + 1)


def calculate_standard_shanten(hand, minimum_shanten=-2, extra_sets=0) -> int:
    st = _StandardShanten(hand, minimum_shanten, extra_sets)
    for i in range(1, len(st.hand)):
        if st.hand[i] >= 2:
            st.pair += 1
            st.hand[i] -= 2
            st.remove_completed_sets(1)
            st.hand[i] += 2
            st.pair -= 1
    st.remove_completed_sets(1)
    return st.best


def calculate_minimum_shanten(hand, minimum_shanten=-2, extra_sets=0) -> int:
    if extra_sets > 0:
        # 有副露时七对/国士不可能，只看标准形
        return calculate_standard_shanten(hand, minimum_shanten, extra_sets)
    chiitoi = calculate_chiitoitsu_shanten(hand)
    if chiitoi < 0:
        return chiitoi
    kokushi = calculate_kokushi_shanten(hand)
    if kokushi < 3:
        return kokushi
    standard = calculate_standard_shanten(hand, minimum_shanten, extra_sets)
    return min(standard, chiitoi, kokushi)


def calculate_ukeire(hand, remaining, base_shanten=None, extra_sets=0):
    """给定 13 张（或副露补齐后的）手牌，算能进张提升向听的牌与张数。"""
    if base_shanten is None:
        base_shanten = calculate_minimum_shanten(hand, -2, extra_sets)
    has_man = any(hand[i] > 0 for i in range(1, 10))
    has_pin = any(hand[i] > 0 for i in range(11, 20))
    has_sou = any(hand[i] > 0 for i in range(21, 30))

    value = 0
    tiles = []
    for added in range(1, len(hand)):
        if remaining[added] == 0:
            continue
        if added % 10 == 0:
            continue
        if not has_man and 1 < added < 9:
            continue
        if not has_pin and 11 < added < 19:
            continue
        if not has_sou and 21 < added < 29:
            continue
        hand[added] += 1
        if calculate_minimum_shanten(hand, base_shanten - 1, extra_sets) < base_shanten:
            value += remaining[added]
            tiles.append(added)
        hand[added] -= 1
    return {"value": value, "tiles": tiles}


def norm_label(label: str) -> str:
    label = label.strip()
    if label.endswith("r") and len(label) == 3:
        return label[:-1]
    return label


def labels_to_counts(labels) -> list:
    counts = [0] * 34
    for lb in labels:
        lb = norm_label(lb)
        if lb in LABEL_TO_INDEX:
            counts[LABEL_TO_INDEX[lb]] += 1
    return counts

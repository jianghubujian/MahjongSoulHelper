package com.mahjongsoul.helper

/**
 * 日麻向听 / 进张计算，纯 Kotlin 移植自本项目 Python 版 mahjong_core.py
 * （原逻辑与 killer_mortal_gui 的 shanten.js / efficiency.js 一致）。
 */
object Shanten {
    val LABELS = arrayOf(
        "1m", "2m", "3m", "4m", "5m", "6m", "7m", "8m", "9m",
        "1p", "2p", "3p", "4p", "5p", "6p", "7p", "8p", "9p",
        "1s", "2s", "3s", "4s", "5s", "6s", "7s", "8s", "9s",
        "E", "S", "W", "N", "P", "F", "C"
    )
    val LABEL_TO_INDEX: Map<String, Int> = LABELS.withIndex().associate { it.value to it.index }

    fun slot(i: Int): Int = when {
        i < 9 -> i + 1
        i < 18 -> i + 2
        i < 27 -> i + 3
        else -> i + 4
    }

    fun to38(counts34: IntArray): IntArray {
        val a = IntArray(38)
        for (i in 0 until 34) a[slot(i)] = counts34[i]
        return a
    }

    fun tile38To34(t: Int): Int = when {
        t in 1..9 -> t - 1
        t in 11..19 -> t - 2
        t in 21..29 -> t - 3
        t in 31..37 -> t - 4
        else -> -1
    }

    fun normLabel(lb: String): String =
        if (lb.endsWith("r") && lb.length == 3) lb.substring(0, 2) else lb

    fun labelsToCounts(labels: List<String>): IntArray {
        val c = IntArray(34)
        for (lb0 in labels) {
            val lb = normLabel(lb0)
            val i = LABEL_TO_INDEX[lb]
            if (i != null) c[i]++
        }
        return c
    }

    private fun chiitoitsu(hand: IntArray): Int {
        var pairs = 0
        var unique = 0
        for (i in 1 until hand.size) {
            if (hand[i] == 0) continue
            unique++
            if (hand[i] >= 2) pairs++
        }
        var s = 6 - pairs
        if (unique < 7) s += 7 - unique
        return s
    }

    private fun kokushi(hand: IntArray): Int {
        var unique = 0
        var pair = 0
        for (i in 1 until hand.size) {
            if (i % 10 == 1 || i % 10 == 9 || i > 30) {
                if (hand[i] != 0) {
                    unique++
                    if (hand[i] >= 2) pair = 1
                }
            }
        }
        return 13 - unique - pair
    }

    private class Standard(hand: IntArray, minimum: Int, extraSets: Int) {
        val h = hand.copyOf()
        var complete = extraSets
        var partial = 0
        var pair = 0
        var best = 8
        val hasGivenMinimum = minimum != -2
        val min = if (minimum == -2) -1 else minimum

        fun removeCompleted(i0: Int) {
            if (best <= min) return
            var i = i0
            while (i < h.size && h[i] == 0) i++
            if (i >= h.size) { removePotential(1); return }
            if (h[i] >= 3) {
                complete++; h[i] -= 3
                removeCompleted(i)
                h[i] += 3; complete--
            }
            if (i < 30 && h[i + 1] != 0 && h[i + 2] != 0) {
                complete++; h[i]--; h[i + 1]--; h[i + 2]--
                removeCompleted(i)
                h[i]++; h[i + 1]++; h[i + 2]++; complete--
            }
            removeCompleted(i + 1)
        }

        fun removePotential(i0: Int) {
            if (best <= min) return
            if (hasGivenMinimum && complete < 3 - min) return
            var i = i0
            while (i < h.size && h[i] == 0) i++
            if (i >= h.size) {
                val cur = 8 - complete * 2 - partial - pair
                if (cur < best) best = cur
                return
            }
            if (complete + partial < 4) {
                if (h[i] == 2) {
                    partial++; h[i] -= 2
                    removePotential(i)
                    h[i] += 2; partial--
                }
                if (i < 30 && h[i + 1] != 0) {
                    partial++; h[i]--; h[i + 1]--
                    removePotential(i)
                    h[i]++; h[i + 1]++; partial--
                }
                if (i < 30 && i % 10 <= 8 && h[i + 2] != 0) {
                    partial++; h[i]--; h[i + 2]--
                    removePotential(i)
                    h[i]++; h[i + 2]++; partial--
                }
            }
            removePotential(i + 1)
        }
    }

    fun standardShanten(hand: IntArray, minimum: Int = -2, extraSets: Int = 0): Int {
        val st = Standard(hand, minimum, extraSets)
        for (i in 1 until st.h.size) {
            if (st.h[i] >= 2) {
                st.pair++; st.h[i] -= 2
                st.removeCompleted(1)
                st.h[i] += 2; st.pair--
            }
        }
        st.removeCompleted(1)
        return st.best
    }

    fun minimumShanten(hand: IntArray, minimum: Int = -2, extraSets: Int = 0): Int {
        if (extraSets > 0) return standardShanten(hand, minimum, extraSets)
        val c = chiitoitsu(hand)
        if (c < 0) return c
        val k = kokushi(hand)
        if (k < 3) return k
        val s = standardShanten(hand, minimum, extraSets)
        return minOf(s, c, k)
    }

    /** 13 张（或副露补齐后）的进张：返回 (张数, 34 索引列表)。 */
    fun ukeire(hand: IntArray, remaining: IntArray, baseShanten: Int = -99, extraSets: Int = 0): Pair<Int, List<Int>> {
        val base = if (baseShanten == -99) minimumShanten(hand, -2, extraSets) else baseShanten
        val hasMan = (1..9).any { hand[it] > 0 }
        val hasPin = (11..19).any { hand[it] > 0 }
        val hasSou = (21..29).any { hand[it] > 0 }
        var value = 0
        val tiles = ArrayList<Int>()
        for (added in 1 until hand.size) {
            if (remaining[added] == 0) continue
            if (added % 10 == 0) continue
            if (!hasMan && added > 1 && added < 9) continue
            if (!hasPin && added > 11 && added < 19) continue
            if (!hasSou && added > 21 && added < 29) continue
            hand[added]++
            if (minimumShanten(hand, base - 1, extraSets) < base) {
                value += remaining[added]
                tiles.add(added)
            }
            hand[added]--
        }
        return value to tiles
    }
}

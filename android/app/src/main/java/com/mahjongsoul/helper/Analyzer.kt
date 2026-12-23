package com.mahjongsoul.helper

/** 牌效分析：与 Python 版 analyzer_py.py / meld_advisor.py 等价。 */
object Analyzer {
    data class Option(
        val discard: Int,
        val label: String,
        val shanten: Int,
        val ukeire: Int,
        val ukeireLabels: List<String>,
        val isTenpai: Boolean,
        val waitsLabels: List<String>,
        var isBest: Boolean = false,
        var isWorst: Boolean = false
    )

    data class Result13(
        val mode: String = "13",
        val total: Int,
        val shanten: Int,
        val ukeire: Int,
        val ukeireLabels: List<String>,
        val isTenpai: Boolean,
        val waitsLabels: List<String>
    )

    data class Result14(
        val mode: String = "14",
        val total: Int,
        val options: List<Option>,
        val shantenBefore: Int
    )

    private fun remaining38(hand: IntArray, visible: IntArray): IntArray {
        val rem = IntArray(38) { 4 }
        rem[0] = 0; rem[10] = 0; rem[20] = 0; rem[30] = 0
        for (i in 0 until 34) {
            val v = rem[Shanten.slot(i)] - hand[i] - visible[i]
            rem[Shanten.slot(i)] = if (v < 0) 0 else v
        }
        return rem
    }

    /**
     * meldSets: 副露各组（含 4 张杠），空表示门清。
     * 返回 Any（Result13 或 Result14），张数不合法时抛异常。
     */
    fun analyze(handLabels: List<String>, meldSets: List<List<String>> = emptyList(), visible: IntArray = IntArray(34)): Any {
        val hand = Shanten.labelsToCounts(handLabels)
        val total = hand.sum()
        val base = Shanten.to38(hand)
        val extra = meldSets.size
        val vis = visible.copyOf()
        for (g in meldSets) for (lb in g) {
            val i = Shanten.LABEL_TO_INDEX[Shanten.normLabel(lb)]
            if (i != null) vis[i]++
        }
        val rem = remaining38(hand, vis)
        val mod = total % 3
        if (mod == 1) {
            val sh = Shanten.minimumShanten(base, -2, extra)
            val (uk, tiles38) = Shanten.ukeire(base, rem, sh, extra)
            val tiles = tiles38.map { Shanten.tile38To34(it) }.filter { it >= 0 }
            return Result13(
                total = total, shanten = sh, ukeire = uk,
                ukeireLabels = tiles.map { Shanten.LABELS[it] },
                isTenpai = sh == 0,
                waitsLabels = if (sh == 0) tiles.map { Shanten.LABELS[it] } else emptyList()
            )
        }
        if (mod == 2) {
            val options = ArrayList<Option>()
            for (i in 0 until 34) {
                if (hand[i] <= 0) continue
                val h = base.copyOf()
                h[Shanten.slot(i)]--
                val sh = Shanten.minimumShanten(h, -2, extra)
                val (uk, tiles38) = Shanten.ukeire(h, rem, sh, extra)
                val tiles = tiles38.map { Shanten.tile38To34(it) }.filter { it >= 0 }
                options.add(
                    Option(
                        discard = i, label = Shanten.LABELS[i], shanten = sh, ukeire = uk,
                        ukeireLabels = tiles.map { Shanten.LABELS[it] },
                        isTenpai = sh == 0,
                        waitsLabels = if (sh == 0) tiles.map { Shanten.LABELS[it] } else emptyList()
                    )
                )
            }
            require(options.isNotEmpty()) { "没有可切牌" }
            options.sortWith(compareBy({ it.shanten }, { -it.ukeire }))
            val bestSh = options[0].shanten; val bestUk = options[0].ukeire
            val worstSh = options.last().shanten; val worstUk = options.last().ukeire
            for (o in options) {
                o.isBest = o.shanten == bestSh && o.ukeire == bestUk
                o.isWorst = o.shanten == worstSh && o.ukeire == worstUk
            }
            if (options.size > 1 && bestSh == worstSh && bestUk == worstUk) {
                for (o in options) o.isWorst = false
            }
            return Result14(total = total, options = options, shantenBefore = options[0].shanten)
        }
        throw IllegalArgumentException("手牌张数不对：$total")
    }

    fun verdictFor(res14: Result14, discardIndex: Int): String {
        val chosen = res14.options.firstOrNull { it.discard == discardIndex } ?: return ""
        val best = res14.options[0]
        val worst = res14.options.last()
        return when {
            chosen.isBest -> "最优"
            chosen.isWorst && !best.isWorst -> "最差"
            else -> {
                val dSh = chosen.shanten - best.shanten
                val dUk = best.ukeire - chosen.ukeire
                when {
                    dSh > 0 -> "严重失误（向听落后 $dSh）"
                    dUk >= 6 -> "失误（进张少 $dUk 张）"
                    dUk >= 2 -> "欠佳（进张少 $dUk 张）"
                    dUk == 1 -> "接近最优"
                    else -> "可接受"
                }
            }
        }
    }
}

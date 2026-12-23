package com.mahjongsoul.helper

/** 吃碰评估：pure Kotlin 版，对应项目根目录 meld_advisor.py 的牌效部分。 */
object CallAdvisor {
    data class CallEval(
        val kind: String,
        val group: List<String>,
        val called: String,
        val noCallShanten: Int,
        val noCallUkeire: Int,
        val callShanten: Int,
        val callUkeire: Int,
        val deltaShanten: Int,
        val deltaUkeire: Int,
        val callBestDiscard: String,
        val verdict: String
    )

    private fun norm(lb: String) = if (lb.endsWith("r") && lb.length == 3) lb.substring(0, 2) else lb

    /** 13 张暗手 + 别人打出的牌 → 可鸣方案 (kind, group, called)。 */
    fun callOptions(hand13: List<String>, tile: String): List<Triple<String, List<String>, String>> {
        val counts = hand13.groupingBy { norm(it) }.eachCount()
        val t = norm(tile)
        val ti = Shanten.LABEL_TO_INDEX[t] ?: return emptyList()
        val out = ArrayList<Triple<String, List<String>, String>>()
        if ((counts[t] ?: 0) >= 2) out.add(Triple("碰", listOf(t, t, t), t))
        if (ti < 27) {
            val s = ti / 9
            val n = ti % 9
            val suits = "mps"
            for ((a, b) in listOf(n - 2 to n - 1, n - 1 to n + 1, n + 1 to n + 2)) {
                if (a in 0..8 && b in 0..8) {
                    val la = "${a + 1}${suits[s]}"
                    val lb = "${b + 1}${suits[s]}"
                    if ((counts[la] ?: 0) >= 1 && (counts[lb] ?: 0) >= 1) {
                        out.add(Triple("吃", listOf(la, lb, t), t))
                    }
                }
            }
        }
        return out
    }

    private fun stripRed(hand: List<String>, removeLabels: List<String>): List<String>? {
        val out = hand.toMutableList()
        for (r in removeLabels) {
            val idx = out.indexOfFirst { norm(it) == r }
            if (idx < 0) return null
            out.removeAt(idx)
        }
        return out
    }

    fun evaluateCall(
        hand13: List<String>,
        melds: List<List<String>>,
        group: List<String>,
        called: String
    ): CallEval? {
        val old = melds.map { it.toList() }
        val base = Analyzer.analyze(hand13, old) as? Analyzer.Result13 ?: return null
        val noSh = base.shanten
        val noUk = base.ukeire

        val calledN = norm(called)
        val remove = ArrayList<String>()
        var taken = false
        for (lb in group) {
            if (!taken && norm(lb) == calledN) {
                taken = true
                continue
            }
            remove.add(norm(lb))
        }
        if (remove.size != 2) return null
        val rest = stripRed(hand13, remove) ?: return null
        val after = Analyzer.analyze(rest, old + listOf(group.toList())) as? Analyzer.Result14 ?: return null
        val opt = after.options[0]
        val callSh = opt.shanten
        val callUk = opt.ukeire

        val dSh = callSh - noSh
        val dUk = callUk - noUk
        val verdict = when {
            dSh < 0 -> "这次鸣牌是最优：鸣牌后向听更近（${if (dSh >= 0) "+" else ""}$dSh）"
            dSh > 0 -> "这次鸣牌不是最优：不鸣更好（鸣牌向听落后 $dSh）"
            dUk > 0 -> "这次鸣牌是最优：进张多 $dUk 张"
            dUk < 0 -> "这次鸣牌不是最优：不鸣进张多 ${-dUk} 张"
            else -> "两可：鸣牌与不鸣牌效相同"
        }
        val kind = if (group.size >= 3 && group.map { norm(it) }.toSet().size == 1) "碰" else "吃"
        return CallEval(
            kind = kind, group = group, called = calledN,
            noCallShanten = noSh, noCallUkeire = noUk,
            callShanten = callSh, callUkeire = callUk,
            deltaShanten = dSh, deltaUkeire = dUk,
            callBestDiscard = opt.label, verdict = verdict
        )
    }

    fun evaluateForTile(hand13: List<String>, melds: List<List<String>>, tile: String): List<CallEval> {
        val out = ArrayList<CallEval>()
        for ((kind, group, called) in callOptions(hand13, tile)) {
            val r = evaluateCall(hand13, melds, group, called)
            if (r != null) out.add(r.copy(kind = kind))
        }
        return out
    }

    /** 把 "3m 4m 5mr E 东 1z" 之类的输入解析成牌名列表（未知 token 忽略）。 */
    fun parseTiles(text: String): List<String> {
        val alias = mapOf("东" to "E", "南" to "S", "西" to "W", "北" to "N", "白" to "P", "发" to "F", "中" to "C")
        val out = ArrayList<String>()
        for (tok0 in text.split(Regex("[\\s,，]+"))) {
            val tok = alias[tok0.trim()] ?: tok0.trim()
            if (tok.isEmpty()) continue
            if (tok in Shanten.LABEL_TO_INDEX) { out.add(tok); continue }
            if (tok.endsWith("r") && tok.length == 3 && tok.substring(0, 2) in Shanten.LABEL_TO_INDEX) { out.add(tok); continue }
            if (tok.endsWith("z")) {
                val n = tok.dropLast(1).toIntOrNull()
                if (n != null && n in 1..7) out.add(Shanten.LABELS[27 + n - 1])
            }
        }
        return out
    }
}

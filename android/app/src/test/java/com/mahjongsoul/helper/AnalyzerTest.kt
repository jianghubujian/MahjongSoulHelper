package com.mahjongsoul.helper

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Test

/** 与 Python 版 analyzer_py.py / meld_advisor.py 的基准值对齐（纯 JVM 单测）。 */
class AnalyzerTest {

    @Test
    fun thirteenTileShantenAndUkeire() {
        val hand = listOf("3m", "4m", "5m", "6m", "6m", "7m", "7m", "2p", "8s", "8s", "9s", "4s", "6s")
        val res = Analyzer.analyze(hand) as Analyzer.Result13
        assertEquals(2, res.shanten)
        assertEquals(25, res.ukeire)
    }

    @Test
    fun fourteenTileWithMeldPon() {
        val hand = listOf("3m", "4m", "5mr", "6m", "6m", "7m", "7m", "2p", "2s", "4s", "6s")
        val res = Analyzer.analyze(hand, listOf(listOf("9p", "9p", "9p"))) as Analyzer.Result14
        assertEquals("2p", res.options[0].label)
        assertEquals(1, res.options[0].shanten)
        assertEquals(12, res.options[0].ukeire)
    }

    @Test
    fun eightTileWithTwoMelds() {
        val hand = listOf("3m", "3m", "4m", "6m", "7m", "7m", "4s", "6s")
        val res = Analyzer.analyze(
            hand,
            listOf(listOf("4m", "5m", "6m"), listOf("9p", "9p", "9p"))
        ) as Analyzer.Result14
        assertEquals("4m", res.options[0].label)
        assertEquals(1, res.options[0].shanten)
        assertEquals(15, res.options[0].ukeire)
    }

    @Test
    fun callEvaluationChi() {
        val hand = listOf("3m", "5m", "6m", "6m", "7m", "7m", "2p", "8s", "8s", "9s", "4s", "6s", "5s")
        val r = CallAdvisor.evaluateCall(hand, emptyList(), listOf("4m", "5m", "6m"), "4m")
        assertNotNull(r)
        r!!
        assertEquals(2, r.noCallShanten)
        assertEquals(50, r.noCallUkeire)
        assertEquals(2, r.callShanten)
        assertEquals(50, r.callUkeire)
        assertEquals("6m", r.callBestDiscard)
    }

    @Test
    fun callEvaluationWithExistingMeld() {
        val hand = listOf("3m", "3m", "4m", "6m", "7m", "7m", "4s", "6s", "5m", "5m")
        val r = CallAdvisor.evaluateCall(
            hand,
            listOf(listOf("9p", "9p", "9p")),
            listOf("7m", "5m", "6m"),
            "7m"
        )
        assertNotNull(r)
        r!!
        assertEquals(1, r.noCallShanten)
        assertEquals(14, r.noCallUkeire)
        assertEquals(0, r.callShanten)
        assertEquals(4, r.callUkeire)
        assertEquals("3m", r.callBestDiscard)
    }
}

package com.mahjongsoul.helper

import android.graphics.BitmapFactory
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith

/** 在真机/模拟器上跑 Kotlin 版识别链路，用桌面端真机截图做回归。 */
@RunWith(AndroidJUnit4::class)
class VisionInstrumentedTest {

    private fun load(name: String): android.graphics.Bitmap {
        val ctx = InstrumentationRegistry.getInstrumentation().context
        val bytes = ctx.assets.open(name).use { it.readBytes() }
        return BitmapFactory.decodeByteArray(bytes, 0, bytes.size)
    }

    private fun analyze(name: String): Triple<List<String>, List<MeldVision.Group>, IntArray?> {
        val ctx = InstrumentationRegistry.getInstrumentation().targetContext
        val bmp = load(name)
        val gray = TileVision.bitmapToGray(bmp)
        val rect = AutoRegion.findTileRow(gray)
        assertNotNull("$name: 应该能定位手牌行", rect)
        val r = rect!!
        val roi = org.opencv.core.Mat(gray, org.opencv.core.Rect(r[0], r[1], r[2] - r[0], r[3] - r[1]))
        val (labels, _) = TileVision.findHandTiles(roi, ctx, expected = 14, minScore = 0.45)
        roi.release()
        val melds = MeldVision.recognizeMelds(gray, ctx, r)
        gray.release()
        return Triple(labels, melds, r)
    }

    @Test
    fun recognizePonScreenshot() {
        val (labels, melds, _) = analyze("user_pon.png")
        assertEquals(
            listOf("3m", "4m", "5mr", "6m", "6m", "7m", "7m", "2p", "2s", "4s", "6s"),
            labels
        )
        assertTrue("应识别到 1 组副露: $melds", melds.size == 1)
        assertEquals("碰", melds[0].kind)
        assertEquals(listOf("9p", "9p", "9p"), melds[0].tiles)
        assertEquals(1, melds[0].sideways)
    }

    @Test
    fun recognizeChiScreenshot() {
        val (labels, melds, _) = analyze("user_chi.png")
        assertEquals(listOf("3m", "3m", "4m", "6m", "7m", "7m", "4s", "6s"), labels)
        assertTrue("应识别到 2 组副露: $melds", melds.size == 2)
        assertEquals("吃", melds[0].kind)
        assertEquals(listOf("7m", "5m", "6m"), melds[0].tiles)
        assertEquals(0, melds[0].sideways)
        assertEquals("碰", melds[1].kind)
        assertEquals(listOf("9p", "9p", "9p"), melds[1].tiles)
        assertEquals(1, melds[1].sideways)
    }
}

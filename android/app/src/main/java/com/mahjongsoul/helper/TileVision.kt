package com.mahjongsoul.helper

import android.content.Context
import android.graphics.BitmapFactory
import org.opencv.android.Utils
import org.opencv.core.CvType
import org.opencv.core.Mat
import org.opencv.core.Point
import org.opencv.core.Size
import org.opencv.imgcodecs.Imgcodecs
import org.opencv.imgproc.Imgproc
import kotlin.math.abs

/** 牌面模板加载 + 手牌识别（移植自桌面版 vision.py）。 */
object TileVision {
    const val ASSET_DIR = "tiles_real"

    val ALL_LABELS: List<String> = Shanten.LABELS.toList() + listOf("5mr", "5pr", "5sr")

    data class Hit(val label: String, val score: Double, val box: IntArray)

    private var cache: List<Pair<String, Mat>>? = null

    /** 必须在 OpenCVLoader.initLocal() 之后调用。 */
    fun templates(ctx: Context): List<Pair<String, Mat>> {
        cache?.let { return it }
        val out = ArrayList<Pair<String, Mat>>()
        for (label in ALL_LABELS) {
            val path = "$ASSET_DIR/$label.png"
            val mat: Mat? = try {
                val bytes = ctx.assets.open(path).use { it.readBytes() }
                val bmp = BitmapFactory.decodeByteArray(bytes, 0, bytes.size) ?: continue
                val rgba = Mat()
                Utils.bitmapToMat(bmp, rgba)
                val gray = Mat()
                Imgproc.cvtColor(rgba, gray, Imgproc.COLOR_RGBA2GRAY)
                gray
            } catch (e: Exception) {
                null
            }
            if (mat != null && !mat.empty()) out.add(label to mat)
        }
        cache = out
        return out
    }

    /** 用白色牌面的连通宽度估算模板缩放倍率。 */
    fun estimateScale(gray: Mat, ctx: Context): Double {
        val tpls = templates(ctx)
        if (tpls.isEmpty()) return 1.35
        val hRoi = gray.rows()
        val binary = Mat()
        Imgproc.threshold(gray, binary, 200.0, 255.0, Imgproc.THRESH_BINARY)
        val labels = Mat()
        val stats = Mat()
        val centroids = Mat()
        val n = Imgproc.connectedComponentsWithStats(binary, labels, stats, centroids, 8, CvType.CV_32S)
        val widths = ArrayList<Int>()
        val sd = IntArray(n * 5)
        stats.get(0, 0, sd)
        for (i in 1 until n) {
            val w = sd[i * 5 + 2]
            val h = sd[i * 5 + 3]
            if (h < hRoi * 0.5 || w < h * 0.4 || w > h * 0.95) continue
            widths.add(w)
        }
        if (widths.isEmpty()) return 1.35
        widths.sort()
        val med = widths[widths.size / 2]
        val baseW = tpls.minOf { it.second.cols() }
        return med.toDouble() / baseW.toDouble()
    }

    /**
     * 多尺度模板匹配找手牌。
     * 返回 (labels, hits)。
     */
    fun findHandTiles(
        gray: Mat,
        ctx: Context,
        expected: Int = 14,
        minScore: Double = 0.5,
        scales: List<Double>? = null
    ): Pair<List<String>, List<Hit>> {
        if (gray.empty()) return emptyList<String>() to emptyList()
        val tpls = templates(ctx)
        val hRoi = gray.rows()
        val wRoi = gray.cols()
        val scaleSet = ArrayList<Double>()
        val cand = scales ?: listOf(estimateScale(gray, ctx), 0.75, 0.9, 1.0)
        for (s in cand) {
            if (s > 0.3 && s < 2.0 && scaleSet.none { abs(it - s) < 1e-4 }) scaleSet.add(s)
        }

        class Cand(val score: Double, val label: String, val x: Int, val y: Int, val w: Int, val h: Int)

        val cands = ArrayList<Cand>()
        for (scale in scaleSet) {
            for ((label, tpl) in tpls) {
                val tw = maxOf(8, Math.round(tpl.cols() * scale).toInt())
                val th = maxOf(8, Math.round(tpl.rows() * scale).toInt())
                if (tw > wRoi || th > hRoi) continue
                val t = Mat()
                Imgproc.resize(tpl, t, Size(tw.toDouble(), th.toDouble()), 0.0, 0.0, Imgproc.INTER_AREA)
                val res = Mat()
                Imgproc.matchTemplate(gray, t, res, Imgproc.TM_CCOEFF_NORMED)
                val rows = res.rows()
                val cols = res.cols()
                val data = FloatArray(rows * cols)
                res.get(0, 0, data)
                for (y in 0 until rows) {
                    for (x in 0 until cols) {
                        val sc = data[y * cols + x].toDouble()
                        if (sc >= minScore) cands.add(Cand(sc, label, x, y, tw, th))
                    }
                }
                t.release(); res.release()
            }
        }
        cands.sortByDescending { it.score }
        val hits = ArrayList<Hit>()
        for (c in cands) {
            val cx = c.x + c.w / 2.0
            val cy = c.y + c.h / 2.0
            var inner = false
            for (h in hits) {
                val bx = h.box[0]; val by = h.box[1]; val bw = h.box[2]; val bh = h.box[3]
                if (bw >= c.w * 1.25 && bh >= c.h * 1.25 && c.score < h.score * 0.9) {
                    if (bx <= c.x && by <= c.y && bx + bw >= c.x + c.w && by + bh >= c.y + c.h) {
                        inner = true; break
                    }
                }
            }
            if (inner) continue
            if (hits.any {
                    abs(cx - (it.box[0] + it.box[2] / 2.0)) < c.w * 0.5 &&
                        abs(cy - (it.box[1] + it.box[3] / 2.0)) < c.h * 0.5
                }) continue
            hits.add(Hit(c.label, c.score, intArrayOf(c.x, c.y, c.w, c.h)))
            if (hits.size >= expected) break
        }
        hits.sortBy { it.box[0] }
        return hits.map { it.label } to hits
    }

    fun bitmapToGray(bmp: android.graphics.Bitmap): Mat {
        val rgba = Mat()
        Utils.bitmapToMat(bmp, rgba)
        val gray = Mat()
        Imgproc.cvtColor(rgba, gray, Imgproc.COLOR_RGBA2GRAY)
        rgba.release()
        return gray
    }

    /** 识别暗杠/加杠的牌背需要颜色信息：单独转一份 HSV（BGR 顺序再切 HSV）。 */
    fun bitmapToHsv(bmp: android.graphics.Bitmap): Mat {
        val rgba = Mat()
        Utils.bitmapToMat(bmp, rgba)
        val rgb = Mat()
        Imgproc.cvtColor(rgba, rgb, Imgproc.COLOR_RGBA2RGB)
        val hsv = Mat()
        Imgproc.cvtColor(rgb, hsv, Imgproc.COLOR_RGB2HSV)
        rgba.release()
        rgb.release()
        return hsv
    }

    @Suppress("unused")
    private fun unusedImportsKeeper() {
        Imgcodecs.IMREAD_GRAYSCALE
    }
}

package com.mahjongsoul.helper

import android.content.Context
import org.opencv.core.Core
import org.opencv.core.CvType
import org.opencv.core.Mat
import org.opencv.core.MatOfInt
import org.opencv.core.MatOfPoint
import org.opencv.core.MatOfPoint2f
import org.opencv.core.Point
import org.opencv.core.Rect
import org.opencv.core.Size
import org.opencv.imgproc.Imgproc
import kotlin.math.abs

/**
 * 自家副露识别（移植自桌面版 meld_advisor.py）：
 *  右下副露区找白牌块 → 白面四边形透视拉正成 67x108 → 墨迹 bbox 归一化 →
 *  与 37 张模板墨迹做相关 → 相邻合组 → 校验碰/杠/吃 → 记录横置牌下标。
 */
object MeldVision {
    private const val W = 67
    private const val H = 108
    private const val N = 48

    data class Group(
        val kind: String,
        val tiles: List<String>,
        val sideways: Int,
        val boxes: List<IntArray>,
        /** 杠（明杠/暗杠/加杠）：按碰输出 3 张同牌，但带此标记，UI 显示“杠”。 */
        val kan: Boolean = false
    )

    private var tplCache: List<Pair<String, FloatArray>>? = null

    private fun tpls(ctx: Context): List<Pair<String, FloatArray>> {
        tplCache?.let { return it }
        val out = ArrayList<Pair<String, FloatArray>>()
        for ((label, gray) in TileVision.templates(ctx)) {
            val crops = listOf(
                intArrayOf(3, 8, 65, 102),
                intArrayOf(2, 6, 66, 100)
            )
            for (c in crops) {
                val x1 = c[0]; val y1 = c[1]; val x2 = c[2]; val y2 = c[3]
                if (x2 > gray.cols() || y2 > gray.rows()) continue
                val sub = Mat(gray, Rect(x1, y1, x2 - x1, y2 - y1))
                val n = inkNorm(sub)
                if (n != null) out.add(label to n)
                sub.release()
            }
        }
        tplCache = out
        return out
    }

    /** 墨迹 bbox 缩放到 48x48 并做 (x-mean)/std 归一化。 */
    private fun inkNorm(gray: Mat): FloatArray? {
        val rows = gray.rows()
        val cols = gray.cols()
        if (rows <= 0 || cols <= 0 || gray.type() != CvType.CV_8UC1) return null
        val data = ByteArray(rows * cols)
        gray.get(0, 0, data)
        var minX = cols; var maxX = -1; var minY = rows; var maxY = -1
        for (y in 0 until rows) {
            for (x in 0 until cols) {
                if ((data[y * cols + x].toInt() and 0xFF) < 150) {
                    if (x < minX) minX = x
                    if (x > maxX) maxX = x
                    if (y < minY) minY = y
                    if (y > maxY) maxY = y
                }
            }
        }
        if (maxX < 0) return null
        if ((maxX - minX + 1) * (maxY - minY + 1) < 8) return null
        val sub = Mat(maxY - minY + 1, maxX - minX + 1, CvType.CV_32FC1)
        val buf = FloatArray((maxY - minY + 1) * (maxX - minX + 1))
        for (y in minY..maxY) {
            for (x in minX..maxX) {
                buf[(y - minY) * (maxX - minX + 1) + (x - minX)] =
                    if ((data[y * cols + x].toInt() and 0xFF) < 150) 255f else 0f
            }
        }
        sub.put(0, 0, buf)
        val small = Mat()
        Imgproc.resize(sub, small, Size(N.toDouble(), N.toDouble()), 0.0, 0.0, Imgproc.INTER_AREA)
        val sv = FloatArray(N * N)
        small.get(0, 0, sv)
        var mean = 0.0
        for (v in sv) mean += v
        mean /= sv.size
        var sq = 0.0
        for (v in sv) sq += (v - mean) * (v - mean)
        val std = Math.sqrt(sq / sv.size) + 1e-6
        for (i in sv.indices) sv[i] = ((sv[i] - mean) / std).toFloat()
        sub.release(); small.release()
        return sv
    }

    private fun orderQuad(pts: Array<Point>): Array<Point> {
        var iMinS = 0; var iMaxD = 0; var iMaxS = 0; var iMinD = 0
        var minS = Double.MAX_VALUE; var maxD = -Double.MAX_VALUE
        var maxS = -Double.MAX_VALUE; var minD = Double.MAX_VALUE
        for (i in pts.indices) {
            val s = pts[i].x + pts[i].y
            val d = pts[i].x - pts[i].y
            if (s < minS) { minS = s; iMinS = i }
            if (s > maxS) { maxS = s; iMaxS = i }
            if (d > maxD) { maxD = d; iMaxD = i }
            if (d < minD) { minD = d; iMinD = i }
        }
        return arrayOf(pts[iMinS], pts[iMaxD], pts[iMaxS], pts[iMinD])
    }

    private fun whiteQuad(gray: Mat, thr: Double = 185.0): Mat? {
        val mask = Mat()
        Imgproc.threshold(gray, mask, thr, 255.0, Imgproc.THRESH_BINARY)
        val contours = ArrayList<MatOfPoint>()
        Imgproc.findContours(mask, contours, Mat(), Imgproc.RETR_EXTERNAL, Imgproc.CHAIN_APPROX_SIMPLE)
        if (contours.isEmpty()) return null
        val c = contours.maxByOrNull { Imgproc.contourArea(it) } ?: return null
        if (Imgproc.contourArea(c) < 120.0) return null
        val hull = MatOfInt()
        Imgproc.convexHull(c, hull)
        val hullIdx = hull.toArray()
        val cpts = c.toArray()
        if (hullIdx.isEmpty()) return null
        val hullPts = Array(hullIdx.size) { cpts[hullIdx[it]] }
        val hull2f = MatOfPoint2f(*hullPts)
        val peri = Imgproc.arcLength(hull2f, true)
        val ap = MatOfPoint2f()
        Imgproc.approxPolyDP(hull2f, ap, 0.035 * peri, true)
        val quad: Array<Point> = if (ap.total() == 4L) {
            ap.toArray()
        } else {
            val rr = Imgproc.minAreaRect(hull2f)
            val m = Mat(4, 1, CvType.CV_32FC2)
            Imgproc.boxPoints(rr, m)
            val f = FloatArray(8)
            m.get(0, 0, f)
            Array(4) { Point(f[it * 2].toDouble(), f[it * 2 + 1].toDouble()) }
        }
        val ordered = orderQuad(quad)
        val out = Mat(4, 2, CvType.CV_32F)
        out.put(0, 0, floatArrayOf(
            ordered[0].x.toFloat(), ordered[0].y.toFloat(),
            ordered[1].x.toFloat(), ordered[1].y.toFloat(),
            ordered[2].x.toFloat(), ordered[2].y.toFloat(),
            ordered[3].x.toFloat(), ordered[3].y.toFloat()
        ))
        mask.release()
        return out
    }

    private fun warpFace(gray: Mat, quad: Mat): Mat {
        val dst = Mat(4, 2, CvType.CV_32F)
        dst.put(0, 0, floatArrayOf(0f, 0f, (W - 1).toFloat(), 0f, (W - 1).toFloat(), (H - 1).toFloat(), 0f, (H - 1).toFloat()))
        val m = Imgproc.getPerspectiveTransform(quad, dst)
        val out = Mat()
        Imgproc.warpPerspective(gray, out, m, Size(W.toDouble(), H.toDouble()))
        return out
    }

    private fun rotate90(src: Mat, cw: Boolean): Mat {
        val out = Mat()
        Core.rotate(src, out, if (cw) Core.ROTATE_90_CLOCKWISE else Core.ROTATE_90_COUNTERCLOCKWISE)
        return out
    }

    /** 识别一块副露牌，返回 (label, score)。crop 为灰度图。 */
    fun classify(grayCrop: Mat, ctx: Context): Pair<String, Double> {
        if (grayCrop.empty()) return "?" to 0.0
        val h0 = grayCrop.rows()
        val w0 = grayCrop.cols()
        val bases: List<Mat> = if (w0 > h0 * 1.12) {
            listOf(rotate90(grayCrop, true), rotate90(grayCrop, false))
        } else listOf(grayCrop)
        val tpls = tpls(ctx)
        var bestScore = -1.0
        var bestLabel = "?"
        for (base in bases) {
            val quad = whiteQuad(base) ?: continue
            val wimg = warpFace(base, quad)
            var cur = wimg
            for (k in 0..3) {
                if (k > 0) cur = rotate90(cur, true)
                val n = inkNorm(cur) ?: continue
                for ((label, tn) in tpls) {
                    var s = 0.0
                    for (i in n.indices) s += n[i] * tn[i]
                    s /= n.size
                    if (s > bestScore) { bestScore = s; bestLabel = label }
                }
            }
        }
        return bestLabel to bestScore
    }

    /** 找右下副露区的白色牌块，返回 (x,y,w,h) 相对整窗。 */
    private fun whiteBlocks(grayFull: Mat): List<IntArray> {
        val h = grayFull.rows()
        val w = grayFull.cols()
        val x1 = (w * 0.66).toInt()
        val y1 = (h * 0.58).toInt()
        val roi = Mat(grayFull, Rect(x1, y1, w - x1, h - y1))
        val mask = Mat()
        Imgproc.threshold(roi, mask, 180.0, 255.0, Imgproc.THRESH_BINARY)
        val contours = ArrayList<MatOfPoint>()
        Imgproc.findContours(mask, contours, Mat(), Imgproc.RETR_EXTERNAL, Imgproc.CHAIN_APPROX_SIMPLE)
        val out = ArrayList<IntArray>()
        for (c in contours) {
            val r = Imgproc.boundingRect(c)
            if (r.width < 22 || r.height < 22) continue
            if (Imgproc.contourArea(c) < 350.0) continue
            if (maxOf(r.width, r.height) > 220) continue
            out.add(intArrayOf(r.x + x1, r.y + y1, r.width, r.height))
        }
        return out
    }

    private fun adjacent(a: IntArray, b: IntArray): Boolean {
        val mw = maxOf(a[2], b[2]).toDouble()
        val mh = maxOf(a[3], b[3]).toDouble()
        val acx = a[0] + a[2] / 2.0
        val acy = a[1] + a[3] / 2.0
        val bcx = b[0] + b[2] / 2.0
        val bcy = b[1] + b[3] / 2.0
        val dx = abs(acx - bcx)
        val dy = abs(acy - bcy)
        return (dy < mh * 0.60 && dx < mw * 1.30) || (dx < mw * 0.60 && dy < mh * 1.30)
    }

    /**
     * 牌背块（暗杠/加杠里背面朝上的那张，没有牌面文字）。
     * 雀魂牌背是带纹样的有色面（绿/蓝），用高饱和 + 尺寸接近牌面来筛。
     */
    private fun backBlocks(hsvFull: Mat): List<IntArray> {
        val h = hsvFull.rows()
        val w = hsvFull.cols()
        val x1 = (w * 0.66).toInt()
        val y1 = (h * 0.58).toInt()
        val roi = Mat(hsvFull, Rect(x1, y1, w - x1, h - y1))
        val lo = org.opencv.core.Scalar(0.0, 70.0, 45.0)
        val hi = org.opencv.core.Scalar(179.0, 255.0, 245.0)
        val mask = Mat()
        Core.inRange(roi, lo, hi, mask)
        val k = Imgproc.getStructuringElement(Imgproc.MORPH_RECT, Size(3.0, 3.0))
        Imgproc.morphologyEx(mask, mask, Imgproc.MORPH_CLOSE, k)
        val labels = Mat()
        val stats = Mat()
        val centroids = Mat()
        val n = Imgproc.connectedComponentsWithStats(mask, labels, stats, centroids, 8, CvType.CV_32S)
        val out = ArrayList<IntArray>()
        for (i in 1 until n) {
            val x = stats.get(i, 0)[0].toInt()
            val y = stats.get(i, 1)[0].toInt()
            val bw = stats.get(i, 2)[0].toInt()
            val bh = stats.get(i, 3)[0].toInt()
            val area = stats.get(i, 4)[0].toInt()
            if (area < 150) continue
            out.add(intArrayOf(x + x1, y + y1, bw, bh))
        }
        return out
    }

    private fun nearFace(back: IntArray, faces: List<IntArray>, refW: Double, refH: Double): Boolean {
        val bcx = back[0] + back[2] / 2.0
        val bcy = back[1] + back[3] / 2.0
        for (f in faces) {
            val fcx = f[0] + f[2] / 2.0
            val fcy = f[1] + f[3] / 2.0
            if (abs(bcx - fcx) < refW * 1.7 && abs(bcy - fcy) < refH * 0.8) return true
        }
        return false
    }

    private fun normLabel(lb: String): String =
        if (lb.endsWith("r") && lb.length == 3) lb.substring(0, 2) else lb

    private fun validGroup(labels: List<String>): String? {
        val nrm = labels.map { normLabel(it) }
        if (nrm.toSet().size == 1 && nrm.size in 3..4) return if (nrm.size == 4) "杠" else "碰"
        if (nrm.size != 3) return null
        if (nrm.map { it.last() }.toSet().size != 1) return null
        if (nrm[0].last() == 'z') return null
        val nums = nrm.map { it[0].digitToIntOrNull() ?: return null }.sorted()
        if (nums.toSet().size != 3) return null
        if (nums[1] == nums[0] + 1 && nums[2] == nums[1] + 1) return "吃"
        return null
    }

    /** 识别自家副露。handRect = (x1,y1,x2,y2) 为手牌区，可从副露候选里排除。 */
    fun recognizeMelds(grayFull: Mat, ctx: Context, handRect: IntArray?, minScore: Double = 0.45,
                       hsvFull: Mat? = null): List<Group> {
        if (grayFull.empty()) return emptyList()
        val candidates = ArrayList<IntArray>()
        for (b in whiteBlocks(grayFull)) {
            if (handRect != null) {
                val cx = b[0] + b[2] / 2.0
                val cy = b[1] + b[3] / 2.0
                if (cx >= handRect[0] && cx <= handRect[2] && cy >= handRect[1] && cy <= handRect[3]) continue
            }
            candidates.add(b)
        }
        if (candidates.isEmpty()) return emptyList()
        // 去重叠
        candidates.sortByDescending { it[2] * it[3] }
        val kept = ArrayList<IntArray>()
        for (b in candidates) {
            val cx = b[0] + b[2] / 2.0
            val cy = b[1] + b[3] / 2.0
            val dup = kept.any {
                val ox = it[0] + it[2] / 2.0
                val oy = it[1] + it[3] / 2.0
                abs(cx - ox) < minOf(b[2], it[2]) * 0.6 && abs(cy - oy) < minOf(b[3], it[3]) * 0.6
            }
            if (!dup) kept.add(b)
        }
        data class Hit(val label: String?, val score: Double, val box: IntArray, val sideways: Boolean,
                       val back: Boolean = false)
        val hits = ArrayList<Hit>()
        for (b in kept) {
            val crop = Mat(grayFull, Rect(b[0], b[1], b[2], b[3]))
            val (label, score) = classify(crop, ctx)
            crop.release()
            if (score < minScore) continue
            hits.add(Hit(label, score, b, b[2] > b[3] * 1.12))
        }
        if (hits.isEmpty()) return emptyList()
        // 牌背占位块：只在已有牌面附近补，避免把桌布当牌背
        if (hsvFull != null && !hsvFull.empty()) {
            val sortedW = hits.map { it.box[2] }.sorted()
            val sortedH = hits.map { it.box[3] }.sorted()
            val refW = sortedW[sortedW.size / 2].toDouble()
            val refH = sortedH[sortedH.size / 2].toDouble()
            val faces = hits.map { it.box }
            for (bb in backBlocks(hsvFull)) {
                if (bb[2] < 0.45 * refW || bb[2] > 1.5 * refW) continue
                if (bb[3] < 0.45 * refH || bb[3] > 1.5 * refH) continue
                if (!nearFace(bb, faces, refW, refH)) continue
                val cx = bb[0] + bb[2] / 2.0
                val cy = bb[1] + bb[3] / 2.0
                val dup = faces.any {
                    abs(cx - (it[0] + it[2] / 2.0)) < it[2] * 0.55 &&
                        abs(cy - (it[1] + it[3] / 2.0)) < it[3] * 0.55
                }
                if (dup) continue
                hits.add(Hit(null, 0.0, bb, bb[2] > bb[3] * 1.12, back = true))
            }
        }
        hits.sortWith(compareBy({ it.box[0] }, { it.box[1] }))
        val out = ArrayList<Group>()
        var i = 0
        while (i < hits.size) {
            var matched: Triple<List<Hit>, List<String>, String>? = null
            for (size in listOf(4, 3)) {
                if (i + size <= hits.size) {
                    val window = hits.subList(i, i + size)
                    val okAdj = (0 until size - 1).all { adjacent(window[it].box, window[it + 1].box) }
                    if (!okAdj) continue
                    val known = window.mapNotNull { it.label }
                    if (known.isEmpty()) continue
                    val padded = if (known.size < size) known + List(size - known.size) { known[0] } else known
                    val kind = validGroup(padded)
                    if (kind != null) { matched = Triple(window.toList(), known, kind); break }
                }
            }
            if (matched == null) { i++; continue }
            val (window, known, kind) = matched
            val isKan = kind == "杠" || window.any { it.back }
            var tiles = known.toMutableList()
            if (isKan && tiles.size < 3) tiles = (tiles + List(3 - tiles.size) { tiles[0] }).toMutableList()
            tiles = tiles.take(3).toMutableList()
            val side = window.indexOfFirst { it.sideways }
            var sideIdx = side
            if (sideIdx >= tiles.size) {
                val sidLabel = window.getOrNull(sideIdx)?.label
                sideIdx = tiles.indexOfFirst { sidLabel != null && normLabel(it) == normLabel(sidLabel) }
            }
            out.add(Group(if (isKan) "杠" else kind, tiles, sideIdx, window.map { it.box }, isKan))
            i += window.size
        }
        return out
    }
}

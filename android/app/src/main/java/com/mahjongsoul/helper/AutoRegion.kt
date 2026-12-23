package com.mahjongsoul.helper

import org.opencv.core.CvType
import org.opencv.core.Mat
import org.opencv.imgproc.Imgproc

/** 整屏自动定位手牌行（移植自桌面版 auto_region.py）。 */
object AutoRegion {
    /** 在整屏灰度图里找手牌行，返回 [x1,y1,x2,y2] 或 null。 */
    fun findTileRow(gray: Mat): IntArray? {
        if (gray.empty()) return null
        val h = gray.rows()
        val w = gray.cols()
        val binary = Mat()
        Imgproc.threshold(gray, binary, 185.0, 255.0, Imgproc.THRESH_BINARY)
        val kernel = Imgproc.getStructuringElement(Imgproc.MORPH_RECT, org.opencv.core.Size(3.0, 3.0))
        Imgproc.morphologyEx(binary, binary, Imgproc.MORPH_CLOSE, kernel, org.opencv.core.Point(-1.0, -1.0), 2)
        val labels = Mat()
        val stats = Mat()
        val centroids = Mat()
        val n = Imgproc.connectedComponentsWithStats(binary, labels, stats, centroids, 8, CvType.CV_32S)
        val sd = IntArray(n * 5)
        stats.get(0, 0, sd)
        val boxes = ArrayList<IntArray>()
        for (i in 1 until n) {
            val x = sd[i * 5]; val y = sd[i * 5 + 1]; val bw = sd[i * 5 + 2]; val bh = sd[i * 5 + 3]; val area = sd[i * 5 + 4]
            if (bw <= 0 || bh <= 0) continue
            val aspect = bw.toDouble() / bh
            if (!(aspect > 0.30 && aspect < 12.0)) continue
            if (bh < h * 0.08 || bh > h * 0.26) continue
            if (area < h.toLong() * h.toLong() * 0.0012) continue
            boxes.add(intArrayOf(x, y, bw, bh))
        }
        if (boxes.isEmpty()) return null
        boxes.sortWith(compareBy({ it[1] + it[3] / 2.0 }, { it[0] }))
        val rows = ArrayList<MutableList<IntArray>>()
        for (b in boxes) {
            val cy = b[1] + b[3] / 2.0
            var placed = false
            for (row in rows) {
                val ry = row.sumOf { it[1] + it[3] / 2.0 } / row.size
                if (Math.abs(cy - ry) < h * 0.035) { row.add(b); placed = true; break }
            }
            if (!placed) rows.add(mutableListOf(b))
        }
        val bottomRows = rows.filter { r -> r.any { it[1] + it[3] / 2.0 > h * 0.55 } }.ifEmpty { rows }
        val best = bottomRows.maxWithOrNull(compareBy<MutableList<IntArray>>(
            { r -> r.sumOf { it[1] + it[3] / 2.0 } / r.size / h.toDouble() },
            { r -> r.sumOf { it[2] } },
            { r -> r.size }
        )) ?: return null
        val x1 = best.minOf { it[0] }
        val y1 = best.minOf { it[1] }
        val x2 = best.maxOf { it[0] + it[2] }
        val y2 = best.maxOf { it[1] + it[3] }
        val padX = ((x2 - x1) * 0.02).toInt()
        val padY = ((y2 - y1) * 0.35).toInt()
        return intArrayOf(
            maxOf(0, x1 - padX), maxOf(0, y1 - padY),
            minOf(w, x2 + padX), minOf(h, y2 + padY)
        )
    }

}




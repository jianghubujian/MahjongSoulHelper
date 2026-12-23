package com.mahjongsoul.helper

import android.content.Context
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.Rect
import android.media.Image
import android.media.ImageReader
import android.media.projection.MediaProjection
import android.util.DisplayMetrics
import android.view.WindowManager

/** 从 MediaProjection 的 Image 转成灰度 OpenCV Mat 并识别。 */
object ScreenRecognizer {

    data class Snapshot(
        val handLabels: List<String>,
        val handRect: IntArray?,
        val meldGroups: List<MeldVision.Group>,
        val handCount: Int,
        val note: String
    )

    /** 把 Image（RGBA_8888）转成位图；宽高以 Image 自身为准（旋转/分辨率变化时不依赖启动时的屏幕尺寸）。 */
    fun imageToBitmap(image: Image): Bitmap? {
        val planes = image.planes
        if (planes.isEmpty()) return null
        val width = image.width
        val height = image.height
        val plane = planes[0]
        val buffer = plane.buffer
        val pixelStride = plane.pixelStride
        val rowStride = plane.rowStride
        val rowPadding = rowStride - pixelStride * width
        val bmpWidth = width + rowPadding / pixelStride
        val raw = Bitmap.createBitmap(bmpWidth, height, Bitmap.Config.ARGB_8888)
        buffer.rewind()
        raw.copyPixelsFromBuffer(buffer)
        val out = if (bmpWidth == width) raw else Bitmap.createBitmap(raw, 0, 0, width, height)
        if (out !== raw) raw.recycle()
        return out
    }

    /**
     * 识别一帧屏幕。
     * @param bitmap 整屏截图（横屏或竖屏都行）
     */
    fun analyzeBitmap(bitmap: Bitmap, ctx: Context): Snapshot {
        val gray = TileVision.bitmapToGray(bitmap)
        val rect = AutoRegion.findTileRow(gray)
        if (rect == null) {
            gray.release()
            return Snapshot(emptyList(), null, emptyList(), 0, "画面里暂未识别到手牌（等待发牌/对局中）")
        }
        val x1 = rect[0]; val y1 = rect[1]
        val w = rect[2] - x1; val h = rect[3] - y1
        val roi = org.opencv.core.Mat(gray, org.opencv.core.Rect(x1, y1, w, h))
        val (labels, _) = TileVision.findHandTiles(roi, ctx, expected = 14, minScore = 0.5)
        roi.release()
        val melds = try {
            val hsv = TileVision.bitmapToHsv(bitmap)
            try {
                MeldVision.recognizeMelds(gray, ctx, rect, hsvFull = hsv)
            } finally {
                hsv.release()
            }
        } catch (e: Throwable) {
            emptyList()
        }
        gray.release()
        val note = "识别到手牌 ${labels.size} 张" + if (melds.isNotEmpty()) " · 副露 ${melds.size} 组" else ""
        return Snapshot(labels, rect, melds, labels.size, note)
    }

    /** 把屏幕坐标裁出来的区域画成 bitmap（用于调试/展示）。 */
    @Suppress("unused")
    fun cropRect(src: Bitmap, r: Rect): Bitmap = Bitmap.createBitmap(src, r.left, r.top, r.width(), r.height())

    @Suppress("unused")
    fun drawOverlay(canvas: Canvas) {
        val p = Paint()
        p.color = Color.TRANSPARENT
        canvas.drawRect(0f, 0f, 0f, 0f, p)
    }

    @Suppress("unused")
    fun lastDisplayMetrics(ctx: Context): DisplayMetrics {
        val wm = ctx.getSystemService(Context.WINDOW_SERVICE) as WindowManager
        val dm = DisplayMetrics()
        @Suppress("DEPRECATION")
        wm.defaultDisplay.getRealMetrics(dm)
        return dm
    }
}

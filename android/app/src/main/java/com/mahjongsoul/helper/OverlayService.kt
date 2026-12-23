package com.mahjongsoul.helper

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.graphics.Bitmap
import android.graphics.PixelFormat
import android.hardware.display.DisplayManager
import android.media.ImageReader
import android.media.projection.MediaProjection
import android.media.projection.MediaProjectionManager
import android.os.Build
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import android.util.DisplayMetrics
import android.view.Gravity
import android.view.LayoutInflater
import android.view.MotionEvent
import android.view.View
import android.view.WindowManager
import android.widget.Button
import android.widget.TextView
import android.widget.Toast
import java.util.concurrent.Executors
import java.util.concurrent.atomic.AtomicBoolean

/**
 * 前台服务：持有 MediaProjection 截屏 + 在游戏上方显示一个可拖动的复盘侧栏。
 * 只在“打出一张牌后”给结论（复盘口径），不做实时报牌。
 */
class OverlayService : Service() {

    companion object {
        const val ACTION_START = "com.mahjongsoul.helper.START"
        const val ACTION_STOP = "com.mahjongsoul.helper.STOP"
        const val EXTRA_RESULT_CODE = "resultCode"
        const val EXTRA_RESULT_DATA = "resultData"
        private const val CHANNEL_ID = "mahjong_helper"
        private const val NOTIF_ID = 1001
        private const val POLL_MS = 1300L
    }

    private var projection: MediaProjection? = null
    private var imageReader: ImageReader? = null
    private val worker = Executors.newSingleThreadExecutor()
    private val main = Handler(Looper.getMainLooper())
    private val running = AtomicBoolean(false)
    private val busy = AtomicBoolean(false)

    private var overlayView: View? = null
    private lateinit var wm: WindowManager
    private var panelParams: WindowManager.LayoutParams? = null

    private var tvTiles: TextView? = null
    private var tvVerdict: TextView? = null
    private var tvOptions: TextView? = null

    // 识别状态（只在 worker 线程访问）
    private var lastN = 0
    private var lastHand14: List<String>? = null
    private var lastConcealed: List<String> = emptyList()
    private var lastMelds: List<MeldVision.Group> = emptyList()
    private var prevMeldSig: List<List<String>> = emptyList()
    private var screenW = 0
    private var screenH = 0
    private val records = ArrayList<String>()
    private val prefs by lazy { getSharedPreferences("records", MODE_PRIVATE) }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onCreate() {
        super.onCreate()
        wm = getSystemService(Context.WINDOW_SERVICE) as WindowManager
        createChannel()
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        when (intent?.action) {
            ACTION_STOP -> {
                stopSelf()
                return START_NOT_STICKY
            }
            ACTION_START -> {
                val code = intent.getIntExtra(EXTRA_RESULT_CODE, 0)
                @Suppress("DEPRECATION")
                val data = intent.getParcelableExtra<Intent>(EXTRA_RESULT_DATA)
                startForegroundCompat()
                if (data != null) startProjection(code, data)
            }
        }
        return START_NOT_STICKY
    }

    private fun startForegroundCompat() {
        val notif = buildNotification()
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            startForeground(NOTIF_ID, notif, ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PROJECTION)
        } else {
            startForeground(NOTIF_ID, notif)
        }
    }

    private fun createChannel() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            val ch = NotificationChannel(
                CHANNEL_ID, "打牌检讨", NotificationManager.IMPORTANCE_LOW
            ).apply { description = "仅在复盘时运行" }
            getSystemService(NotificationManager::class.java).createNotificationChannel(ch)
        }
    }

    private fun buildNotification(): Notification {
        val builder = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            Notification.Builder(this, CHANNEL_ID)
        } else {
            @Suppress("DEPRECATION")
            Notification.Builder(this)
        }
        return builder
            .setContentTitle("雀魂检讨助手")
            .setContentText("正在复盘识别（仅供学习牌理）")
            .setSmallIcon(android.R.drawable.ic_menu_view)
            .setOngoing(true)
            .build()
    }

    private fun startProjection(resultCode: Int, data: Intent) {
        if (running.get()) return
        val mpm = getSystemService(MediaProjectionManager::class.java)
        val mp = mpm.getMediaProjection(resultCode, data) ?: return
        projection = mp
        val dm = DisplayMetrics()
        @Suppress("DEPRECATION")
        wm.defaultDisplay.getRealMetrics(dm)
        screenW = dm.widthPixels
        screenH = dm.heightPixels

        val reader = ImageReader.newInstance(screenW, screenH, PixelFormat.RGBA_8888, 3)
        imageReader = reader
        mp.registerCallback(object : MediaProjection.Callback() {
            override fun onStop() {
                cleanupCapture()
            }
        }, main)
        mp.createVirtualDisplay(
            "mahjong-helper", screenW, screenH, dm.densityDpi,
            DisplayManager.VIRTUAL_DISPLAY_FLAG_AUTO_MIRROR,
            reader.surface, null, main
        )
        running.set(true)
        showOverlay()
        main.post(schedulePoll())
    }

    private fun schedulePoll(): Runnable = object : Runnable {
        override fun run() {
            if (!running.get()) return
            pollOnce()
            main.postDelayed(this, POLL_MS)
        }
    }

    private fun pollOnce() {
        val reader = imageReader ?: return
        if (!busy.compareAndSet(false, true)) return
        val image = try {
            reader.acquireLatestImage()
        } catch (e: Exception) {
            busy.set(false); return
        }
        if (image == null) { busy.set(false); return }
        worker.execute {
            try {
                val bmp = ScreenRecognizer.imageToBitmap(image)
                if (bmp != null) {
                    val snap = ScreenRecognizer.analyzeBitmap(bmp, this)
                    bmp.recycle()
                    processSnapshot(snap)
                }
            } catch (e: Throwable) {
                main.post { tvTiles?.text = "识别出错: ${e.message}" }
            } finally {
                try { image.close() } catch (e: Exception) {}
                busy.set(false)
            }
        }
    }

    /** 识别状态机：与桌面版 GUI 的 _poll 保持一致。 */
    private fun processSnapshot(snap: ScreenRecognizer.Snapshot) {
        val labels = snap.handLabels
        val n = snap.handCount
        if (snap.meldGroups.isNotEmpty()) lastMelds = snap.meldGroups
        else if (n >= 13) lastMelds = emptyList()

        // 副露变化评估
        val sig = lastMelds.map { it.tiles }
        if (sig != prevMeldSig) {
            if (lastMelds.isNotEmpty() && sig.size > prevMeldSig.size) {
                val newMeld = lastMelds.last()
                evaluateNewMeld(newMeld, prevMeldSig)
            }
            prevMeldSig = sig
        }

        // 打出一张牌检测
        val expectedBefore = 13 - lastMelds.size * 3
        if (lastN == expectedBefore + 1 && n == expectedBefore && lastHand14 != null) {
            val missing = missingTile(lastHand14!!, labels)
            if (missing != null) {
                evaluateDiscard(missing, lastHand14!!)
            }
        }
        if (n == expectedBefore + 1) lastHand14 = labels
        if (n == expectedBefore) lastConcealed = labels
        lastN = n
        main.post {
            tvTiles?.text = if (labels.isNotEmpty()) {
                snap.note + "\n" + labels.joinToString(" ") { display(it) }
            } else {
                snap.note
            }
        }
    }

    private fun missingTile(prev: List<String>, now: List<String>): String? {
        val pc = prev.groupingBy { it }.eachCount().toMutableMap()
        for (t in now) {
            val v = pc[t] ?: 0
            if (v > 0) pc[t] = v - 1
        }
        val diff = pc.flatMap { (k, v) -> List(v) { k } }
        return if (diff.size == 1) diff[0] else null
    }

    private fun evaluateDiscard(tile: String, hand14: List<String>) {
        val norm = Shanten.normLabel(tile)
        val idx = Shanten.LABEL_TO_INDEX[norm] ?: return
        val melds = lastMelds.map { it.tiles }
        val res = try {
            Analyzer.analyze(hand14, melds)
        } catch (e: Exception) {
            null
        }
        if (res !is Analyzer.Result14) return
        val chosen = res.options.firstOrNull { it.discard == idx } ?: return
        val verdict = Analyzer.verdictFor(res, idx)
        val best = res.options.first()
        val lines = ArrayList<String>()
        lines.add("你打了 ${display(chosen.label)} · 第 ${res.options.indexOf(chosen) + 1}/${res.options.size} 选择")
        lines.add("最优：${res.options.filter { it.isBest }.joinToString(" / ") { display(it.label) }} → ${best.shanten} 向听，进张 ${best.ukeire}")
        if (chosen.isTenpai) lines.add("听：" + chosen.waitsLabels.joinToString(" ") { display(it) })
        if (!chosen.isBest) {
            lines.add("与最优相比：向听 ${chosen.shanten - best.shanten}，进张 ${chosen.ukeire - best.ukeire}")
        }
        val optText = res.options.take(12).joinToString("\n") { o ->
            val mark = if (o.isBest) "★" else if (o.isWorst) "▲" else " "
            "$mark ${display(o.label)}  ${o.shanten}向听 ${o.ukeire}张"
        }
        main.post {
            tvVerdict?.text = verdict
            tvOptions?.text = lines.joinToString("\n") + "\n\n" + optText
        }
        saveRecord(mapOf(
            "discard" to chosen.label,
            "verdict" to verdict,
            "shanten" to chosen.shanten,
            "ukeire" to chosen.ukeire
        ))
    }

    private fun evaluateNewMeld(newMeld: MeldVision.Group, prevMelds: List<List<String>>) {
        if (lastConcealed.size != 13 - prevMelds.size * 3) return
        val called = newMeld.tiles.getOrElse(newMeld.sideways) { newMeld.tiles[0] }
        val r = try {
            CallAdvisor.evaluateCall(lastConcealed, prevMelds, newMeld.tiles, called)
        } catch (e: Exception) {
            null
        } ?: return
        main.post {
            tvVerdict?.text = r.verdict
            tvOptions?.text = "副露评估（${r.kind} ${display(r.called)}）\n" +
                "不鸣：${r.noCallShanten} 向听 / ${r.noCallUkeire} 进张\n" +
                "鸣牌：打 ${display(r.callBestDiscard)} → ${r.callShanten} 向听 / ${r.callUkeire} 进张"
        }
        saveRecord(mapOf(
            "discard" to "${r.kind} ${r.called}",
            "verdict" to r.verdict,
            "shanten" to r.callShanten,
            "ukeire" to r.callUkeire
        ))
    }

    private fun saveRecord(rec: Map<String, Any>) {
        val line = System.currentTimeMillis().toString() + "\t" +
            rec["discard"] + "\t" + rec["verdict"] + "\t" +
            rec["shanten"] + "\t" + rec["ukeire"]
        records.add(line)
        prefs.edit().putString("recent", records.takeLast(200).joinToString("\n")).apply()
    }

    private fun display(label: String): String {
        if (label.endsWith("r") && label.length == 3) return "赤" + label[0] + label[1]
        return when (label) {
            "E" -> "东"; "S" -> "南"; "W" -> "西"; "N" -> "北"
            "P" -> "白"; "F" -> "发"; "C" -> "中"
            else -> label
        }
    }

    // ---------------- 悬浮侧栏 ----------------
    private fun showOverlay() {
        if (overlayView != null) return
        val view = LayoutInflater.from(this).inflate(R.layout.overlay_panel, null)
        overlayView = view
        tvTiles = view.findViewById(R.id.ovTiles)
        tvVerdict = view.findViewById(R.id.ovVerdict)
        tvOptions = view.findViewById(R.id.ovOptions)
        view.findViewById<Button>(R.id.ovClose).setOnClickListener { stopSelf() }

        val params = WindowManager.LayoutParams(
            (280 * resources.displayMetrics.density).toInt(),
            WindowManager.LayoutParams.WRAP_CONTENT,
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O)
                WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY
            else @Suppress("DEPRECATION") WindowManager.LayoutParams.TYPE_PHONE,
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or
                WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL,
            PixelFormat.TRANSLUCENT
        ).apply {
            gravity = Gravity.TOP or Gravity.END
            x = 8
            y = 120
        }
        panelParams = params
        wm.addView(view, params)

        // 拖动
        var downX = 0f; var downY = 0f; var origX = 0; var origY = 0
        view.setOnTouchListener { v, e ->
            when (e.action) {
                MotionEvent.ACTION_DOWN -> {
                    downX = e.rawX; downY = e.rawY
                    origX = params.x; origY = params.y
                    false
                }
                MotionEvent.ACTION_MOVE -> {
                    params.x = origX + (downX - e.rawX).toInt()
                    params.y = origY + (e.rawY - downY).toInt()
                    wm.updateViewLayout(view, params)
                    true
                }
                else -> false
            }
        }
    }

    private fun removeOverlay() {
        overlayView?.let {
            try { wm.removeView(it) } catch (e: Exception) {}
        }
        overlayView = null
        tvTiles = null; tvVerdict = null; tvOptions = null
    }

    private fun cleanupCapture() {
        running.set(false)
        try { imageReader?.close() } catch (e: Exception) {}
        imageReader = null
        try { projection?.stop() } catch (e: Exception) {}
        projection = null
        removeOverlay()
        main.post { stopSelf() }
    }

    override fun onDestroy() {
        cleanupCapture()
        worker.shutdownNow()
        super.onDestroy()
    }
}

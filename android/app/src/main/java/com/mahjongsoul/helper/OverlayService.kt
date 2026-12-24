package com.mahjongsoul.helper

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.graphics.Color
import android.graphics.PixelFormat
import android.graphics.drawable.GradientDrawable
import android.hardware.display.DisplayManager
import android.media.ImageReader
import android.media.projection.MediaProjection
import android.media.projection.MediaProjectionManager
import android.os.Build
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import android.util.DisplayMetrics
import android.util.TypedValue
import android.view.Gravity
import android.view.LayoutInflater
import android.view.MotionEvent
import android.view.View
import android.view.ViewConfiguration
import android.view.WindowManager
import android.widget.Button
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import androidx.core.content.ContextCompat
import java.util.concurrent.Executors
import java.util.concurrent.atomic.AtomicBoolean

/**
 * 前台服务：MediaProjection 截屏 + 悬浮球 + 悬浮小窗。
 *
 * 交互：屏幕上有一个悬浮球，点一下展开一个小窗，窗里实时记录每一次
 * 切牌 / 吃 / 碰 / 杠的评价（最优、最差、向听、进张）。再点悬浮球收起。
 * 口径是“打完之后才判”，不做实时报牌。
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

    private data class Rec(
        val title: String,
        val verdict: String,
        val detail: String,
        val good: Boolean?  // true 好 / false 差 / null 中性
    )

    private var projection: MediaProjection? = null
    private var imageReader: ImageReader? = null
    private val worker = Executors.newSingleThreadExecutor()
    private val main = Handler(Looper.getMainLooper())
    private val running = AtomicBoolean(false)
    private val busy = AtomicBoolean(false)

    private lateinit var wm: WindowManager

    // 悬浮球
    private var ballView: View? = null
    private var ballParams: WindowManager.LayoutParams? = null

    // 悬浮小窗
    private var panelView: View? = null
    private var panelParams: WindowManager.LayoutParams? = null
    private var tvTiles: TextView? = null
    private var recordsBox: LinearLayout? = null
    private var recordsScroll: ScrollView? = null
    private var panelOpen = false

    // 识别状态（worker 线程访问）
    private var lastN = 0
    private var lastHand14: List<String>? = null
    private var lastConcealed: List<String> = emptyList()
    private var lastMelds: List<MeldVision.Group> = emptyList()
    private var prevMeldSig: List<List<String>> = emptyList()
    private var meldCandSig: List<List<String>> = emptyList()
    private var meldCandHits = 0
    private var roundNo = 1
    private val roundRecords = ArrayList<Rec>()
    private var screenW = 0
    private var screenH = 0
    private val records = ArrayList<Rec>()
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

    // ---------------------------------------------------------------- 截屏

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
        showBall()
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

    // ---------------------------------------------------------------- 识别状态机

    private fun processSnapshot(snap: ScreenRecognizer.Snapshot) {
        val labels = snap.handLabels
        val n = snap.handCount

        // 局末/结算画面：手牌区几乎认不出牌（n 很小）。这时必须把上局的副露清掉，
        // 否则下一局会拿上局的副露去算 expectedBefore = 13 - lastMelds.size * 3，越算越错。
        if (n <= 3) {
            finishRoundIfAny(snap)
            clearRoundState()
            main.post { tvTiles?.text = snap.note }
            return
        }

        // 新一局/残局防串局：
        //   暗手满 13/14 张 = 本局没有副露。结算画面、新一局开始时副露区还残留上一局的牌，
        //   这帧不采信识别结果；同时收尾上一局（记录另存并重置局号）。
        var meldGroups = snap.meldGroups
        var meldOk = true
        if (n >= 13) {
            meldOk = false
            meldGroups = emptyList()
            val newHand = lastMelds.isNotEmpty() || meldCandSig.isNotEmpty() ||
                (lastN in 1..12)
            if (newHand) {
                finishRoundIfAny(snap)
                lastMelds = emptyList()
                prevMeldSig = emptyList()
                meldCandSig = emptyList()
                meldCandHits = 0
            }
        } else {
            // 手牌张数 + 3*副露组数 = 13/14；对不上说明这一帧多认/漏认，丢这帧副露
            val allowed = listOf(13, 14).filter { it >= n && (it - n) % 3 == 0 }
                .map { (it - n) / 3 }.toSet()
            if (meldGroups.isNotEmpty() && meldGroups.size !in allowed) meldOk = false
        }

        // 副露识别要连续两帧一致才采信：避免横置牌/结算阴影偶发误识别。
        if (meldOk) {
            val candSig = meldGroups.map { it.tiles }
            if (candSig != meldCandSig) {
                meldCandSig = candSig
                meldCandHits = 1
            } else {
                meldCandHits += 1
            }
            if (meldCandHits >= 2) {
                if (meldGroups.isNotEmpty()) lastMelds = meldGroups
                else if (n < 13) lastMelds = emptyList()
            }
        }

        if (n >= 13) {
            lastN = n
            lastHand14 = if (n == 14) labels else null
            lastConcealed = if (n == 13) labels else emptyList()
        }

        // 副露变化：新增一组 → 评估这次吃/碰/杠
        val sig = lastMelds.map { it.tiles }
        if (sig != prevMeldSig) {
            if (lastMelds.isNotEmpty() && sig.size > prevMeldSig.size) {
                evaluateNewMeld(lastMelds.last(), prevMeldSig)
            }
            prevMeldSig = sig
        }

        // 打出一张牌检测
        val expectedBefore = 13 - lastMelds.size * 3
        if (lastN == expectedBefore + 1 && n == expectedBefore && lastHand14 != null) {
            val missing = missingTile(lastHand14!!, labels)
            if (missing != null) evaluateDiscard(missing, lastHand14!!)
        }
        if (n == expectedBefore + 1) lastHand14 = labels
        if (n == expectedBefore) lastConcealed = labels
        lastN = n
        main.post {
            tvTiles?.text = if (labels.isNotEmpty()) {
                snap.note + "\n" + labels.joinToString(" ") { display(it) }
            } else snap.note
        }
    }

    private fun clearRoundState(keepHand: Boolean = false) {
        lastMelds = emptyList()
        prevMeldSig = emptyList()
        meldCandSig = emptyList()
        meldCandHits = 0
        lastConcealed = emptyList()
        if (!keepHand) {
            lastHand14 = null
            lastN = 0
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
        val detail = buildString {
            append("第 ${res.options.indexOf(chosen) + 1}/${res.options.size} 选择 · ")
            append("最优 ")
            append(res.options.filter { it.isBest }.joinToString("/") { display(it.label) })
            append(" → ${best.shanten}向听 ${best.ukeire}进张")
            if (chosen.isTenpai) append(" · 听 " + chosen.waitsLabels.joinToString(" ") { display(it) })
        }
        val rec = Rec(
            title = "你打 ${display(chosen.label)}",
            verdict = verdict,
            detail = detail,
            good = when {
                verdict == "最优" -> true
                verdict.startsWith("最差") || verdict.startsWith("严重失误") || verdict.startsWith("失误") -> false
                else -> null
            }
        )
        addRecord(rec)
    }

    private fun evaluateNewMeld(newMeld: MeldVision.Group, prevMelds: List<List<String>>) {
        if (lastConcealed.size != 13 - prevMelds.size * 3) return
        val called = newMeld.tiles.getOrElse(newMeld.sideways) { newMeld.tiles[0] }
        val r = try {
            CallAdvisor.evaluateCall(lastConcealed, prevMelds, newMeld.tiles, called)
        } catch (e: Exception) {
            null
        } ?: return
        val detail = "不鸣 ${r.noCallShanten}向听 ${r.noCallUkeire}进张 · " +
            "鸣牌打 ${display(r.callBestDiscard)} → ${r.callShanten}向听 ${r.callUkeire}进张"
        val good = when {
            r.deltaShanten < 0 || (r.deltaShanten == 0 && r.deltaUkeire > 0) -> true
            r.deltaShanten > 0 || (r.deltaShanten == 0 && r.deltaUkeire < 0) -> false
            else -> null
        }
        val rec = Rec(
            title = "${if (newMeld.kan) "杠" else r.kind} ${display(r.called)}",
            verdict = r.verdict,
            detail = detail,
            good = good
        )
        addRecord(rec)
    }

    /** 记录 + 实时写进小窗（worker 线程调用，UI 用 main.post）。 */
    private fun addRecord(rec: Rec) {
        records.add(rec)
        roundRecords.add(rec)
        prefs.edit().putString(
            "recent",
            records.takeLast(200).joinToString("\n") { "${it.title}\t${it.verdict}\t${it.detail}" }
        ).apply()
        main.post { appendRecordRow(rec) }
    }

    /** 本局结束：把本局的记录存进 SharedPreferences（round_<局号>），然后重置局号。 */
    private fun finishRoundIfAny(snap: ScreenRecognizer.Snapshot) {
        if (roundRecords.isEmpty()) return
        val now = System.currentTimeMillis()
        val payload = org.json.JSONObject().apply {
            put("round", roundNo)
            put("endedAt", now)
            put("records", org.json.JSONArray().apply {
                for (r in roundRecords) {
                    put(org.json.JSONObject().apply {
                        put("title", r.title); put("verdict", r.verdict)
                        put("detail", r.detail); put("good", r.good)
                    })
                }
            })
        }
        prefs.edit().putString("round_$roundNo", payload.toString()).apply()
        roundNo += 1
        roundRecords.clear()
        main.post { appendRoundRow() }
    }

    private fun appendRoundRow() {
        val box = recordsBox ?: return
        val tv = TextView(this).apply {
            text = "—— 新的一局（上一局已存档）——"
            textSize = 11f
            setTextColor(Color.parseColor("#8FA4BA"))
            setPadding(0, 8, 0, 4)
        }
        box.addView(tv)
        recordsScroll?.post { recordsScroll?.fullScroll(View.FOCUS_DOWN) }
    }

    private fun appendRecordRow(rec: Rec) {
        val box = recordsBox ?: return
        if (box.childCount > 300) box.removeViewAt(0)
        val tv = TextView(this).apply {
            text = "${rec.title} · ${rec.verdict}\n${rec.detail}"
            textSize = 12f
            setTextColor(
                when (rec.good) {
                    true -> Color.parseColor("#5FD38D")
                    false -> Color.parseColor("#FF7B72")
                    else -> Color.parseColor("#C9D6E3")
                }
            )
            setPadding(0, 6, 0, 6)
        }
        box.addView(tv)
        recordsScroll?.post { recordsScroll?.fullScroll(View.FOCUS_DOWN) }
    }

    private fun display(label: String): String {
        if (label.endsWith("r") && label.length == 3) return "赤" + label[0] + label[1]
        return when (label) {
            "E" -> "东"; "S" -> "南"; "W" -> "西"; "N" -> "北"
            "P" -> "白"; "F" -> "发"; "C" -> "中"
            else -> label
        }
    }

    // ---------------------------------------------------------------- 悬浮球

    private fun dp(v: Int): Int = (v * resources.displayMetrics.density).toInt()

    private fun showBall() {
        if (ballView != null) return
        if (screenW == 0) {
            val dm = DisplayMetrics()
            @Suppress("DEPRECATION")
            wm.defaultDisplay.getRealMetrics(dm)
            screenW = dm.widthPixels; screenH = dm.heightPixels
        }
        val size = dp(52)
        val ball = TextView(this).apply {
            text = "检"
            setTextColor(Color.WHITE)
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 20f)
            gravity = Gravity.CENTER
            typeface = android.graphics.Typeface.DEFAULT_BOLD
            background = ContextCompat.getDrawable(this@OverlayService, R.drawable.overlay_ball)
            elevation = dp(6).toFloat()
        }
        val params = WindowManager.LayoutParams(
            size, size,
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O)
                WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY
            else @Suppress("DEPRECATION") WindowManager.LayoutParams.TYPE_PHONE,
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE,
            PixelFormat.TRANSLUCENT
        ).apply {
            gravity = Gravity.TOP or Gravity.START
            x = screenW - size - dp(8)
            y = (screenH * 0.28f).toInt()
        }
        ballView = ball
        ballParams = params
        wm.addView(ball, params)

        val slop = ViewConfiguration.get(this).scaledTouchSlop
        var downX = 0f; var downY = 0f; var origX = 0; var origY = 0; var dragged = false
        ball.setOnTouchListener { v, e ->
            when (e.actionMasked) {
                MotionEvent.ACTION_DOWN -> {
                    downX = e.rawX; downY = e.rawY
                    origX = params.x; origY = params.y
                    dragged = false
                    true
                }
                MotionEvent.ACTION_MOVE -> {
                    val dx = (e.rawX - downX).toInt()
                    val dy = (e.rawY - downY).toInt()
                    if (!dragged && (Math.abs(dx) > slop || Math.abs(dy) > slop)) dragged = true
                    if (dragged) {
                        params.x = (origX + dx).coerceIn(0, maxOf(0, screenW - size))
                        params.y = (origY + dy).coerceIn(0, maxOf(0, screenH - size))
                        wm.updateViewLayout(v, params)
                    }
                    true
                }
                MotionEvent.ACTION_UP -> {
                    if (!dragged) togglePanel()
                    true
                }
                else -> false
            }
        }
    }

    private fun removeBall() {
        ballView?.let { try { wm.removeView(it) } catch (e: Exception) {} }
        ballView = null
        ballParams = null
    }

    // ---------------------------------------------------------------- 悬浮小窗

    private fun togglePanel() {
        if (panelOpen) {
            hidePanel()
        } else {
            showPanel()
        }
    }

    private fun showPanel() {
        if (panelView != null) return
        if (screenW == 0) {
            val dm = DisplayMetrics()
            @Suppress("DEPRECATION")
            wm.defaultDisplay.getRealMetrics(dm)
            screenW = dm.widthPixels; screenH = dm.heightPixels
        }
        val view = LayoutInflater.from(this).inflate(R.layout.overlay_panel, null)
        panelView = view
        tvTiles = view.findViewById(R.id.ovTiles)
        recordsBox = view.findViewById(R.id.ovRecords)
        recordsScroll = view.findViewById(R.id.ovScroll)
        view.findViewById<Button>(R.id.ovClose).setOnClickListener { hidePanel() }
        view.findViewById<Button>(R.id.ovExit).setOnClickListener { stopSelf() }

        // 把已产生的记录先全部画出来，保证收起再展开也不丢
        recordsBox?.removeAllViews()
        for (r in records) appendRecordRow(r)

        val width = minOf(dp(310), (screenW * 0.92f).toInt())
        val params = WindowManager.LayoutParams(
            width,
            WindowManager.LayoutParams.WRAP_CONTENT,
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O)
                WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY
            else @Suppress("DEPRECATION") WindowManager.LayoutParams.TYPE_PHONE,
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or
                WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL,
            PixelFormat.TRANSLUCENT
        ).apply {
            gravity = Gravity.TOP or Gravity.START
            val bx = ballParams?.x ?: (screenW - width)
            val by = ballParams?.y ?: dp(120)
            x = (bx).coerceIn(0, maxOf(0, screenW - width))
            y = (by + dp(56)).coerceIn(0, maxOf(0, screenH - dp(200)))
        }
        panelParams = params
        wm.addView(view, params)

        // 按住顶部标题条拖动
        val title = view.findViewById<View>(R.id.ovTitle)
        var dx0 = 0f; var dy0 = 0f; var ox = 0; var oy = 0
        val drag: View.OnTouchListener = View.OnTouchListener { _, e ->
            when (e.actionMasked) {
                MotionEvent.ACTION_DOWN -> {
                    dx0 = e.rawX; dy0 = e.rawY
                    ox = params.x; oy = params.y
                    true
                }
                MotionEvent.ACTION_MOVE -> {
                    params.x = ox + (e.rawX - dx0).toInt()
                    params.y = oy + (e.rawY - dy0).toInt()
                    wm.updateViewLayout(view, params)
                    true
                }
                else -> false
            }
        }
        title.setOnTouchListener(drag)

        panelOpen = true
    }

    private fun hidePanel() {
        val v = panelView ?: return
        try { wm.removeView(v) } catch (e: Exception) {}
        panelView = null
        tvTiles = null
        recordsBox = null
        recordsScroll = null
        panelOpen = false
    }

    private fun removeOverlays() {
        hidePanel()
        removeBall()
    }

    private fun cleanupCapture() {
        running.set(false)
        try { imageReader?.close() } catch (e: Exception) {}
        imageReader = null
        try { projection?.stop() } catch (e: Exception) {}
        projection = null
        removeOverlays()
        main.post { stopSelf() }
    }

    override fun onDestroy() {
        cleanupCapture()
        worker.shutdownNow()
        super.onDestroy()
    }
}

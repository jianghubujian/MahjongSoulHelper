package com.mahjongsoul.helper

import android.Manifest
import android.app.AlertDialog
import android.content.Intent
import android.content.pm.PackageManager
import android.media.projection.MediaProjectionManager
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.provider.Settings
import android.widget.Button
import android.widget.CheckBox
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.TextView
import android.widget.Toast
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat

class MainActivity : AppCompatActivity() {

    private lateinit var stateText: TextView
    private lateinit var btnStart: Button
    private lateinit var btnManual: Button
    private lateinit var btnStop: Button

    private val projectionLauncher = registerForActivityResult(
        ActivityResultContracts.StartActivityForResult()
    ) { result ->
        val data = result.data
        if (result.resultCode == RESULT_OK && data != null) {
            val intent = Intent(this, OverlayService::class.java).apply {
                action = OverlayService.ACTION_START
                putExtra(OverlayService.EXTRA_RESULT_CODE, result.resultCode)
                putExtra(OverlayService.EXTRA_RESULT_DATA, data)
            }
            ContextCompat.startForegroundService(this, intent)
            stateText.text = getString(R.string.state_running)
            Toast.makeText(this, "已开始识别，请切回雀魂", Toast.LENGTH_SHORT).show()
        } else {
            stateText.text = getString(R.string.state_idle)
        }
    }

    private val overlayPermLauncher = registerForActivityResult(
        ActivityResultContracts.StartActivityForResult()
    ) {
        if (Settings.canDrawOverlays(this)) {
            startScreenCapture()
        } else {
            Toast.makeText(this, "需要悬浮窗权限才能显示侧栏", Toast.LENGTH_LONG).show()
        }
    }

    private val notifPermLauncher = registerForActivityResult(
        ActivityResultContracts.RequestPermission()
    ) { _ -> }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_main)

        stateText = findViewById(R.id.state)
        btnStart = findViewById(R.id.btnStart)
        btnManual = findViewById(R.id.btnManual)
        btnStop = findViewById(R.id.btnStop)
        val agree = findViewById<CheckBox>(R.id.agree)
        val body = findViewById<TextView>(R.id.disclaimer_body)

        btnStart.isEnabled = false
        btnManual.isEnabled = false
        btnStop.isEnabled = false

        agree.setOnCheckedChangeListener { _, checked ->
            btnStart.isEnabled = checked
            btnManual.isEnabled = checked
        }

        // 声明文字强制加粗加大
        body.textSize = 24f
        body.setTypeface(body.typeface, android.graphics.Typeface.BOLD)

        btnStart.setOnClickListener {
            if (!agree.isChecked) return@setOnClickListener
            if (!Settings.canDrawOverlays(this)) {
                Toast.makeText(this, "请先允许“显示在其他应用上层”", Toast.LENGTH_SHORT).show()
                overlayPermLauncher.launch(
                    Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION, Uri.parse("package:$packageName"))
                )
                return@setOnClickListener
            }
            requestNotificationIfNeeded()
            startScreenCapture()
        }

        btnManual.setOnClickListener { showManualDialog() }

        btnStop.setOnClickListener {
            startService(Intent(this, OverlayService::class.java).apply {
                action = OverlayService.ACTION_STOP
            })
            stateText.text = getString(R.string.state_stopped)
            btnStop.isEnabled = false
        }
    }

    private fun requestNotificationIfNeeded() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            if (checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
                notifPermLauncher.launch(Manifest.permission.POST_NOTIFICATIONS)
            }
        }
    }

    private fun startScreenCapture() {
        val mpm = getSystemService(MediaProjectionManager::class.java)
        projectionLauncher.launch(mpm.createScreenCaptureIntent())
        btnStop.isEnabled = true
    }

    /** 手动输入手牌做牌效分析（自动识别失败时的后备）。 */
    private fun showManualDialog() {
        val layout = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(40, 20, 40, 20)
        }
        val handEt = EditText(this).apply {
            hint = "手牌，如: 3m 4m 5mr 6m 6m 7m 7m 2p 2s 4s 6s 9p 9p 9p"
        }
        val meldEt = EditText(this).apply {
            hint = "副露（可留空），如: 9p 9p 9p; 4m 5m 6m"
        }
        // “别人打了哪张”→ 手动吃碰评估
        val callEt = EditText(this).apply {
            hint = "如果别人打了（可留空），如: 5m"
        }
        val out = TextView(this).apply {
            setPadding(0, 24, 0, 0)
            textSize = 13f
            setTextIsSelectable(true)
        }
        val analyzeBtn = Button(this).apply { text = "分析" }
        layout.addView(handEt)
        layout.addView(meldEt)
        layout.addView(callEt)
        layout.addView(analyzeBtn)
        layout.addView(out)

        analyzeBtn.setOnClickListener {
            val hand = CallAdvisor.parseTiles(handEt.text.toString())
            val melds = meldEt.text.toString().split(";", "；")
                .map { CallAdvisor.parseTiles(it) }
                .filter { it.isNotEmpty() }
            val callTile = callEt.text.toString().trim()
            val sb = StringBuilder()
            sb.append(analyzeText(hand, melds))
            if (callTile.isNotEmpty()) {
                val normCalled = CallAdvisor.parseTiles(callTile).firstOrNull()
                if (normCalled == null) {
                    sb.append("\n\n牌名不认识：$callTile")
                } else {
                    val results = CallAdvisor.evaluateForTile(hand, melds, normCalled)
                    sb.append("\n\n—— 吃碰评估（别人打 ${displayName(normCalled)}）——")
                    if (results.isEmpty()) {
                        sb.append("\n手里没有能组成吃/碰的牌，只能过。")
                    } else {
                        for (r in results) {
                            sb.append("\n${r.kind} [${r.group.joinToString(" ") { displayName(it) }}]")
                            sb.append("\n${r.verdict}")
                            sb.append("\n  不鸣 ${r.noCallShanten}向听 ${r.noCallUkeire}进张 | 鸣牌打 ${r.callBestDiscard} → ${r.callShanten}向听 ${r.callUkeire}进张")
                        }
                    }
                }
            }
            out.text = sb.toString()
        }

        val dialog = AlertDialog.Builder(this)
            .setTitle("手动牌效分析")
            .setView(layout)
            .setNegativeButton("关闭", null)
            .create()
        dialog.show()
    }

    private fun displayName(label: String): String {
        if (label.endsWith("r") && label.length == 3) return "赤" + label[0] + label[1]
        return when (label) {
            "E" -> "东"; "S" -> "南"; "W" -> "西"; "N" -> "北"
            "P" -> "白"; "F" -> "发"; "C" -> "中"
            else -> label
        }
    }

    private fun analyzeText(hand: List<String>, melds: List<List<String>>): String {
        if (hand.isEmpty()) return "没有识别到牌"
        return try {
            when (val res = Analyzer.analyze(hand, melds)) {
                is Analyzer.Result13 -> {
                    val waits = if (res.isTenpai) " 听: " + res.waitsLabels.joinToString(" ") else ""
                    "向听 ${res.shanten}，进张 ${res.ukeire} 张$waits"
                }
                is Analyzer.Result14 -> {
                    val sb = StringBuilder()
                    val best = res.options.first()
                    val worst = res.options.last()
                    sb.append("最优切: ${best.label} → ${best.shanten} 向听 ${best.ukeire} 进张\n")
                    if (worst !== best) {
                        sb.append("最差切: ${worst.label} → ${worst.shanten} 向听 ${worst.ukeire} 进张\n")
                    }
                    sb.append("\n")
                    for (o in res.options.take(12)) {
                        val mark = when {
                            o.isBest -> "★"
                            o.isWorst -> "▲"
                            else -> " "
                        }
                        val waits = if (o.isTenpai) " 听 " + o.waitsLabels.joinToString(" ") else ""
                        sb.append("$mark ${o.label}  ${o.shanten}向听 ${o.ukeire}张$waits\n")
                    }
                    sb.toString()
                }
                else -> "无法分析"
            }
        } catch (e: Exception) {
            "分析失败: ${e.message}"
        }
    }
}

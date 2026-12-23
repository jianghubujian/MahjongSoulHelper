package com.mahjongsoul.helper

import android.app.Application
import org.opencv.android.OpenCVLoader

class MahjongApp : Application() {
    override fun onCreate() {
        super.onCreate()
        try {
            OpenCVLoader.initLocal()
        } catch (e: Throwable) {
            // 初始化失败时识别功能不可用，但手动牌效仍可用
        }
    }
}

# 雀魂 · 打牌检讨助手（MahjongSoulHelper）

<p align="center"><img src="assets/icon.png" width="120" alt="icon"></p>

<h1 align="center">⚠️ 严正声明：本项目不作任何作弊游戏为目的开发</h1>

<h2 align="center"><strong>本项目不作任何作弊游戏为目的开发，仅是为了学习牌理和检讨。<br>不支持任何人利用本项目作弊。<br>禁止将本项目用于外挂、透视、自动打牌、实时报牌或任何破坏游戏公平性的用途。</strong></h2>

> **本项目只做屏幕像素识别，不读取、不修改游戏进程或内存，不自动打牌，不提供实时报牌。**
> 它的用途是：你打完一张牌之后，在游戏窗口旁边弹出一个侧栏，复盘你刚才那一手打得好不好（牌效口径：向听 + 进张）。
> 如果你打算把它当外挂、透视或自动打牌工具使用，请立刻关闭本页面并离开。

---

## 这是什么

一个贴在雀魂（Mahjong Soul）默认 Steam 客户端窗口旁边的**无边框侧栏**；另有 **Android 端**，功能一致但改成手机屏幕上的悬浮侧栏：

- 自动截取游戏窗口客户区，**整窗自动定位手牌**，不用手动框选；
- 识别当前 13/14 张手牌（含赤五），以及自家吃/碰/杠副露（含横置牌位置）；
- 你每打出一张后，自动对比“刚才打出的这张”与所有候选切牌的向听/进张，给出结论（最优 / 最差 / 失误 / 欠佳 / 可接受），并显示全部候选；
- 副露发生变化时，评估这次吃/碰是不是牌效最优；
- 每次自动记录牌谱（`records/record.json`，可导出 JSON）；
- 支持手动输入“别人打了哪张”，预先评估能不能吃/碰、划不划算；
- 附带 Mortal 复盘报告解析（读取 mjai-reviewer 输出的 report JSON 并列出打牌裁定）。

## 安装 / 运行

### 方式一：直接下载 exe（推荐给不会装环境的玩家）

1. 到本仓库的 **Releases** 页面下载 `MahjongSoulHelper_v1.0.0_win64.zip`（约 53 MB）；
2. 解压到任意目录（不要只把 exe 单独拷走，`_internal` 文件夹必须和 exe 在一起）；
3. 双击 `雀魂检讨助手.exe`；
4. 打开雀魂，侧栏会自动贴到游戏窗口右边。

系统要求：Windows 10/11 x64。首次运行若被 SmartScreen 提示“未知发布者”，点“更多信息 → 仍要运行”。

### 方式二：从源码运行

需要 Python 3.12（64 位）与 Windows：

```bat
pip install -r requirements.txt
python mahjong_helper_gui.py
```

### 方式三：自己重新打包

```bat
pip install pyinstaller
pyinstaller --noconfirm --clean 雀魂检讨助手.spec
```

产物在 `dist\雀魂检讨助手\`。

### 安卓端（Android 悬浮窗侧栏）

安卓工程在 [`android/`](android/) 目录，和桌面端共用同一套向听/进张/副露识别算法（Kotlin 重写）：

1. 到本仓库的 **Releases** 页面下载 `MahjongSoulHelper_android_v1.1.1.apk`（约 26 MB，仅 arm64-v8a，悬浮球版）；
2. 在手机上允许「安装未知应用」，安装 APK；
3. 打开 App，先勾选声明区的「我已了解，我只用它复盘学习」——**声明文字已加粗加大**；
4. 点击「开始复盘识别」：首次会依次请求
   - **显示在其他应用上层**（悬浮窗侧栏）→ 在系统设置里打开；
   - **屏幕录制/投屏授权**（截取屏幕像素）→ 选择「共享一个应用」→ 选中本应用即可（或选整个屏幕）；
5. 切回雀魂（手机端或云雀魂都行），屏幕上会出现一个悬浮球「检」；点一下悬浮球展开一个小窗，实时记录每一次切牌 / 吃 / 碰 / 杠的评价（最优 / 最差 / 向听 / 进张），再点一下（或点小窗里的「收起」）收起；小窗顶栏可拖动，点「停止并退出」结束；
6. 不想自动识别时，点「手动牌效 / 吃碰评估」：输入手牌、副露（分号分隔）、别人打出的牌，直接算向听/进张与吃碰是否最优。

自行构建：

```bat
cd android
gradle assembleRelease
```

需要 JDK 17 + Android SDK 34（platforms;android-34、build-tools;34.0.0）；产物在 `android\app\build\outputs\apk\release\app-release.apk`。工程默认使用 debug 签名，个人安装没问题；要上架/正式分发请换成自己的 release keystore。

## 使用说明

- 启动后侧栏会显示“等待雀魂窗口…”，找到游戏窗口后自动贴靠，每隔约 1.3 秒截一次图；
- 打出牌后，侧栏顶部显示结论，下方列表是这一手所有候选切牌的向听/进张（★ 最优、▲ 最差）；
- 吃了/碰了之后，会自动显示这次鸣牌与“不鸣”的向听/进张对比与结论；
- 也可以不依赖自动识别，直接在“如果别人打了:”输入框里填牌（如 `5m`、`3p`、`E`、`东`），点“评估吃碰”；
- “Mortal复盘”可加载 report JSON 查看每一手它与 Mortal 是否一致。

## 已知限制（请先读）

- **只认雀魂默认牌面**。换牌面皮肤/自定义 UI 后识别会失准，需要重新采集 `assets/tiles_real/` 模板；
- **必须让游戏窗口可见**。截图用的是屏幕像素抓取，窗口被完全遮挡/最小化时抓不到正确画面；
- **仅 Windows 64 位**，Web 版雀魂和手机端不支持；
- 安卓端**仅 arm64-v8a**（绝大多数近几年手机）；识别依赖屏幕录制截屏，与桌面端一样**只认默认牌面**，手机端牌面/分辨率差异更大，识别不到时用「手动牌效 / 吃碰评估」兜底；
- 在 1366×768 与 1920×1080 下验证过；极端缩放、超宽屏、多显示器混合 DPI 可能识别不全；
- 牌效评估是**向听 + 进张**口径，不是 Mortal 的胜率/期望值；它只算自己，不考虑对手情况；
- 识别偶尔会漏牌/认错牌（截图太小、动画中、手牌被特效遮挡时），侧栏会显示当前识别到的张数，发现不对请等画面稳定或手动输入评估；
- 手牌张数与副露组数对不上时不会强行评估。

## 项目结构

| 文件 | 作用 |
| --- | --- |
| `mahjong_helper_gui.py` | 主程序：无边框侧栏 UI、窗口跟随、轮询识别、复盘渲染、牌谱 |
| `vision.py` | 手牌识别：多尺度模板匹配 + 去重 |
| `meld_advisor.py` | 副露识别（白面四边形拉正 + 墨迹归一化匹配）与吃碰牌效评估 |
| `auto_region.py` | 整窗自动定位手牌行 |
| `analyzer_py.py` / `mahjong_core.py` | 向听/进张/牌效的纯 Python 实现（含副露 `extra_sets` 支持） |
| `screen_capture.py` | 枚举雀魂窗口并截取客户区（仅屏幕像素） |
| `record.py` | 本地牌谱存取与导出 |
| `mortal_review.py` | Mortal review report JSON 解析与统计 |
| `assets/tiles_real/` | 37 张默认牌面模板（含赤五） |
| `android/` | 安卓端工程：悬浮侧栏服务、MediaProjection 截屏、Kotlin 版识别与牌效（`Shanten.kt` / `Analyzer.kt` / `CallAdvisor.kt` / `TileVision.kt` / `MeldVision.kt` / `AutoRegion.kt`） |

## 致谢与许可

- 向听/进张算法移植自 [killer_mortal_gui](https://github.com/Equim-chan/Mortal) 生态中的 `shanten.js` / `efficiency.js`（MIT，Copyright (c) 2025 Andy Olsen），本仓库中的 `mahjong_core.py` 是对其逻辑的 Python 重写；
- 牌面模板参考并取自公开的开源项目 [MahjongSoul-Vision-Advisor](https://github.com/guangjiaohuoqiubumingzhong/MahjongSoul-Vision-Advisor) 的雀魂默认牌面截图清单；
- 雀魂（Mahjong Soul）及相关牌面美术的版权归其权利方所有，本项目仅为学习交流用途，与官方无关；
- 本项目代码以 MIT License 发布，见 [LICENSE](LICENSE)。

### 再次强调

**本项目不作任何作弊游戏为目的开发，仅用于学习牌理和复盘检讨。不支持任何人利用本项目作弊。** 使用本项目产生的一切后果由使用者自行承担。






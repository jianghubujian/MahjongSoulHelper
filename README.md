# 雀魂 · 打牌复盘助手（MahjongSoulHelper）

<p align="center"><img src="assets/icon.png" width="120" alt="应用图标"></p>

<h1 align="center">⚠️ 严正声明</h1>

<h2 align="center"><strong>本项目不做任何以作弊游戏为目的的开发。<br>本项目仅用于学习日本麻将牌理和复盘检讨，<br>不支持任何人利用本项目进行作弊。</strong></h2>

> 本项目只使用**屏幕像素识别**：不读取、不修改游戏进程或内存，不自动打牌，不提供实时报牌。
> 它在你每打出一张牌之后，给出刚才那一手的牌效评价，用于事后复盘和学习。
> 如果你打算把它当作外挂、透视或自动打牌工具使用，请不要使用本项目。

---

## 这是什么

这是一个帮助雀魂（Mahjong Soul）玩家复盘自己打牌的桌面工具（Windows）和安卓 App。

它不接入游戏数据，只截取屏幕画面：

- **自动识别手牌**：打开工具后，无需手动框选，自动在游戏画面里找出手牌并识别当前 13/14 张牌（含赤宝牌）；
- **识别副露**：识别自己吃、碰、杠的牌组，并读出被鸣牌横放的位置；
- **打出牌后自动评价**：你打出一张后，工具对比“打出的这一张”与所有其他候选切牌，按向听数和进张数给出结论（最优 / 最差 / 失误 / 欠佳 / 可接受），并列出全部候选；
- **鸣牌后自动评价**：你吃、碰、杠后，工具对比“鸣牌”与“不鸣”两种情况的向听和进张，判断这次鸣牌是否更优；
- **实时记录**：每一次打牌或鸣牌的评价都会自动保存到记录列表（安卓端是悬浮球点开的小窗，桌面端是贴靠游戏窗口的侧栏）；
- **手动评估**：支持手动输入手牌、副露和别人打出的牌，直接计算牌效；
- **Mortal 复盘报告解析**（可选）：读取 mjai-reviewer 输出的 report JSON 并列出每一手的裁定。

## 界面上的名词

| 名词 | 含义 |
| --- | --- |
| **向听（shanten）** | 距离和牌还差几步。数字越小越接近和牌，-1 表示已和牌，0 表示听牌。 |
| **进张（ukeire）** | 在当前牌型下，下一摸能改善牌型的有效牌剩余张数。数字越大，成牌机会越大。 |
| **牌效** | 只看向听数和进张数来评价效率，不考虑对手牌和场上局势，也不代表胜率。 |
| **副露** | 吃、碰、杠后明示出来的牌组。 |
| **赤宝牌** | 雀魂牌面里红五万、红五筒、红五索。 |
| **Mortal** | 开源日麻 AI 分析器，本项目可选读取它的报告 JSON 用于复盘，不参与评价计算。 |

## 下载与安装

下载地址：[**Releases 页面**](https://github.com/jianghubujian/MahjongSoulHelper/releases)（点进去选最新版本，展开 Assets 就能看到下方文件）。

| 平台 | 文件 | 要求 |
| --- | --- | --- |
| Windows | `MahjongSoulHelper_v1.1.7_win64.zip`（约 53 MB） | Windows 10/11 x64 |
| Android | `MahjongSoulHelper_android_v1.1.3.apk`（约 26 MB） | Android 7.0+，arm64-v8a |

> 也可以直接点这些直达链接（最新版本 v1.1.7）：
> - Windows：[MahjongSoulHelper_v1.1.7_win64.zip](https://github.com/jianghubujian/MahjongSoulHelper/releases/download/v1.1.7/MahjongSoulHelper_v1.1.7_win64.zip)
> - Android：[MahjongSoulHelper_android_v1.1.3.apk](https://github.com/jianghubujian/MahjongSoulHelper/releases/download/v1.1.7/MahjongSoulHelper_android_v1.1.3.apk)
> - 版本历史与更新说明：[全部 Releases](https://github.com/jianghubujian/MahjongSoulHelper/releases)

### Windows 端

1. 下载 zip 并解压到任意目录；
2. 双击 `雀魂检讨助手.exe`（`_internal` 文件夹必须和 exe 放在同一目录，不要单独复制 exe）；
3. 打开雀魂，工具会自动贴在游戏窗口旁边；
4. 首次运行若被 SmartScreen 提示“未知发布者”，点“更多信息 → 仍要运行”。

### Android 端

1. 在手机上允许“安装未知来源的应用”后，安装 APK；
2. 打开 App，勾选“我已了解，我只用它复盘学习”；
3. 点击“开始复盘识别”，按提示依次授权：
   - **显示在其他应用上层**（悬浮窗权限）；
   - **屏幕录制**（截取屏幕画面）——在系统弹窗的“共享一个应用”里选“整个屏幕”，或选“共享一个应用”并选中本 App（云雀魂/浏览器画面需要整屏共享）；
4. 切回雀魂后，屏幕上会出现一个可拖动的悬浮球“检”；
5. **点一下**悬浮球展开小窗，小窗实时记录每次切牌、吃、碰、杠的评价（好结果绿色、差结果红色）；
6. 再点悬浮球或点“收起”可收起小窗；点“停止并退出”可结束并保留记录。

> 说明：在系统弹窗中如果选了“共享一个应用”，只能看到共享的那个应用画面，看不到游戏或浏览器；要识别游戏画面请选“整个屏幕”，或共享当前显示的雀魂 App。

## 从源码运行和构建

### Windows

需要 Python 3.12（64 位）：

```bat
pip install -r requirements.txt
python mahjong_helper_gui.py
```

重新打包：

```bat
pip install pyinstaller
pyinstaller --noconfirm --clean 雀魂检讨助手.spec
```

产物在 `dist\雀魂检讨助手\`。

### Android

需要 JDK 17 + Android SDK 34：

```bat
cd android
gradle assembleRelease
```

产物在 `android\app\build\outputs\apk\release\app-release.apk`。工程默认使用 debug 签名，个人安装可用；正式分发请换成自己的 release keystore。

## 使用说明

**Windows 端：**

- 启动后侧栏显示“等待雀魂窗口…”，找到游戏窗口后自动贴靠，约每 1.3 秒截一次图；
- 打出牌后，侧栏顶部显示结论，下方列出这一手所有候选切牌的向听/进张（★ 最优、▲ 最差）；
- 吃/碰/杠后，显示这次鸣牌与“不鸣”的向听/进张对比和结论；
- 不想自动识别时，在“如果别人打了:”输入框里填牌（如 `5m`、`3p`、`E`、`东`）后点“评估吃碰”；
- “Mortal复盘”可加载 report JSON 查看每一手与 Mortal 的裁定是否一致。

**Android 端：**

- 悬浮球“检”可拖动，点开后的小窗同样列出每次切牌/鸣牌评价，绿色为好、红色为差；
- 小窗顶部的标题栏可拖动，收起后记录仍会保留；
- App 主界面的“手动牌效 / 吃碰评估”可输入手牌、副露（分号分隔）和别人打出的牌，得到同样的向听/进张与吃碰最优判断。

## 已知限制

- **只认雀魂默认牌面**。更换牌面皮肤或自定义 UI 后识别会失准，需要重新采集 `assets/tiles_real/` 下的模板；
- **必须让游戏画面可见**。截图来自屏幕像素，窗口完全遮挡或最小化时无法识别；安卓端必须开启屏幕录制授权；
- **仅 Windows 64 位和 Android arm64 真机**；iOS 不支持；Web 版雀魂（浏览器）未专门验证，不是主要支持场景；
- 在 1366×768 与 1920×1080 下验证过；极端缩放、超宽屏、多显示器混合 DPI 可能识别不全；
- 牌效评估采用**向听 + 进张**口径，不是 Mortal 的胜率或期望值，且只考虑自己的牌，不考虑对手和场况；
- 识别偶尔会漏牌或认错牌（牌面太小、动画中、牌被特效遮挡时）。工具会显示当前识别到的张数；识别不对时请等画面稳定或使用手动评估；
- 手牌张数与副露组数对不上时不会强行评估。

## 项目结构

| 路径 | 作用 |
| --- | --- |
| `mahjong_helper_gui.py` | Windows 主程序：侧栏界面、窗口跟随、轮询识别、复盘显示、牌谱 |
| `vision.py` | 手牌识别：多尺度模板匹配与去重 |
| `meld_advisor.py` | 副露识别（白面四边形拉正 + 墨迹归一化匹配）与吃碰牌效评估 |
| `auto_region.py` | 整窗自动定位手牌行 |
| `analyzer_py.py` / `mahjong_core.py` | 向听/进张/牌效的纯 Python 实现（支持副露） |
| `screen_capture.py` | 查找雀魂窗口并截取客户区（仅屏幕像素） |
| `record.py` | 本地牌谱存取与导出 |
| `mortal_review.py` | Mortal review report JSON 解析与统计 |
| `assets/tiles_real/` | 37 张默认牌面模板（含赤五） |
| `android/` | Android 工程：悬浮球与小窗服务、MediaProjection 截屏、Kotlin 版识别与牌效 |
| `assets/icon.png`、`assets/icon.ico` | 应用图标，`build_icon.py` 可重新生成各尺寸 |

## 致谢与许可

- 向听/进张算法移植自 [killer_mortal_gui](https://github.com/Equim-chan/Mortal) 生态中的 `shanten.js` / `efficiency.js`（MIT，Copyright (c) 2025 Andy Olsen），本仓库中的 `mahjong_core.py` 是对其逻辑的 Python 重写；
- 牌面模板参考公开开源项目 [MahjongSoul-Vision-Advisor](https://github.com/guangjiaohuoqiubumingzhong/MahjongSoul-Vision-Advisor) 的雀魂默认牌面截图；
- 雀魂（Mahjong Soul）及相关牌面美术的版权归其权利方所有，本项目仅供学习交流，与官方无关；
- 本项目代码以 MIT License 发布，见 [LICENSE](LICENSE)。

### 再次强调

**本项目不做任何以作弊游戏为目的的开发，仅用于学习牌理和复盘检讨。不支持任何人利用本项目作弊。** 使用本项目产生的一切后果由使用者自行承担。










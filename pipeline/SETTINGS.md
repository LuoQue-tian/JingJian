# 镜间 · 环境检查与内审候选

2026-12-15　[独立启动设置](Open-Settings.cmd) · [设置页截图](settings-work/verification/settings.png) · [本机检测结果](settings-work/verification/report.json)

## 使用

双击 Open-Settings.cmd 即可从项目目录打开本机设置。任务、草稿、规划三个工作台的页眉也有「设置 · 环境检查」。已经运行的旧服务在下次正常启动时会加载新入口。单独的设置服务只需要 Python 标准库，不读取项目队列。若本机连 Python 也未安装，请先从 [Python 官网](https://www.python.org/downloads/windows/) 安装 Windows 版 Python 3.11 或更高版本。关闭单独的设置窗口对应的控制台即可停止该服务。

检查会运行本地工具的版本与能力查询，读取模型配置、字体和程序位置。页面可筛选待处理项、展开路径、重新检查。报告包含本机路径，仅供内部排查。

| 检查项 | 本机实测 | 范围 |
| --- | --- | --- |
| Python | 3.11.0 | 当前解释器与 Windows 平台 |
| 图像、音频库 | NumPy 2.4.6、SciPy 1.17.1、Pillow 12.3.0 | 子进程导入与重采样、字体模块 |
| FFmpeg 与 FFprobe | 9.1，同目录、同版本 | libx264、AAC、ASS、scale、loudnorm、swaprect |
| 字体 | 5 个文件 | 按实际绘制模块列出的字体查找，使用权另验 |
| Kokoro | ONNX Runtime 1.22.1 | 导入语音运行库，检查模型、声线与配置文件，未合成试听 |
| DaVinci Resolve | 注册版本 21.2.10007 | 通过开始菜单识别 D 盘程序，未启动。选用，缺少时仍可制作预览 |

### 可选安装

- 在 FFmpeg 缺失且检测到 WinGet 时，点击「安装助手」，确认后会显示本机命令。只有在独立窗口输入 INSTALL 才会开始联网安装。直接回车取消。命令固定为 `winget install --id Gyan.FFmpeg --exact --source winget`。这是第三方 Windows 构建，请自行核对来源和条款。参见 [FFmpeg 下载页](https://ffmpeg.org/download.html) 和 [WinGet 安装命令](https://learn.microsoft.com/zh-cn/windows/package-manager/winget/install)。本次仅模拟安装流程。
- 如果工具已经存在但版本、编码能力或 FFprobe 不匹配，页面会提示修复，避免自动覆盖原安装。项目配置中的完整工具对优先，失效时检查 PATH 内的完整工具对。渲染器也使用这条规则。此次调整更新了画面模块指纹，后续重新构建可能重算受影响任务。未清理缓存或切换已交付版本。
- 达芬奇只提供 [Blackmagic Design 官方入口](https://www.blackmagicdesign.com/cn/products/davinciresolve)。Python 库、字体和配音模型给出缺失项及处理建议。安装完成后重启工作台再检查。没有静默安装、自动同意许可或自动启动达芬奇。
- [13 项专项测试](settings-work/verification/tests.txt) · [浏览器验收](settings-work/verification/browser.txt) · [74 项回归](settings-work/verification/regression.txt)。回归覆盖工作台、草稿、规划、执行器和 G2 模拟器。隔离浏览器分别检查本机结果和模拟缺失情形。安装命令和确认交互用替身验证，未执行真实下载。

## 两份独立内审候选

| 视频 | 画面检查 | 数据 |
| --- | --- | --- |
| [Resilient · 24 秒](finishing-work/Resilient/Resilient-internal.mp4) | [四处字幕和页脚](finishing-work/Resilient/captions.jpg) | [720 帧记录](finishing-work/Resilient/check.json) |
| [Intermittent · 22 秒](finishing-work/Intermittent/Intermittent-internal.mp4) | [四处字幕和页脚](finishing-work/Intermittent/captions.jpg) | [660 帧记录](finishing-work/Intermittent/check.json) |

[生成脚本](finish_internal.py) 先核对 G1 的文件指纹，再读取对应 F2 无字镜头、ASS 与原版音轨，按两题的固定版式将分隔线与页脚一起上移 42 个输出像素。每题从原视频直接复用 AAC 音频，编码音频摘要一致。两条候选均明确声明 BT.709 矩阵、原色与传递特性。逐帧统计底部 96 行灰度高于 100 的像素，1,380 帧最大值为 0。逐句中点复核字幕字形与成片。图中黄色安全框仅用于检查。

色彩标记与像素检查不能替代实际屏幕观感、平台界面遮挡和人工听审。页脚移动量只适用于这两题。新文件仅供内审，未改 G1、G2 原证据和原草稿，未获对外使用授权。若选定新文件，须重新做对应交付包、验收及版本绑定。G3 尚未启动。

[环境检查逻辑](environment.py) · [工具路径](runtime_bins.py) · [安装助手](setup_ffmpeg.py) · [设置界面](settings.html) · [专项测试](test_environment.py)


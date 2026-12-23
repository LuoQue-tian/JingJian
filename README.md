# 镜间 · JingJian

镜间是一款 Windows 视频创作与审片工作台。你可以从一句灵感开始，也可以导入长片和字幕。先确认脚本或保留片段，再在样片上按时间点写下意见，一次提交，比较 A/B 两版。

## 目标架构

![镜间目标架构。对话工作台将灵感交给编导 Agent，将素材交给选段模块。确认后统一调度画面与声音，合成样片。审片意见回到调度层，只重做受影响的镜头。](docs/video-agent/target.svg)

**两条创作路径共用一条时间线。** 从零创作时，编导参考审美 Skill 规划分镜。剪已有素材时，用户决定保留哪些原片区间。确认后的修改回到制作调度，复用未改动的片段，最终导出 MP4 或交给达芬奇精剪。

图中展示的是设计目标。当前版本已接入字幕关键词选段、程序化画面、配音、局部返工与导出。Blender 和 Three.js 目前提供环境检查与安装入口，尚未接入通用镜头制作。

[查看大图](docs/video-agent/target.svg) · [可编辑图源](docs/video-agent/target.json) · [现有代码架构](docs/video-agent/architecture.json) · [模块索引](docs/video-agent/modules.md)

## 审美与编导 Skill

| 创作问题 | 对应资料 |
| --- | --- |
| 人物混剪怎样用动作回答开头的悬念？ | [人物混剪 Skill](skills/character-montage/SKILL.md) · [叙事结构](skills/character-montage/references/outline.json) |
| 字幕停留多久，镜头何时切换？ | [动效编导 Skill](skills/motion-direction/SKILL.md) · [风格与节拍](skills/motion-direction/references/guide.md) |
| 武侠场面如何交代空间、冲突和情绪？ | [三部作品的镜头分析](docs/video-agent/references/wuxia/README.md) · [参考与反例](docs/video-agent/references/wuxia/cards.json) |
| 如何在达芬奇中对照两个版本？ | [达芬奇审片 Skill](rc/resolve/审片技能.md) |

## 下载与启动

使用 Windows x64、Python 3.11 x64（包含 Tk）和完整的 FFmpeg 工具集。可下载 [ZIP](https://github.com/LuoQue-tian/JingJian/archive/refs/heads/main.zip) 解压，也可以克隆。

```powershell
git clone https://github.com/LuoQue-tian/JingJian.git
cd JingJian
```

缺少 Python 或 FFmpeg 时，安装缺少的部分并重开终端。

```powershell
winget install -e --id Python.Python.3.11
winget install -e --id Gyan.FFmpeg
```

在源码根目录创建虚拟环境。以下命令直接使用虚拟环境里的 Python，无需激活脚本。

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -B -X utf8 -m pipeline.runtime_check
```

检查窗口里可以看路径、复制安装命令、打开官网。先检查 Python、NumPy、SciPy、Pillow、FFmpeg、FFprobe 和 FFplay。三个媒体程序应在同一目录且能从 PATH 找到。首次运行时，缺少旧样例、密钥或可选模型都属正常。

## 不用 API Key 跑通第一条片

```powershell
.\.venv\Scripts\python.exe -B -X utf8 -m unittest pipeline.test_runtime pipeline.test_motion_direction
.\.venv\Scripts\python.exe -B -X utf8 -m scripts.smoke_offline
.\.venv\Scripts\python.exe -B -X utf8 -m pipeline.dialogue_app
```

第二条命令调用本机 FFmpeg 生成六秒测试画面、测试音与字幕。它检索「镜间」，取第 1 至第 5 秒，在两段画面上分别执行缓推和固定近景，导出 A/B 并重新打开工程校验。终端应显示 `PASS · 120 frames, audio, A/B verified`。每次运行会创建独立的 `bench/offline-*` 目录。

- 用播放器对比该目录的 `A.mp4` 和 `B.mp4`。测试音是单频音，建议先调低播放器音量。
- 在工作台选择「从长片选段」，输入「镜间」，选择生成的 `input.mp4` 和 `input.srt` 即可手动试剪。也可以用自有或获授权的 MP4 与 UTF-8 SRT。
- 双击「打开镜间.cmd」使用 PATH 上的 Python。若依赖只装在虚拟环境，请用上面的第三条命令启动。

## 各功能需要什么

| 目标 | 另需准备 | 实现边界 |
| --- | --- | --- |
| 字幕选段、批量审片、导出 | 自备素材或运行离线示例 | 按字幕匹配，支持逐段选择、裁短、构图与运镜反馈 |
| 灵感起稿、模型反馈 | 自己的 DeepSeek API Key，在「设置与工具」保存或使用 DEEPSEEK_API_KEY | 使用 Flash 文本接口。发送前确认，可能产生费用。模型名见 pipeline/deepseek_text.py |
| 原创短片 | Windows 中英文字体。铁路场景另需 ModernGL 和 OpenGL 3.3 | 9–60 秒，3–6 镜，画面来自程序化场景与模板 |
| 中文配音 | sherpa-onnx 与 MeloTTS 中文模型 | 可先选择无旁白。配乐在本地合成 |
| 英语短课 | Kokoro、ONNX Runtime 和匹配的素材库 | 私有素材锁和旧版本演示工程未公开，需重建或替换 |
| 达芬奇交接 | DaVinci Resolve、脚本支持和相应桥接配置 | 任务包、工程核对及定位。没有通用实时编辑接口 |
| 扩展实验 | Three.js、Blender、Paraformer 按需安装 | 仅有检查或安装入口，尚未接入通用三维成片或成片听写流程 |

默认数据目录为 %LOCALAPPDATA%\JingJian。工具目录默认在 D:\DevelopmentTools\JingJian，可用 JINGJIAN_TOOLS 覆盖。路径配置见 [paths.py](pipeline/paths.py)。将中文语音模型 vits-melo-tts-zh_en 放在工具目录的 Python311 子目录下，英文语音模型放在 Kokoro 子目录下。具体文件见[依赖检查](pipeline/runtime_check.py)。

没有 D 盘时，在启动前运行以下命令。

```powershell
$env:JINGJIAN_TOOLS = "$env:LOCALAPPDATA\JingJianTools"
```

## 从哪里改代码

| 想改的部分 | 从这里读起 |
| --- | --- |
| 对话、任务与审片界面 | [dialogue_app](pipeline/dialogue_app.py) · [workbench](pipeline/workbench.py) |
| 提示词、起稿与模型调用 | [idea](pipeline/idea.py) · [deepseek_text](pipeline/deepseek_text.py) |
| 画面与声音 | [idea_producer](pipeline/idea_producer.py) · [rail](pipeline/rail.py) · [idea_sound](pipeline/idea_sound.py) |
| 选段、时间线、版本与导出 | [cut_media](pipeline/cut_media.py) · [studio_session](pipeline/studio_session.py) · [review_render](pipeline/review_render.py) |
| 达芬奇与 MCP | [native_review](pipeline/native_review.py) · [resolve_mcp](pipeline/resolve_mcp.py) |

[离线示例源码](scripts/smoke_offline.py)可作为二次开发的起点。运行时会自动生成测试素材。请自行准备其他素材、模型和 API Key。

## 许可

项目原创代码采用 [MIT License](LICENSE)。第三方代码和许可记录见 [THIRD_PARTY.md](THIRD_PARTY.md) 与 [vendor](vendor/resolve_mcp/LICENSE)。引用的作品、字体、模型和外部软件不随本项目授予使用权。

# 镜间 · JingJian

Windows 视频创作与审片工作台。可以从一句想法起草脚本，或者用字幕关键词从长片中选段。确认粗剪后，在播放器里积累多条意见，再批量生成 B 版，逐帧对照并导出。

**项目已停止主动维护，保留源码供二次开发。** 这是 Python 源码仓库，未提供打包的 Windows 安装程序。首次运行建议从离线示例开始。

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

路径与模型文件名见[运行环境](docs/video-agent/HANDOFF.md#工具和数据)。默认数据写入 `%LOCALAPPDATA%\JingJian`。没有 D 盘时可在启动前运行以下命令设置本机工具目录。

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

[核心模块索引](docs/video-agent/modules.md) · [架构图源文件](docs/video-agent/architecture.json) · [历史计划](docs/video-agent/plan-v4.md) · [开发记录](docs/video-agent/progress.md) · [离线测试代码](scripts/smoke_offline.py)

历史记录中的 115 项回归包含依赖旧工程的集成测试。仓库不含私人会话、原片、样片、演示分轨、模型权重、密钥、第三方软件安装包或历史工作区备份。新开发者先运行上面的离线验证。提交前可用 `python -B scripts/audit_repo.py` 检查 Git 索引，并人工检查暂存差异。

## 许可

项目原创代码采用 [MIT License](LICENSE)。第三方代码和许可记录见 [THIRD_PARTY.md](THIRD_PARTY.md) 与 [vendor](vendor/resolve_mcp/LICENSE)。引用的作品、字体、模型和外部软件不随本项目授予使用权。

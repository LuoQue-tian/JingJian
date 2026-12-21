# 镜间 · Windows 视频 Agent

在对话里起稿，确认脚本后在本机出片，再按时间点批量返工。工作台支持原创动效短片、英语短课和字幕检索粗剪。当前实现与长期计划分别见[架构说明](docs/video-agent/HANDOFF.md)和[产品计划](docs/video-agent/plan-v4.md)。

## 运行

建议在 Windows x64、Python 3.11（含 Tk）下使用。打开 PowerShell，进入仓库根目录。

```powershell
python -m pip install -r requirements.txt
.\检查环境.cmd
.\打开镜间.cmd
```

在左下角「设置与工具 → 环境与依赖」查看检查结果。选中一行可以看路径、复制命令或打开官网。命令以项目根目录为工作目录，复制不会执行安装。也可以运行 `python -B -X utf8 -m pipeline.runtime_check --json`。输出含本地路径，留在本机即可。

- FFmpeg、FFprobe、FFplay 使用同一套完整构建。缺少时运行 `winget install --id Gyan.FFmpeg -e` 后重开工作台。
- DeepSeek Flash 用于文本编导和反馈。通过设置保存到 Windows 凭据管理器。密钥格式有效仅说明本机有凭据。发送文本前仍需确认。
- [本地模型和工具](docs/video-agent/HANDOFF.md)按需安装。铁路场景依赖 OpenGL 3.3，英语短课依赖本地素材与语音库。缺少本地样例时可用自己的视频与 SRT 验证选段流程。
- 本仓库不附模型、示例媒体、原声、旧工程、导出视频或密钥。历史打包工具与部分集成测试需要本机测试资源。公开发布前请复核引用资料、示例文字及第三方许可。

## 开发

[模块索引](docs/video-agent/modules.md) · [架构图源文件](docs/video-agent/architecture.json) · [进度与复现](docs/video-agent/progress.md)

```powershell
python -B -m unittest pipeline.test_runtime pipeline.test_motion_direction
python -B scripts/audit_repo.py
```

提交检查读取 Git 索引，排查常见媒体、二进制、大文件、个人路径和部分密钥形式。提交前还需检查 `git diff --cached`。不要强制加入被忽略的目录。

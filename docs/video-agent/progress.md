# 开发记录 · 2026-12-22

## 公开存档

以下内容记录归档前的开发过程。旧工作区、实际素材和私有备份不在公开仓库中。新机器可按根目录 README 运行 scripts.smoke_offline，从零生成测试素材与带声的 A/B 片段。

## 本地运行与代码分离

- 基线 b70e420，来自 296c405。新 Git 历史只保留本次提取的源文件、脚本、许可、文字参考和规划。旧仓库仍可回溯。没有推送或上传。
- 先比对保留 ZIP 的逐文件 SHA256，清理 5,623,826,887 字节重复解压内容和工具副本。清理旧场景及可再生成的审片缓存 1,635,745,803 字节，核对并清理重复语音模型包 167,006,755 字节。按文件逻辑大小合计 7,426,579,445 字节，实际磁盘分配可能不同。旧便携包需要从对应 ZIP 解压后运行。
- Kokoro、Whisper、Python311 在同盘迁移。Kokoro 与 Whisper 的旧路径保留目录联接，请勿递归清理其内容。新版直接读取外部工具目录。
- Windows 工作台「设置与工具 → 环境与依赖」实际打开，通过 14/15 项。DeepSeek 只检查凭据格式。Blender 官方 ZIP 六次传输仍未完整，校验拒绝，残件已清理。Three.js 与 Playwright Core 已核对包摘要并加载。
- 真实窗口运行 check_runtime.py，复用本地会话，核对 A/B 第 60 帧和设置按钮。独立检出不带本机路径映射时，工作台及设置可打开，样例项正确提示缺失，跳过 A/B。两次均使用已安装的 Windows 环境。
- 115 项本地回归通过。另在独立检出运行 test_runtime 与 test_motion_direction 共 8 项通过，属于前述集合。未进行新付费请求、真实三维渲染、达芬奇工程写入或新影片审美验收。

## 历史目录整理

19 个旧工作区的 21,926 个文件按 SHA256 去重为 4,164 份，备份约 4.92 GB。完整校验备份，实测还原旧共享 Git 主仓库，git fsck 通过，11 个分支与未提交交接文档均可恢复。原目录经逐文件复核后移除。本机配置指向独立数据目录，四个会话八个版本的工程与源文件均通过检查。移除旧目录后 Windows 设置及 A/B 第 60 帧切换复测通过。

## 复现

在仓库根目录用 PowerShell 运行。完整回归需要原始测试资源与模型。独立检出时先运行 README 中的轻量测试。

```powershell
python -B -X utf8 check_runtime.py
python -B -X utf8 -m unittest pipeline.test_cuts pipeline.test_storyboard pipeline.test_continuity pipeline.test_review pipeline.test_layers pipeline.test_resolve_mcp pipeline.test_dialogue_review pipeline.test_voiceflow pipeline.test_montage pipeline.test_motion_direction pipeline.test_idea pipeline.test_dialogue pipeline.test_environment pipeline.test_runtime
python -B scripts/audit_repo.py
```

架构图源文件 [architecture.json](architecture.json) 的 16 个节点、19 条连接及 45 处源码引用按 b70e420 校验。查看[交接](HANDOFF.md)了解下一轮的逐镜能力判断和成片听写核对。

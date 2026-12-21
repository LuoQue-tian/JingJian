# 开发记录 · 2026-12-22

## 本地运行与代码分离

- 基线 b70e420，来自 296c405。新 Git 历史只保留本次提取的源文件、脚本、许可、文字参考和规划。旧仓库仍可回溯。没有推送或上传。
- 先比对保留 ZIP 的逐文件 SHA256，清理 5,623,826,887 字节重复解压内容和工具副本。清理旧场景及可再生成的审片缓存 1,635,745,803 字节，核对并清理重复语音模型包 167,006,755 字节。按文件逻辑大小合计 7,426,579,445 字节，实际磁盘分配可能不同。旧便携包需要从对应 ZIP 解压后运行。
- Kokoro、Whisper、Python311 在同盘迁移，旧路径通过目录联接访问。不要递归清理联接的内容。迁移本身没有释放磁盘空间。测试用工程与会话仍在旧位置，通过 runtime.local.json 指定。
- Windows 工作台「设置与工具 → 环境与依赖」实际打开，通过 14/15 项。DeepSeek 只检查凭据格式。Blender 官方 ZIP 六次传输仍未完整，校验拒绝，残件已清理。Three.js 与 Playwright Core 已核对包摘要并加载。
- 真实窗口运行 check_runtime.py，复用本地会话，核对 A/B 第 60 帧和设置按钮。独立检出不带本机路径映射时，工作台及设置可打开，样例项正确提示缺失，跳过 A/B。两次均使用已安装的 Windows 环境。
- 115 项本地回归通过。另在独立检出运行 test_runtime 与 test_motion_direction 共 8 项通过，属于前述集合。未进行新付费请求、真实三维渲染、达芬奇工程写入或新影片审美验收。

## 复现

在仓库根目录用 PowerShell 运行。完整回归需要原始测试资源与模型。独立检出时先运行 README 中的轻量测试。

```powershell
python -B -X utf8 check_runtime.py
python -B -X utf8 -m unittest pipeline.test_cuts pipeline.test_storyboard pipeline.test_continuity pipeline.test_review pipeline.test_layers pipeline.test_resolve_mcp pipeline.test_dialogue_review pipeline.test_voiceflow pipeline.test_montage pipeline.test_motion_direction pipeline.test_idea pipeline.test_dialogue pipeline.test_environment pipeline.test_runtime
python -B scripts/audit_repo.py
```

架构图源文件 [architecture.json](architecture.json) 的 16 个节点、19 条连接及 45 处源码引用按 b70e420 校验。查看[交接](HANDOFF.md)了解下一轮的逐镜能力判断和成片听写核对。

# 镜间 · 源码仓库交接

本仓库从 296c405 对应的工作树提取程序、脚本、技能、许可证和必要的文字样例，建立独立历史。旧版 Git 对象和媒体已保存在仓库外的本地历史备份。当前代码基线 b70e420，交互图以此提交核对 45 处源码。图中的 .invalid 为离线验证快照标识，公开仓库为 [LuoQue-tian/JingJian](https://github.com/LuoQue-tian/JingJian)。

## 归档前的开发机目录（仅作历史记录）

下述私有路径和历史压缩包不随源码分发，不能作为复现前提。请先用根目录 README 的离线示例。原开发机使用 JingJian。相邻的 JingJian.local 保存四个工作台会话和本机资源，路径由已忽略的 runtime.local.json 指定。保留 bench/studio 与 rc/demo 的相对目录关系，长片工程按相对路径引用示例。模型仍从开发工具目录读取。

旧工作树已归档到 JingJian.local/history。需要回看时按该目录 README.txt 的说明使用 restore.py，直接展开 ZIP 会缺少重复项。check_landing.py 和 measure_edit_tools.py 是历史跨版本对照脚本，复现时需要恢复对应旧版本及其测试数据。使用旧绝对路径的第三方工程也可能需要还原历史目录。

## 从入口查实现

| 功能 | 源码 | 当前边界 |
| --- | --- | --- |
| 对话与执行 | [dialogue_app](../../pipeline/dialogue_app.py) · [workbench](../../pipeline/workbench.py) | Tk 主窗口提交后台单线程任务，用户确认文本调用和制作 |
| 设置 | [runtime_check](../../pipeline/runtime_check.py) · [paths](../../pipeline/paths.py) | 检测本地文件、版本、凭据格式、模块与 GL 上下文。外部工具的安装状态与实际调用分开显示 |
| 编导 | [idea](../../pipeline/idea.py) · [deepseek_text](../../pipeline/deepseek_text.py) · [motion_direction](../../pipeline/motion_direction.py) | 短片 9–60 秒，3–6 镜。明确确认后才检索公开摘要或请求 Flash |
| 原创短片 | [idea_producer](../../pipeline/idea_producer.py) · [rail](../../pipeline/rail.py) · [idea_sound](../../pipeline/idea_sound.py) | OpenGL 铁路场景、Pillow 预设、MeloTTS 和程序配乐。FFmpeg 编码并复用相同镜头 |
| 英语短课 | [storyboard](../../pipeline/storyboard.py) · [agent_production](../../pipeline/agent_production.py) · [shelf](../../pipeline/shelf.py) · [layer_builder](../../pipeline/layer_builder.py) | 依赖本机素材版本、发音和分层模板 |
| 长片选段 | [montage](../../pipeline/montage.py) · [cut_media](../../pipeline/cut_media.py) | 以 SRT 匹配和用户保留区间为依据，缺少跨镜头事件理解 |
| 审片 | [studio_session](../../pipeline/studio_session.py) · [review_ops](../../pipeline/review_ops.py) · [review_render](../../pipeline/review_render.py) | 按帧存意见，检查区间及基线，审批后出 B。缓存可以重建，成片与版本记录须保留 |
| 专业交接 | [native_review](../../pipeline/native_review.py) · [resolve_mcp](../../pipeline/resolve_mcp.py) · [resolve_link](../../pipeline/resolve_link.py) | 可生成独立任务包。MCP 有读取、核对和定位能力，当前没有实时任意写入工具 |

## 工具和数据

环境变量优先于根目录的 runtime.local.json，再回退到默认目录。路径必须是本机绝对路径。配置文件已排除提交，不能存密钥。

| 路径 | 内容 |
| --- | --- |
| JINGJIAN_TOOLS，默认 D:\DevelopmentTools\JingJian | 下列运行环境的父目录 |
| Python311 | ModernGL、glcontext、sherpa-onnx、vits-melo-tts-zh_en 和 sherpa-onnx-paraformer-zh-small-2024-03-09 |
| Kokoro | 英文模型 kokoro-v1.0.int8.onnx、voices-v1.0.bin、kokoro_onnx/config.json 与 ONNX Runtime |
| Whisper | 历史离线听写环境，保留旧程序兼容 |
| ThreeJS | node_modules 内的 three 0.188.0、playwright-core 1.66.1，当前只验证模块导入 |
| Blender | 可选 x64 便携安装，运行 scripts/install-blender.ps1。固定 5.3.1，按官方 SHA256 核对，下载失败可重跑续传 |
| JINGJIAN_DATA，默认 %LOCALAPPDATA%\JingJian | 工作台数据目录。studio、demo、assets、lessons 分别可用同名小写 JSON 字段或 JINGJIAN_ 加大写字段覆盖 |

依赖检测给出按当前路径生成的命令。Python 库安装命令不包含模型权重。按 [Sherpa ONNX](https://k2-fsa.github.io/sherpa/onnx/) 或 [Kokoro](https://github.com/thewh1teagle/kokoro-onnx) 的许可与安装说明备齐模型。Resolve、FFmpeg、Node 和 Python 使用现有系统安装。FFmpeg 负责解码、切段、合成、压制、音频转换与交付，FFprobe 核对媒体信息，FFplay 用于播放。

## 下一步

1. 先把每镜的画面要求与可执行能力绑定。输出镜头时明确模板、三维或用户素材，缺能力时在用户确认前说明。当前 Three.js 只通过导入，Blender 还需安装。用固定场景对光照、材质、镜头运动和帧时间做实渲染验收。
2. 用成片音轨进行逐句听写与时间对照，单列漏读、错读、对白遮蔽。现有检测只证明库可加载且文件存在。
3. 装入长片时给出镜头边界、代表帧、声画证据和字幕来源，再用排除区间零帧回归约束成片。
4. 为后台任务保存阶段回执和已核验的输出，重启后经用户选择再恢复。禁止自动重发收费请求。

完整静态索引见 [modules.md](modules.md)。历史需求见 [plan-v4.md](plan-v4.md)，以源码和验收记录判断实际能力。

# 达芬奇原生验收与新题生产

2026-12-15　[双击启动制作](../../点我做新题.cmd) · [新题输入样例](agent-examples.json) · [任务复用证据](agent-work/acceptance.json) · [测试输出](agent-work/tests.txt)

## 独立工程验收

本机 DaVinci Resolve 21.2.1.7，本地库工程 **P2_Agent_Relink_1215**。新建时确认无时间线。实际导入对象是 F2 的两份可编辑交接包。后续第二轮内审片是已合成的 MP4，没有采用它们替代镜头与分轨。本轮未再改这两条样片。

[独立工程备份](resolve-work/P2_Agent_Relink_1215.drp) · [八张原生静帧](resolve-work/contact.jpg) · [机器验收](resolve-work/verification.json) · [隔离准备](resolve_bridge.py) · [验收器](verify_resolve_bridge.py)

| 时间线 | 画面区间，结束帧不含在内 | 音频 | 导入 → 断开 → 重连 → 重开 |
|---|---|---|---|
| Resilient | 0–150、150–330、330–540、540–720 | 三轨各 720 帧 | [7 在线](resolve-work/Resilient/evidence/before.otio) → [7 缺失](resolve-work/Resilient/evidence/offline.otio) → [7 恢复](resolve-work/Resilient/evidence/after.otio) → [7 在线](resolve-work/Resilient/evidence/reopened.otio) |
| Intermittent | 0–150、150–300、300–480、480–660 | 三轨各 660 帧 | [7 在线](resolve-work/Intermittent/evidence/before.otio) → [7 缺失](resolve-work/Intermittent/evidence/offline.otio) → [7 恢复](resolve-work/Intermittent/evidence/after.otio) → [7 在线](resolve-work/Intermittent/evidence/reopened.otio) |

两条时间线均为 1080 × 1920、30 fps。V1 有四个无字镜头，A1 旁白、A2 配乐、A3 音效从零开始。不叠加 mix.wav。重开后逐元素核对路径、摘要、片段源入点、时长、顺序和启用状态。八个中点从 Resolve 导出 1080 × 1920 的 PNG，缩至 216 × 384 和各源片中点比较，相关系数均超过 0.99。声轨已核对指向及覆盖时长，未做渲染后听审。SRT 是独立旁挂文件，未放到时间线。本轮未试验 DRP 恢复，仅核对备份内部文件和校验码。

**保留素材**　工程使用 resolve-work 下每题的 linked 文件夹。单独拷贝 DRP 不包含源媒体。迁移时将工程备份和两个 linked 文件夹按题带走。两题使用相同文件名，必须分别重连，并按内容摘要核对。

### Agent 的可复用操作

1. 先核实输入版本、CSV 切点、FCPXML 引用集合，原件只读。由 resolve_bridge.stage 生成 import、linked 两份素材和 expected.json。对已有同名但摘要不同的文件报错。
2. 原生导入由操作员或桌面 Agent 在 Resolve 中执行。此机外部 Python 未连通，使用 F6 的内置 Lua 项目 API，不改外部脚本权限。先确认项目名称、唯一 ID、空工程与本地库。每题分开建媒体夹，ImportTimelineFromFile 的 sourceClipsPath 指向该题 import，保留 30 fps 竖屏工程设置。
3. 以时间线项目的 GetMediaPoolItem 取精确集合，断开前逐个验证路径和数量。导出 before.otio。在一次性独立工程中 UnlinkClips 后导出 offline.otio。逐题 RelinkClips 指向该题 linked，导出 after.otio。不要对原工程做故障注入。
4. 保存后关闭、重开并确认工程唯一 ID 不变，导出 reopened.otio 和 DRP。逐个时间段定位中点并 ExportCurrentFrameAsStill。重新运行 `python -B -X utf8 -m pipeline.verify_resolve_bridge` 可离线复核这次结果，不会操控工程。此验收器绑定本次 F2 两题，通用轨道核对由 inspect 函数提供。

## 新题开发验收

双击「点我做新题.cmd」，选择示例或改写输入。每行依次填写英文、中文和画面短语，用半角竖线隔开。可先点「仅检查计划」，再点「制作或继续」。完成后点「打开交接目录」。可用同样的文案重试。请自行保留未制作的输入，关闭窗口前不会自动保存编辑草稿。

| 新题 | 生产 | 证据 |
|---|---|---|
| Obscure | 遮挡示意，3 镜 12 秒，360 帧 | [内审 MP4](agent-work/deliveries/4dace1237be5e4c7da63283b094b4cdb787bb1a172a1e175a4bebee680d19336/Obscure.mp4) · [FCPXML](agent-work/deliveries/4dace1237be5e4c7da63283b094b4cdb787bb1a172a1e175a4bebee680d19336/timeline.fcpxml) |
| Periodic | 节奏示意，4 镜 18 秒，540 帧 | [内审 MP4](agent-work/deliveries/05a2751d811f4ee6e3c81346c6f25b397e9e6bd61d057d01247708aa6be15696/Periodic.mp4) · [FCPXML](agent-work/deliveries/05a2751d811f4ee6e3c81346c6f25b397e9e6bd61d057d01247708aa6be15696/timeline.fcpxml) |

- 新输入按台词、中文阅读量和镜头数量编译为 F1 计划。新执行器按规则选择遮挡、周期脉冲或聚焦版式。可改词和台词，无需逐词写读音表。离线 eSpeak NG 产生音标，复用 Kokoro、字体、素材库、分轨、合成和达芬奇打包。音标生成与程序配乐只代表工程可用，仍需听审。
- 复用原执行器的节点缓存与素材校验，工作根独立放在 agent-work。节点标识含镜头编号，避免重复台词复用错误画面。任务版本包含计划、工具及实现摘要。停在第 6 项后另开进程复用 6 项，完整复跑分别复用 25/25 与 31/31。只改第 2 句中文后复用 20/25，重做该句字幕、字幕合并、合片、检查与交接。
- 两题仅用于通用入口开发测试，未当作保留的独立评测集。交接包通过本机检查，未声称已导入 Resolve。制作入口接受 2 至 8 镜结构化英文输入。目前不具备从任意一句自然语言自主编导的能力，不联网、不接正式队列、不调用真实投稿。
- [输入与调度](agent_production.py) · [桌面入口](production_desk.py) · [本地发音](local_english.py) · [图解渲染](field_scene.py) · [验收程序](accept_production.py) · [故障回归](test_production.py) · [界面预检](agent-work/desk-check.txt)


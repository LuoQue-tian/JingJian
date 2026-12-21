# F1 ｜ 本机制作规划

2026-12-15 · [打开规划页](http://127.0.0.1:18263/) · [启动脚本](Open-Planner.cmd) · [实测截图](plan-work/verification/board.png)

## 试用

1. 打开页面，服务未运行时双击 Open-Planner.cmd。可选择 Resilient、Intermittent 或自定义，修改受众、时长、费用上限和配乐方向。自定义选题需要自己填写逐镜台词、小字中文和运动说明。可增删镜头，保持镜头 ID 唯一。
2. 点「生成任务图」。每镜分别选择视觉素材与入镜音效，计划按 ID 生成依赖。点击任务可看直接上游、下游、工具、输入、交付物及失败处理。若镜长之和不等于总时长，先调整左栏的秒数。
3. 点「保存快照」。随后只改第 02 镜的画面说明，再点「生成任务图」。金边为输入发生变化的任务。比较基准是最近一次保存或重开的快照。再次保存会生成新编号，原计划保留。右上角按摘要前缀选择并重开。
4. 页面只做规划，不接收执行请求。未保存编辑会在重载、切换示例或重开时丢失。计划通过预检表示当前输入满足规划规则。实际口播时长、出片质量、审美和可执行性还要由 F2 核验。

## 实现

[规划器](planner.py) · [服务](planning.py) · [界面](planning.html) · [选题输入](briefs.json)

- 规划器将结构化输入编译为有向无环任务图。全片规格和配乐各一项，每镜 6 项，最后汇入混音、字幕、合片、审片、达芬奇交接，共 7 + 6 × 镜头数项。总片长限定 1–180 整秒，最多 24 镜。首版限定 9∶16、30 fps、英文口播和小字中文。
- 每个任务的摘要来自工具标识、输入参数、产出类型和有序上游摘要。镜头之间使用局部帧数，只有汇合节点依赖全片排序。构图变化不影响逐句音频，中文修改只传递到字幕和相关下游。这里用摘要判断输入是否相同，尚未证明缓存中的文件可以复用。
- 锁定 D5 素材记录及递归依赖，校验对象文件、内部预览范围和本地 Kokoro 模型摘要。声线样本仅作为版本参考，不拼接成新对白。未知工具价格、超出上限、非内部用途和发布目标一律阻塞。费用上限单位为人民币分。local-only-v1 只允许本地规划，外部调用 0 次，未计电费、人工和机器耗时。正费用与未知价格通过测试夹具注入，未接入付费工具。
- 服务仅监听 127.0.0.1。预览不写文件。保存时重算计划，快照以完整 SHA-256 为名写入 plan-work。同一输入和环境得到同一快照。重开时核对摘要、素材锁与当前规划结果。执行、发布、上传和外部模型调用均未开放。素材授权检查依据项目登记范围，不能代替外部权利核验。
- 用户快照与 plan-work/verification/snapshots 中的验收副本分开。规划页可跳转至 E2 工作台，F1 尚未向 E2 投递任务。E1 与 E2 的队列及达芬奇工程保持独立。

## 验收记录

[浏览器与逐镜差异](plan-work/verification/browser.json) · [120 项回归](plan-work/verification/regression.txt) · [本机与文件复核](plan-work/verification/live.json)

| 隔离快照 | 时长 | 任务 | 第 02 镜改构图 |
|---|---:|---:|---|
| [Resilient](plan-work/verification/snapshots/7736011ec011a676eae801be9148dd68e25499079e2205daf753bb95d0affa81.json) | 24 秒 | 31 | 5 项受影响，26 项输入不变 |
| [Intermittent](plan-work/verification/snapshots/59240ed2e28dea85ee7c269884bfe2aa03f4ecade819d7a8bc0dd2a5e9f72125.json) | 22 秒 | 31 | 5 项受影响，26 项输入不变 |

两个例题均独立编写，用于验证规划。Chrome 静音检查保存、切换、重开、时长错误拦截、素材锁、依赖与逐镜差异。另有 19 项规划器测试，含任务图循环、错版、缺资产、授权范围、费用、模型变化和快照篡改。没有真实审美票，验收数据不参与候选技能晋升。

在项目根目录执行以下命令可重跑测试。验收脚本只写入独立目录。

```powershell
python -B -m pipeline.verify_planner
python -B -m unittest pipeline.test_planner pipeline.test_drafts pipeline.test_jobs pipeline.test_shelf pipeline.tools.test_audio_assets pipeline.test_cut pipeline.test_revision pipeline.test_studio pipeline.test_voiceflow pipeline.tools.test_soundtrack pipeline.tools.test_speech pipeline.tools.test_prism_audio
```


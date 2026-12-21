# F2 ｜ 本地执行与断点恢复

2026-12-15 · [打开静音审片页](run-work/verification/release/Review.html) · [本地试制入口](Build-Preview.cmd) · [规划与预检](PLANNER.md)

## 样片和交接

| 选题 | 竖屏样片 | 帧数与采样 | 交接 |
|---|---|---|---|
| Resilient | [24 秒 MP4](run-work/verification/release/final/Resilient/Resilient.mp4) · [抽帧](run-work/verification/release/final/Resilient/sheet.jpg) | 720 帧，1,152,000 个采样位置 | [打包下载](run-work/verification/release/final/Resilient.zip) |
| Intermittent | [22 秒 MP4](run-work/verification/release/final/Intermittent/Intermittent.mp4) · [抽帧](run-work/verification/release/final/Intermittent/sheet.jpg) | 660 帧，1,056,000 个采样位置 | [打包下载](run-work/verification/release/final/Intermittent.zip) |

两份 MP4 均为 1080 × 1920、30 fps、48 kHz 立体声，使用本机 Kokoro 英文配音、小字中文、程序合成配乐和 D5 音效。无字动效镜头为 720 × 1280，合片时放大。预览和交接均限内部使用，真实审美评价与发音听审待完成。审片页没有自动播放。

每份 ZIP 包含 4 个无字镜头、voice、music、sfx 和 mix 四个 WAV、双语 SRT、ASS、逐句采样时间、预览片、审片单、抽帧、计划快照、回执、timeline.csv 和 timeline.fcpxml。FCPXML 引用同文件夹的四个镜头与三个分轨。解压后在新项目内导入，若媒体离线，从解压目录重新链接。字幕另行导入。已有分轨时避免叠加 mix.wav。XML 已核验文件引用和时长，未操作达芬奇原工程，未实测达芬奇导入。

## 执行边界

[执行器](executor.py) · [节点适配](film_tools.py) · [动效](film_art.py) · [音频](film_audio.py) · [测试](test_executor.py)

- 从 F1 快照重算计划、检查模型和素材依赖，再校验本机工具白名单与零费用约束。本轮只支持两份固定样片、原有英文与镜长、中文修改和已适配的构图上移。两题的发音、逐帧画面和配乐方案均为专门编写。任意新题、任意自然语言调度、自动编导、发布与付费调用未开放。
- 任务键包含 F1 输入摘要、本地实现摘要和上游任务键。逐节点核验文件存在、非空及 SHA-256。先在临时目录生成，再提交回执。中断后重新检查完整节点，未完成节点从头重跑。目录内有写锁，失败回执保留节点名、错误和恢复建议。恢复粒度是任务，不能从编码中的单帧续作。
- 缓存位于 run-work/cache，运行记录位于 run-work/runs。点击 Build-Preview.cmd 可选择两题，控制台末行输出交接目录。相同任务重复运行会检查并复用现有文件。验收专用目录为 run-work/verification/release。上一级 verification 中的调试样片有旧页眉和缺字问题，以本页链接的 release 结果为准。
- F1 页面仍只负责规划。F2 通过启动脚本或命令行执行，不向 E1、E2 登记任务。验收回退只改变隔离目录内的选题指针。

## 实测记录

[第 12 项后退出](run-work/verification/release/pause.json) · [新进程恢复](run-work/verification/release/resumed.json) · [实际复用与差异](run-work/verification/release/accept.json) · [交付核验](run-work/verification/release/delivery.json) · [133 项回归](run-work/verification/regression.txt)

| 操作 | 复用 | 实际执行与核对 |
|---|---:|---|
| Resilient 第 12 项结束后退出，再开新进程 | 12 | 继续 19 项，核对前 12 份路径一致。属于受控进程退出，未模拟突然断电 |
| 两题原计划分别重跑 | 各 31 | 0 项重建 |
| 每题单独上移第 02 镜构图 | 各 26 | 重建 board/reveal、motion/reveal、assembly、review、handoff |
| 每题单独修改第 01 镜中文 | 各 26 | 重建 caption/hook、subtitles、assembly、review、handoff |
| 损坏 Intermittent 缓存副本的第 02 镜 MP4 | 30 | 仅修复 motion/reveal，复查修复文件哈希与原文件一致 |

两题四次返工均从基础快照独立派生，核对 F1 预测和实际新建节点清单，检查局部画面像素差、四份 WAV 摘要不变，并在隔离目录选用与回退。抽帧发现过旧页眉、浅色文字对比不足、延时误隐藏首字母，修正后重新在空缓存执行。新增回忆镜头拼写回归。技术验收不能替代真实观众判断。

## 复跑

在 P2 项目根目录运行。前两条按选题执行。也可将选题名替换为已保存且符合适配范围的 F1 计划编号。加 --pause 12 可在 12 项后停下，去掉参数重开。

```powershell
python -B -m pipeline.executor Resilient
python -B -m pipeline.executor Intermittent
python -B -m pipeline.verify_execution
python -B -m unittest pipeline.test_executor pipeline.test_planner pipeline.test_drafts pipeline.test_jobs pipeline.test_shelf pipeline.tools.test_audio_assets pipeline.test_cut pipeline.test_revision pipeline.test_studio pipeline.test_voiceflow pipeline.tools.test_soundtrack pipeline.tools.test_speech pipeline.tools.test_prism_audio
python -B -m pipeline.pack_execution
```

[跨进程验收入口](verify_execution.py) · [返工与故障验证](accept_execution.py) · [打包脚本](pack_execution.py)。复跑已有验收会使用缓存，首次记录保留在 accept.json，后续热启动结果另写 repeat.json。交付目录如已存在且内容不同会停止，避免覆盖。


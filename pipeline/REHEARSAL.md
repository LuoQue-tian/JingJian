# G2 离线投稿演练 ｜ 2026-12-15

[打开草稿审查页](rehearsal-work/Review.html) · [界面截图](rehearsal-work/verification/dashboard.png) · [验收指纹](rehearsal-work/verification/final.json)

两份草稿可供本机审阅。**两题对外使用均被阻塞，G3 未启动。** 页面仅展示生成时的快照，打开页面不会运行任务。两题都没有获准使用的平台、账号、最终标题或文件版本。没有平台回执。

| 选题 | 本机草稿 | 待处理事项 | G1 来源 |
| --- | --- | --- | --- |
| Resilient · 24 秒 | [标题与简介](rehearsal-work/snapshots/cc1b3392951b761d9284290b6635a62a8a66ffa03d1e31d15fdf955bcf778573/copy.txt) · [封面](rehearsal-work/snapshots/cc1b3392951b761d9284290b6635a62a8a66ffa03d1e31d15fdf955bcf778573/Cover.svg) | [阻塞清单](rehearsal-work/snapshots/cc1b3392951b761d9284290b6635a62a8a66ffa03d1e31d15fdf955bcf778573/blockers.json) | [报告](master-work/Resilient/report.json) |
| Intermittent · 22 秒 | [标题与简介](rehearsal-work/snapshots/d66053fdb0b9794ccd07f7589b242330d07d2f2c1371212f78f341de25bf8122/copy.txt) · [封面](rehearsal-work/snapshots/d66053fdb0b9794ccd07f7589b242330d07d2f2c1371212f78f341de25bf8122/Cover.svg) | [阻塞清单](rehearsal-work/snapshots/d66053fdb0b9794ccd07f7589b242330d07d2f2c1371212f78f341de25bf8122/blockers.json) | [报告](master-work/Intermittent/report.json) |

## 草稿如何产生

- 唯一素材输入是两题 G1 报告、字幕和边缘抽帧。先校验 [G1 汇总](master-work/verification/final.json) 的固定 SHA-256，再按选题核对文件、计划和交付版本。视频只引用 G1 所记文件名与摘要，未打开或复制原片。没有重跑需要 F2 原始材料的旧阶段测试。
- 中英文台词从 G1 抽帧逐句转录，时码来自报告。四份 SRT 重建后，逐份与报告内记录的原文件 SHA-256 比对，全部相同。标题、简介和 1080 × 1920 矢量封面为新拟候选，树枝回弹和间歇信号分别对应两题。未导入外部素材。
- 草稿内容及来源共同决定版本。每版目录保留文案、双语 SRT、封面、草稿清单和阻塞清单。本机 SQLite 数据库单独存放版本关系、模拟结果和事件。操作键由版本和动作共同决定，重复请求先复核证据与附件，再复用结果。生成新版本时校验原版本，拒绝旧会话覆盖。
- 本次仅验证本机事务和文件一致性。没有接入账号、平台、正式队列或发布接口。任何真实系统的去重与远端结果核对都未经测试。模拟记录不能用于解除阻塞。

## 隔离验收

[模拟故障原始记录](rehearsal-work/verification/simulation.json) · [两题本机历史](rehearsal-work/verification/history.json) · [20 项测试](rehearsal-work/verification/tests.txt)

| 每题分别执行 | Resilient | Intermittent |
| --- | --- | --- |
| 子进程在本机事务提交前退出，重开补做 | 0 → 1 条 | 0 → 1 条 |
| 提交后、返回结果前退出，重开复用 | 1 → 1 条 | 1 → 1 条 |
| 注入一次写入异常，回滚后重试 | 0 → 1 条 | 0 → 1 条 |
| 12 次并发重复请求 | 仅 1 条 | 仅 1 条 |
| 修改标题后重新演练 | 新旧各 1 条，旧版停用 | 新旧各 1 条，旧版停用 |
| 异常拦截 | 11 / 11 | 11 / 11 |

四次子进程强制退出均记录退出码 73。11 类异常覆盖 G1 缺失或错版、视频指纹错误、伪造批准、英文字幕变更、封面变更、阻塞清单变更、模拟撤回、模拟过期、旧版复跑和旧会话覆盖。撤回和过期仅为临时负例。演练前后 G1 指纹一致。隔离浏览器检查了两题切换、封面解码、文件指纹、附件链接、本机地址和无表单页面。

## 进入 G3 前需要用户确认

1. 两题机器检查各 22 项通过、2 项提醒。视频声明了 BT.709 矩阵，原色及传递特性未完整声明。需确认色彩管理与观看效果。栏目页脚进入底部 5% 保留区，需按目标画幅判断遮挡。字幕逐句中点未越界。
2. 两题各 6 项人工验收均待确认。除色彩与遮挡，还需真人盲评构图、配色、动效和衔接，听审重音及混音，复核英文语义与译文，验证达芬奇独立工程导入和重连，确认对外用途。未计入任何合成票，默认 Skill 保持原样。
3. 两题分别记录 8 项、7 项素材。使用范围为内部预览。需补齐素材及依赖、Kokoro 模型和混合声线、字体、程序配乐、动效与文案的对外使用凭据。新增封面排版及字体也待核实。
4. 逐片确定标题、简介、封面、字幕和视频最终文件指纹。若需真实操作，还需指定平台、账号、操作范围并对当次动作明确授权。任何版本变化都要重新核对。

## 复验方式

在项目根目录使用 Python 标准库执行以下命令。最后一步使用本机 Chrome 临时配置。仅在 G2 目录中生成草稿、历史和验收文件，故障注入只发生在临时目录。复跑需要保留两份原 G1 证据。

~~~powershell
python -B -X utf8 -m pipeline.rehearsal
python -B -X utf8 -m pipeline.accept_rehearsal
python -B -X utf8 -m pipeline.test_rehearsal 2>&1 | Tee-Object -FilePath pipeline/rehearsal-work/verification/tests.txt
python -B -X utf8 -m pipeline.report_rehearsal
~~~

[草稿生成](offline_draft.py) · [本机模拟器](rehearsal.py) · [故障验收](accept_rehearsal.py) · [单元测试](test_rehearsal.py) · [汇总与页面复核](report_rehearsal.py)


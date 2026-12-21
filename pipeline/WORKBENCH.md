# E1 ｜ 本机制作工作台与异步任务

2026-12-14　[打开工作台](http://127.0.0.1:18261/) · [启动入口](Open-Studio.cmd) · [浏览器实测截图](task-work/verification/board.png) · [项目进度](../docs/video-agent/progress.md)

## 使用

服务只在本机回环地址运行，未设置开机自启。若网页没有连接，双击 Open-Studio.cmd。脚本从项目根启动 Python，已有服务时直接打开页面。也可在项目根执行 `python -B -m pipeline.taskboard --open`。前台启动的服务可用 Ctrl+C 结束。关闭浏览器只关页面，队列继续运行。

1. 在右上角选择讲解版或先提问版。点左侧字幕、时间线或镜头定位，默认静音。编辑目标始终为当前选用版，对照预览时需回到当前版才能编辑。
2. 直接调整中文、当前镜头饱和度、整片配乐与音效增益，也可从 [D4 审片台](timeline-work/Watch.html) 导出并导入 shot-notes-1。格式为“中文=替换译文”“饱和度=1.06”“配乐=-1.5 dB”“音效=-2 dB”。批注必须匹配对应 D4 原片、帧号、镜头、画面键和偏移。其他项目会跳过并计数，冲突、自由意见或错版不自动执行。
3. 点击“预览差异”，核对每项前后值，再点“提交制作”。同一项目、原片指纹、当前版本和最终参数相同会合并。关页重开可继续查询。尚未提交的草稿仅在当前页面内，切换项目、选用版本或刷新前先处理。
4. 列表显示等待、执行、当前阶段、失败信息及重试。取消在阶段边界生效，正在进行的 FFmpeg 步骤先结束。失败任务可修复依赖后重试。候选完成后点“预览”，可与原版按同帧比较，按需下载 MP4 和两种 SRT。
5. 只有“选用”才切换本工作台版本。回退恢复上一版，清单和媒体保留。两个项目的选用历史分开。原始交付索引、素材、达芬奇工程和 D5 真实评价均未改动。

## 实现与边界

[taskboard.py](taskboard.py) 使用本机 HTTP 服务，仅绑定 127.0.0.1:18261。页面从同一服务加载，写请求核对 Host、Origin、请求类型与本次启动令牌。媒体接口只接受已有任务和预设输出名，支持字节范围。未设置外部账号、远程任务、上传、发布、推送或计费模型接口。导入 JSON 仅在本地浏览器和本机进程之间处理。此版本按单用户桌面环境设计，不对本机其他账户做隔离。

[jobs.py](jobs.py) 在 task-work 下保存 queue.json、事件记录和独立媒体缓存。文件锁保证同一目录只有一个服务写入，应用内串行渲染。任务状态与项目当前版本共用原子替换的索引。重启时将未完成的运行任务重新入队，重新核验已完成步骤，取消请求不会被复活。运行进度是阶段里程碑，非预计耗时或逐帧进度。重试复用校验通过的缓存，不能从 FFmpeg 中断帧续编。

候选只读 D4 的无字幕画面、录音时标和分轨。调整声音时复用原画面流。更改字幕或单镜饱和度后需要重编码整条带字幕画面，底层镜头动画不重画。音量过高时对总混音统一留余量。所有渲染都在本机完成，不重新生成配音。源版本变化时停止接入过期项目。暂不支持任意新项目、自由文本创作指挥、跨原片迁移或回写达芬奇。

## 本机验收

| 检查 | 证据 |
| --- | --- |
| 真实异步任务 | [工作线程记录](task-work/verification/worker.json) 记录从两个 HTTP 提交合并为一个作业，经历 queued、running、ready。全片配乐目标 −1.25 dB，复用原画面流。重新打开队列后选用版仍在，回退恢复原版 |
| 失败恢复 | [集成记录](task-work/verification/verified.json) 与 [阶段日志](task-work/verification/events.jsonl) 记录从 D4 批注改译文，并调饱和度和配乐。模拟首次封装失败，第二次复用画面与音频，切换候选后拒绝旧版请求，回退后复查索引 |
| 浏览器 | [浏览器记录](task-work/verification/browser.json) 验证默认静音、控件编辑、预览、重复提交、选用与回退，读取原版和候选的已解码像素。使用真实时钟等待媒体加载。截图来自独立测试队列 |
| 全量回归 | [90 项测试](task-work/verification/regression.txt) 覆盖并发去重、参数边界、控制性中断后的重新排队、取消、损坏产物拒绝、版本历史及 D1–D5 既有逻辑。中断测试用保存的运行态模拟，没有强杀正式服务 |

测试使用 task-work/verification 和临时目录。正式工作台初始队列为空，两项目均选用原版。复测入口如下。

```powershell
python -B -m unittest pipeline.test_jobs pipeline.test_shelf pipeline.tools.test_audio_assets pipeline.test_cut pipeline.test_revision pipeline.test_studio pipeline.test_voiceflow pipeline.tools.test_soundtrack pipeline.tools.test_speech pipeline.tools.test_prism_audio
python -B -m pipeline.accept_board
python -B -m pipeline.accept_worker
python -B -m pipeline.verify_ui
```

**下一项 E2**　从当前项目创建独立草稿，持久化未提交编辑，接入 D5 素材版本选择和锁定，支持候选间逐镜差异。以刷新后草稿无损、资产不匹配阻止提交、原片保持只读、两个项目互不影响为验收条件。D5 的真实偏好与候选技能晋升保持待评。


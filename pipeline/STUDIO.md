# Spect 制作与审片 ｜ D2

> 当前版本为 [项目计划 4.0](../docs/video-agent/plan-v4.md) · [完成进度](../docs/video-agent/progress.md) · [交互架构](../docs/video-agent/architecture-v4/studio.html)。下文保留原始阶段设计与当时的验收记录。

[打开本地审片台](studio-work/Review.html) · [12 帧预览](studio-work/proof.jpg) · [达芬奇桌面操作](../skills/davinci-resolve-desktop/SKILL.md) · [阶段路线](../docs/video-agent/production-v3.md)

本轮沿用 75 秒精剪版的分镜与素材，使用 Kokoro 英文配音、主英文和辅助中文。输出独立保存在 pipeline/studio-work。原达芬奇工程和实机导出保留原状。新片使用精剪源时间轴，达芬奇内的四帧修改只在原工程和实机交付中。

## 入口与交付

在 P2 的 agent-video-editor 根目录执行。依赖本机 Python 3.11、NumPy、SciPy、Pillow、FFmpeg、系统字体及已有 D1 配音环境。输入是 production/fine/story.json，逐行给出时间、英文、中文、音标、语速。默认不允许新增合成，工作流没有远程计费接口。DSH 的开发调用另按账号计量。本轮声音工具由 deepseek-account 下的 deepseek-flash 完成。

```powershell
python -B -m pipeline.studio
python -B -m pipeline.accept_studio
python -B -m unittest pipeline.test_studio pipeline.test_voiceflow pipeline.tools.test_speech pipeline.tools.test_soundtrack
```

第一条校验输入和缓存，缺失时按需生成，交付后更新 Review.html。第二条以默认配置预热完毕为前提，对比 6 次运行的产物哈希，测试变体不会替换当前交付。第三条是独立单元测试。只刷新审片页可执行 python -B -m pipeline.review。

- 审片页直接在本机浏览器打开，和同目录媒体一起保留。默认静音。支持检索双语、点句、步进、循环、按帧写意见、导出 JSON 与下载字幕及分轨。每条意见携带帧号、时码、片段起点和句号索引，文件绑定视频哈希。浏览器对本地文件存储支持不同，跨设备留档用导出功能。帧号按 30 fps 媒体时钟计算，精确验收仍用解码和达芬奇。
- 最新成片与依赖路径见 [latest-delivery.json](studio-work/latest-delivery.json)，图像与声音分别在 picture 和 mix，delivery 只封装。片段编号是动画起始帧，18 段渲染缓存与达芬奇中 16 个剪辑范围分别管理。原始 18 段从已验收缓存按 seed.json 逐文件核对；缺失或校验失败时调用 director.render。复拼无字画面与原片 clean.mp4 的 SHA-256 相同。
- 每步记录输入、哈希和本地生成费用，临时目录写完后最后提交 receipt.json。失败通过 state.json 和 events.jsonl 定位。再次执行会核验哈希，跳过完好节点并恢复缺损产物。换回原参数能回到原版。可用 --until mix 或 --until motion 检查中间结果。
- 切换声线用 --provider sapi，当前模板第 1 句自动用 1.37 倍速。更换文案用 --story 路径，允许合成一条新录音可加 --max-new 1。配乐增益示例为 --music-db -1.5，音效为 --sfx-db -2，单段饱和度为 --grade 1020=1.12。手动更改渲染器算法后需同步更新各阶段版本键。

## 本机验收 ｜ 2026-12-14

32 项测试通过，另有 [实片回归记录](studio-work/regression.json)。所有变体新增录音均为 0。下表按实际比较的终点记录变更。

| 试验 | 比较到 | 内容变化 | 复用节点 |
| --- | --- | --- | --- |
| 同参重跑 | 成片 | 无 | 24 / 24 |
| 只换首句中文 | 拼接 | 字幕 | 21 / 22 |
| 第 1020 帧起的片段饱和度调至 1.12 | 拼接 | 该段及拼接 | 20 / 22 |
| 配乐降低 1.5 dB | 成片 | 混音与封装 | 22 / 24 |
| 换 Zira | 拼接 | 时标字幕与混音 | 20 / 22 |
| 恢复默认 | 成片 | 无 | 24 / 24 |

实际输出 1080 × 1920、30 fps、2250 帧、75 秒、48 kHz 双声道。技能脚本检查解码、帧数、采样率和时长通过。12 个时间点抽帧目检。浏览器检查了静音加载、检索、片段和字幕定位、逐帧前后、标注增删回跳和末帧边界。

当前边界为固定故事、固定时长和原始视觉脚本。字幕或画面更改后交付需要重编码整条带字幕画面，单段调色只节省动画生成。改动共用绘制源会保守失效所有片段。音效仍引用已有列车素材。审片页只记录意见，不执行渲染或写入达芬奇。

下一阶段把审片记录转成可预览的修改清单，通过成片哈希防止意见错投。先接入字幕修订和单段画面参数，再按实际视觉差异归纳字形动效、配色和速度曲线的审美技能。换题复测之后开放工作台中的任务提交和回滚。

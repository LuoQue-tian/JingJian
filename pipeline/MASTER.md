# G1 ｜ 离线母版检查

2026-12-15 · [打开本机检查页](master-work/Review.html) · [界面实测](master-work/verification/dashboard.png) · [汇总和证据指纹](master-work/verification/final.json)

**两份 F2 内审片均通过机器技术检查并附两项提醒。对外使用保持阻塞。** 现有锁定记录只支持内部预览，未核实对外用途。真人审美评价、语义与听感、色彩观感、达芬奇实际导入和权利确认均为待办。没有登录或调用平台。

## 两份交接包

| 项目 | [Resilient 明细](master-work/Resilient/report.json) | [Intermittent 明细](master-work/Intermittent/report.json) |
|---|---:|---:|
| MP4 解码帧数与时长 | 720 帧 · 24 秒 | 660 帧 · 22 秒 |
| 机器检查 | 22 项通过，2 项提醒 | 22 项通过，2 项提醒 |
| ZIP 内容 | 18 份文件摘要、回执与计划 | 18 份文件摘要、回执与计划 |
| 逐句时标与字形 | 4 句 | 4 句 |
| 成片综合响度 | −19.70 LUFS | −19.42 LUFS |
| 成片真峰值 | −2.67 dBTP | −2.85 dBTP |
| 成片响度范围 | 10.5 LU | 12.6 LU |
| AAC 解码与 WAV 混音相关系数 | 0.999858 | 0.999763 |
| 分轨求和与混音最大差 | 1 个 PCM16 量化单位 | 1 个 PCM16 量化单位 |
| 内部预览素材记录，含依赖 | 8 | 7 |

两条片均为 1080 × 1920、30 fps、H.264、AAC 48 kHz 双声道。成片的颜色矩阵为 BT.709。交接时间线分别包含四个 720 × 1280 无字镜头和三条独立音轨。CSV 的帧区间、XML 的剪辑时间、文件引用、音频通道和轨道连接已核对。SRT 独立交付。

### 两项提醒

1. **色彩标记**　两条视频流均未完整声明色彩原色和传递特性。保留原文件，后续根据实际输出色彩管理确认。不要仅凭矩阵名称直接改标签。
2. **底部页脚**　八句中点的字幕字形都在内部 5% 边距内。底部栏目文字进入底部 5% 的保留带，可能被目标界面遮挡。顶部 5% 在八个采样点均未触发提醒。复核时先看 [Resilient 字幕图](master-work/Resilient/captions.jpg) 和 [Intermittent 字幕图](master-work/Intermittent/captions.jpg) 的黄色边界，再决定是否移动页脚。

[Resilient 首尾四帧](master-work/Resilient/edges.jpg) · [Intermittent 首尾四帧](master-work/Intermittent/edges.jpg)。两片首尾为深色淡入淡出，向内 15 帧均有内容。最长连续暗场各 2 帧。实际阅读和观看节奏仍需人工判断。

## 核验方法与适用范围

- 仅支持已登记的两份 F2 ZIP。先复制到临时目录，验证包摘要与 CRC，核对归档路径、逐文件摘要、原计划及回执。错误包不展开。所有测试修改只发生在独立副本，退出后临时目录清理。
- FFprobe 读取实际解码帧数、起点与时长。FFmpeg 解码成片，按 180 × 320 灰度扫描。最长连续暗帧达到 15 帧或连续近静止达到 30 对相邻帧时提示复核。该筛查有可能漏掉局部异常。
- 读取三份 PCM16 分轨和混音，逐采样求和，允许 2 个量化单位的舍入差。测量成片与原混音的输入综合响度、真峰值和响度范围。未修改增益，未设平台响度目标。口播时间窗检出非静音数据，不能证明读音和语义正确。
- 用 F2 采样表核对英文、中文字幕原文和时标。用 ASS 位置与逐句中点实际渲染遮罩检查字形范围，画幅四边预留 5%，再核对成片亮字覆盖。内部阈值只用于本轮固定样式，不是任何平台的规则。详见 [音视频测量](master_av.py) 和 [母版检查](master_qc.py)。
- 逐项核对锁定素材、递归依赖、来源文件和模型摘要，记录当前本地混合声线、代码与字体文件。代码来源和文件哈希只能支持追溯。素材、语音模型与声线、字体、程序配乐、动效及文案仍需对应的对外使用凭据。

## 故障与保护证据

[Resilient 故障副本](master-work/verification/Resilient-faults.json) · [Intermittent 故障副本](master-work/verification/Intermittent-faults.json) · [保护项与工具摘要](master-work/verification/faults.json)

每题分别模拟缺少音效分轨、媒体引用丢失、连接轨重复、ASS 锚点合规但字形越界、中文字幕漏掉句首、镜头指纹不符、越出内部用途、声线错版及 MP4 丢失 AAC。18 次单项试验均被拦截。再对每题合并四种缺陷，均同时报告清单、XML、媒体流、音效、混音重构、成片声音测量和字幕安全区七项异常。

[166 项回归](master-work/verification/regression.txt) · [边距提示修订后再次运行 15 项 G1 测试](master-work/verification/recheck.txt) · [验收脚本](accept_master.py) · [报告生成](report_master.py)。检查前后比对 F3 已登记的 12 个保护项，并复核 F2 的原始交付目录。原片、F2 包、正式队列、选用指针和技能相关文件均未改变。未操作达芬奇工程。

## 后续

**可直接离线推进 G2**　依据 G1 结果生成本机投稿草稿、附件与缺口清单。以模拟回执检验缺证据阻塞、错版拦截、重复操作与失败恢复。只在本机演练，不调用平台，不生成外发许可。

**必须人工确认**　英文语义、口播与混音听感、画面审美、页脚遮挡及实际色彩管理。另需核实达芬奇在独立工程里的导入与重连，以及素材和成片的用途凭据。真实登录或发布另需明确的账号、平台、标题、文件指纹和当次授权。缺失时保持阻塞。人工盲评未满足，候选 Skill 仍不晋升。

## 复跑

在 P2 项目根目录使用 PowerShell。验收页从磁盘直接打开，默认静音。G1 只更新 master-work 下的检查数据。

```powershell
python -B -X utf8 -m pipeline.master_qc
python -B -X utf8 -m pipeline.accept_master
python -B -m unittest pipeline.test_master pipeline.test_roles pipeline.test_executor pipeline.test_planner pipeline.test_drafts pipeline.test_jobs pipeline.test_shelf pipeline.tools.test_audio_assets pipeline.test_cut pipeline.test_revision pipeline.test_studio pipeline.test_voiceflow pipeline.tools.test_soundtrack pipeline.tools.test_speech pipeline.tools.test_prism_audio 2>&1 | Tee-Object -FilePath pipeline/master-work/verification/regression.txt; if($LASTEXITCODE -ne 0){exit 1}
python -B -m unittest pipeline.test_master 2>&1 | Tee-Object -FilePath pipeline/master-work/verification/recheck.txt
python -B -X utf8 -m pipeline.report_master
```


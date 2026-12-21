# D4 · 可变时长时间线与第二个选题

2026-12-14　[双版审片](timeline-work/Watch.html) · [讲解版](timeline-work/deliver/81fd2b26893c1d7a9c78/episode.mp4) · [先提问版](timeline-work/deliver/c077bbf4f5e2399ad284/episode.mp4) · [机器验收](timeline-work/acceptance.json)

## 本轮结果

同一套时间线编译和交付程序读三份项目描述。光线通过磨砂玻璃，翅膀的细节消失。讲解版从这个变化引出 translucent，接着拆分词根、比较两块玻璃。短版先提问，再演示和揭晓。短版复用已有录音和可用画面，重新安排触发点与片尾。两个版本用于比较叙事顺序，还没有观众偏好或学习效果数据。

| 项目文件 | 画面长度 | 内容 | 已验证 |
| --- | --- | --- | --- |
| [lantern.json](lantern.json) | 993 帧，33.1 秒 | 6 镜，11 句，讲解和拆词 | [抽帧](timeline-work/lantern.jpg) · [交付索引](timeline-work/lantern-latest.json) · 复跑 11/11 命中 |
| [quiz.json](quiz.json) | 708 帧，23.6 秒 | 4 镜，8 句，先看题 | [抽帧](timeline-work/quiz.jpg) · [交付索引](timeline-work/quiz-latest.json) · 复跑 9/9 命中 |
| [spect.json](spect.json) | 2250 帧，75 秒 | 18 段渲染、26 句、两条各 16 段的剪辑范围 | [时间线](timeline-work/spect-timeline.json) · 复跑 20/20 命中 |

两部新片为 1080 × 1920、30 fps、48 kHz 立体声。FFprobe 计帧与时长验证通过。FFmpeg EBU R128 扫描所得讲解版综合响度 −17.4 LUFS、真峰值 −2.8 dBTP，提问版 −17.3 LUFS、−2.6 dBTP。三份项目均逐采样验证总混音等于人声、音乐与音效分轨之和。新片没有在达芬奇中精剪，没有进行真人听审。默认静音，无自动播放。

旧片由 [原建线脚本](../production/fine/resolve/P2_Spect_75.lua) 读取 cuts，保留 clean 与 fine 两组区间。第七段从 1009 帧提前到 1005 帧，使用 Ribbon26，1031 帧接回。没有启动 Resolve 或调用写工程操作。以旧片通过验收的分段缓存重新拼接无字画面，重算语音任务标识和三份字幕，均与原参考相符。最终音轨和交付文件经摘要核验后复用。D3 默认交付及原工程保持原状。

## 模块边界

- [cut.py](cut.py) 从镜头 ID、时长、画面描述、镜内录音和拟音偏移生成连续时间线。帧率用分子分母，时段左闭右开，从绝对帧换算采样，避免逐镜累积舍入误差。重复 ID、越界、转场余量不足、锁定点错位均明确报错。
- [picture.py](picture.py) 负责片段生成或原片引用、转场和拼接。[nocturne.py](nocturne.py) 按时间直接绘制飞蛾的双翼、触须、磨砂层、文字与月面。转场在新镜头的开头取上一个镜头的延伸画面，画面键包含前镜引用。普通硬切不依赖前镜。
- [episode.py](episode.py) 读取编译结果，走 D1 离线语音、字幕、分轨、画面和封装。默认不允许新增语音。通过 DSH 账号通道开发的 [prism_audio.py](tools/prism_audio.py) 按实际样点数生成乐声、振翅、玻璃、泛音与提示音。所有合成与渲染均在本机执行，模型开发额度另计。
- [watch.py](watch.py) 用两份已交付清单生成离线审片页。每条批注携带项目、成片 SHA-256、镜头 ID、镜内帧、画面键与原始帧号。同名镜头改动会提示复核，缺失位置明确提示。页面切换用于看样，不会切换主交付。D4 导出的 shot-notes-1 尚未接入 D3 的自动修改命令。
- [test_cut.py](test_cut.py) 和 [accept_cut.py](accept_cut.py) 分别检查编译规则与真实媒体。启动主入口时锁住 D4 写入目录。取消后重跑会检查文件哈希，已完成的节点可复用。

## 返工实测

| 操作 | 结果 |
| --- | --- |
| 开头由 Can you see the moth? 换成 Do you see the moth? | 在内存副本替换英文与音标，11 条仅 1 条新增合成，其余 10 条复用，画面依赖无变化 |
| 缩短第一句话的窗口 | 返回 retime，报告超时 42,358 个采样点，未截断语音 |
| 固定片尾后延长 15 帧 | 拒绝编译并报告差额 15 帧 |
| 插入 45 帧 | 镜头内部位置不变，第 244 帧映射到第 289 帧。删除目标或裁掉对应位置时拒绝自动套用 |
| 修改 veil 的画面描述 | 依赖检查指出需更新 veil 与使用其尾部的 word，其他镜头不变 |
| 在浏览器切换两个版本 | 第 244 帧跳到第 448 帧再返回原位，短版缺失的镜头提示并回到片头，逐帧步进通过 |

## 复跑

在 agent-video-editor 根目录执行。示例项目已带人工标注的英文音标。新句子必须同步修订音标。首次空缓存运行可按实际缺少的录音设置 --max-new，原片回编另需已验收的媒体和版本档案。

```powershell
python -B -m pipeline.cut pipeline/quiz.json --compare pipeline/lantern.json
python -B -m pipeline.episode pipeline/lantern.json pipeline/quiz.json pipeline/spect.json
python -B -m pipeline.watch
python -B -m pipeline.accept_cut
python -B -m unittest pipeline.test_cut pipeline.test_revision pipeline.test_studio pipeline.test_voiceflow pipeline.tools.test_soundtrack pipeline.tools.test_speech pipeline.tools.test_prism_audio
```

运行验收脚本最多允许新增一条本地对照录音。实测共 59 项单元测试通过。当前只验证 30 fps 竖片媒体交付，分数帧率只做过时标单测。两种新片共用手写的场景提供器，制作其他画风仍需编写或接入画面工具。D5 优先把飞蛾、月面、磨砂玻璃、振翅与声线提取为可追溯的独立资产，用同一段口播做运动曲线单变量对照。


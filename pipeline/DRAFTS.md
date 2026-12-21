# E2 ｜ 草稿与逐镜对照

2026-12-15 · [打开本机工作台](http://127.0.0.1:18262/) · [启动脚本](Open-Drafts.cmd) · [浏览器实测图](draft-work/verification/board.png)

## 试剪一版

1. 双击 Open-Drafts.cmd，保留新启动的服务窗口。选讲解版或提问版。左上输入草稿名，点「新建」。草稿以当时的工作版本为底版，后面选用别的版本不会重写它。
2. 选镜头、原句，改小字中文或单镜饱和度。配乐与音效的 dB 值作用于全片。停止编辑约 350 毫秒后自动保存，以右上「已保存」和修订号为准。刷新后恢复上次选中的项目和草稿。空字幕可以暂存，生成前必须补齐。
3. 每个镜头可选一个右上角图形、一个入镜音效。选「不添加」可移除继承的元素。图形预览是第一帧，渲染时按图集播放并淡入淡出。音效从镜头开头加入，超长部分在镜尾淡出。默认静音，只有点「试听」才播放音效。
4. 「查看差异」核对底版、改动与依赖，点「生成候选」。可取消、重试并下载 MP4 或中英文 SRT。相同底版与配置再次提交复用原任务。草稿会继续自动保存，已提交任务保留当时的参数。
5. 「对照」先比较候选与底版，也可直接选 A、B 两个候选。A 属于当前项目，B 可以跨版。按镜头 ID 和镜内偏移定位，拖动或逐帧检查。缺镜隐藏 B，裁短停在末帧，镜头来源变化提示复核。输出是已渲染画面，尚未提交的修改只显示在右侧。
6. 「选用」只切换 E2 当前版。「回退」恢复上一次工作版本。想沿用新版本继续改，请在选用后另建草稿。多标签同时修改同一份草稿时，旧修订不能覆盖新修订。先复制有用的改动，刷新读取磁盘版本，再决定是否另建。

## 边界与实现

- [草稿与合成](drafts.py) 继承 [E1 任务引擎](jobs.py)，[本机服务](desk.py) 只监听 127.0.0.1，拒绝跨源写入。草稿、队列、事件与候选在 draft-work 下。E1 的 task-work、D4 原片与达芬奇工程不参与写入。验收副本另存于 draft-work/verification，启动工作台时不会把演示任务塞进列表。
- [素材库](../production/assets/Studio.html) 现有 12 项。E2 支持飞蛾、翅膀、月面、红围巾和 4 个音效。背景、纹理和两条声线样本保留在库中。素材用于内部预览。每项锁定记录摘要和依赖，飞蛾自动带入翅膀。版本不符时先核对原素材，禁止静默改用其他版本。
- 当前项目限定为 D4 两个版本。没有新增任意题材编导、自由摆位、声线合成或真实审美评价。D4 的审片批注导入仍由 [E1](WORKBENCH.md) 提供。两套工作区互相隔离。
- 尚未保存的输入在当前标签页暂存。服务中断后可重开，磁盘修订优先。若浏览器已清理会话数据，尚未落盘的输入可能丢失。请以「已保存」为准。

## 验收与复跑

[真实渲染](draft-work/verification/accept.json) · [浏览器记录](draft-work/verification/browser.json) · [101 项回归](draft-work/verification/regression.txt) · [本机复核](draft-work/verification/live.json)

提问版用同一句中文生成两份工程样本。第二份增加飞蛾和振翅声。0.5 秒处右上角 210 × 150 像素区域的 RGB 平均绝对差为 12.85，随后 150 毫秒的 16 位音频采样平均绝对差为 35.89。该检查用于证明成片发生了可测变化，审美优劣仍待人工评价。

Chrome 静音解码两个 1080 × 1920 候选，抽查第 34 帧像素差异、自动保存与重开、锁定、提交去重、选用及回退。跨版用讲解版 244 帧匹配提问版 448 帧，word 镜头验证缺失。两版共享镜头原本等长，裁短分支只在验收页面内临时模拟。

在项目根目录依次执行，浏览器检查依赖前一步的候选。复跑会更新验收记录并新增测试草稿，不动正式队列。

```powershell
python -B -m pipeline.accept_drafts
python -B -m pipeline.verify_desk
python -B -m unittest pipeline.test_drafts pipeline.test_jobs pipeline.test_shelf pipeline.tools.test_audio_assets pipeline.test_cut pipeline.test_revision pipeline.test_studio pipeline.test_voiceflow pipeline.tools.test_soundtrack pipeline.tools.test_speech pipeline.tools.test_prism_audio
```


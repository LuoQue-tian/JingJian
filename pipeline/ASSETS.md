# D5 ｜ 可复用素材与审美试验

2026-12-14　[审美对照](../production/assets/Studio.html) · [素材库](../production/assets/Studio.html#assets) · [四组实测](../production/assets/lab/tests.json) · [候选技能](../skills/shot-style-review/SKILL.md)

**工程验收通过，审美评价待收集。** 资产和试验都在 P2 本机运行。页面打开后默认静音，点击播放即可同步查看。左右顺序在浏览器首次访问时随机分配，全部作答后才可揭示参数。记录只写入当前浏览器，导出 JSON 可用于复核。没有提交到外部服务，没有写入达芬奇，也没有更改 D3、D4 的成片。

## 资产与来源

[版本目录](../production/assets/catalog.json) 保存 12 项，图像或 WAV 由 SHA-256 定位。每项有 ID、来源路径和摘要、检索标签、版本、适用范围、制作参数。原始素材与派生预览分开保存。图集以镜头内时间选择姿态，锚点位于单帧局部坐标。首次入库均标为内部预览。项目使用范围不等于对外发布许可。

| 类型 | 已入库 | 本轮用途 |
| --- | --- | --- |
| 角色与部件 | character.moth@1、part.wing@1 | 20 个姿态，每格 570 × 340，胸部为对齐基准。翅纹在玻璃后运动，也作为织纹复用 |
| 背景、纹理与道具 | scene.night@1、texture.frost@1、prop.moon@1、prop.scarf@1 | 夜景、月面、磨砂遮罩和 840 帧围巾图集。新试验直接读取入库媒体 |
| 拟音 | sfx.wing@1、sfx.glass@1、sfx.glow@1、sfx.chime@1 | 原程序化拟音模块独立生成，固定随机种子。玻璃与放大镜试验分别调用玻璃轻触与暖光音色 |
| 声线 | voice.kokoro@1、voice.zira@1 | 从历史人声文件截取 56.22–64.39 秒的同三句共 8.17 秒。保存合成参数和来源，不克隆声音，不新增 TTS |

源文件在 [shelf.py](shelf.py)、[audio_assets.py](tools/audio_assets.py)。素材引用以完整版本为准。select 递归展开依赖，resolve 校验记录哈希与文件摘要。内容或锚点变化须创建新版本，原锁定引用保留。重新生成前会检查原有版本，同名不同内容拒绝覆盖。新增版本需要同时维护历史数据与新 ID。当前不提供自动版权核验、跨设备同步或用户歌曲批量入库。

## 把主观判断与技术检查分开

采用 720 × 1280、30 fps 的短片预览，四组均无新旁白。玻璃三组各 168 帧，放大镜 204 帧。玻璃三组共享同一基准片，因此共编码 6 段独立视频。每一组都使用相同的 AAC 音频包，合成前的字幕区域逐帧相同。左右画面并排编码到 1440 × 1280 的同一个文件，用单一播放器驱动两块画布，避免两个播放器随时间偏移。

| 编号 | 题材 | 唯一变量 | 真实改变的画面帧 |
| --- | --- | --- | --- |
| 01 | translucent | 玻璃匀速或五次缓入缓出 | 96 帧，首尾相同 |
| 02 | translucent | 主体居中或上移 57 像素 | 168 帧 |
| 03 | translucent | 翅膀原色或旋转色相 | 168 帧 |
| 04 | inspect | 放大镜匀速或五次缓入缓出 | 108 帧，首尾相同 |

上述数字来自原始画面摘要，不能代替用户对美感、辨认度或理解速度的判断。声线试听也只便于比较已有成片，首尾之外的语速没有重新匹配。页面不自动写入剪辑偏好。

## 复跑与反馈

在项目根目录执行。前两项用于核验和检索。build、lab、gallery 按顺序重建；源文件变动先检查版本与兼容性。

```powershell
python -B -m pipeline.shelf audit
python -B -m pipeline.shelf search 玻璃
python -B -m pipeline.shelf build
python -B -m pipeline.lab
python -B -m pipeline.gallery
python -B -m pipeline.feedback
python -B -m unittest pipeline.test_shelf pipeline.tools.test_audio_assets pipeline.test_cut pipeline.test_revision pipeline.test_studio pipeline.test_voiceflow pipeline.tools.test_soundtrack pipeline.tools.test_speech pipeline.tools.test_prism_audio
```

汇总时向 pipeline.feedback 传入一个或多个导出的 JSON 文件。可用 --output 指定尚不存在的报告路径。验证浏览器会话、套件版本、素材哈希、左右顺序、帧号和选择。同一份重复导出只计一次，冲突版本拒绝混用。无导入文件时报告 no-evidence。仅当两题的速度判断有相同的严格多数才显示候选，任何结果都不自动晋升。结果按会话统计，无法证明独立观众人数。

**验收**　79 项单元与集成测试通过。重复入库目录摘要一致，12 项来源无漂移。浏览器隔离副本验证静音加载、筛选搜索、详情、四项模拟提交和揭示锁定，测试意见不计入真实偏好。全局默认技能未改。后续工作包括跨题复测构图与色彩、审片意见与任务服务衔接、工作台版本和任务恢复。


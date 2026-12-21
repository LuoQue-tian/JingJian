# F3 ｜ 角色分派、镜头返工与盲评

2026-12-15 · [本机盲评页](role-work/Review.html) · [界面实测](role-work/verification/screen.png) · [两条完整样片](run-work/verification/release/Review.html)

本轮新增一份用户交来的完整导出。八组选择已核对，按直接反馈试制。独立盲评核实仍待完成。[打开第二轮样片对照](../../点我看新版.html) · [观众反馈与改动](VIEWER.md) · [第二轮技术记录](viewer-work/verification.json)

**初验结论**　两份 F2 交付包通过本地工程核验。四类审美对照均保留两版，未导入经核实的真人评价，候选 Skill 未晋升。原版、达芬奇原工程、正式队列和默认配置未修改。

## 先看，再决定

1. 在 Chrome 或 Edge 打开本机盲评页。每题四组，每组 3–4 秒。默认静音，左右位置由浏览器随机安排。盲评结束前避免打开完整样片、技术报告或对照参数。
2. 每组从头播放完，再暂停到做决定的帧，选择 A、B 或无差异，写下原因。切过镜头边界时，右栏同步显示镜头 ID、镜内帧和疑似故障的影响范围。右栏只给返工建议。
3. 全部八组作答后锁定记录，才显示左右参数。点「导出待核实评价」保存本机 JSON。页面只在当前浏览器保留本轮进度。另一位评审请使用独立浏览器配置。导出文件不会自动提交或修改 Skill。
4. 记录核实需要人工确认来源、盲评过程和同一评审是否重复。浏览器自己无法证明操作者身份。技术人员和已看过原版的评审应说明此前接触情况，避免误当作独立盲评。

## 需要人工确认

| 事项 | 待确认内容 | 暂未确认时 |
|---|---|---|
| 审美 | 两题中构图、配色、运动和衔接的偏好、理由、决定帧。评后复查切点前一帧是否有文字重影 | 保留双方，四类规则均不晋升 |
| 口播 | 英文词根、例句、发音、重音和人声与配乐的平衡 | 技术合格不等于听感认可 |
| 达芬奇 | 后续是否允许在独立空白工程导入 FCPXML，复核 4 个镜头与 3 个分轨。原工程保持不变 | 当前只核验交接文件，未实测导入 |
| 技能变更 | 复测后另行审查证据、适用题材、退化样例和回退版本 | 即便两题同向多数，脚本也只能交给人复核 |

上述事项不阻塞下一阶段的本地技术检查。当前没有外部调用、上传、投稿或付费授权。

## F3.1　角色和技术证据

[角色模块](roles.py) · [两份角色报告](role-work/verification/roles.json) · [故障记录](role-work/verification/faults.json) · [拦截记录](role-work/verification/denied.json)

角色是本机程序中权限分开的处理函数。导演读取台词、运动意图与素材锁。执行角色核对工具和预算。技术角色检查交付、镜头和下游节点。审美角色只保留对照与风险。技能评审只读取候选状态。没有独立远程模型进程。

- 用固定 ZIP 摘要和原 F1 快照校验来源。两个项目各比对 18 个交付文件，故障只注入临时副本。故障定位建议先核对或重取交付副本，不凭单个坏文件断言原渲染失败。
- 损坏 02-reveal.mp4 后定位 motion/reveal。将第 3 句中文时间戳偏移后，按可信时标定位 caption/roots。Resilient 的 roots 从原片第 330 帧开始，Intermittent 从第 300 帧开始。帧号从 0 起，结束位置不含末界。
- 每题拦截 47 个越权、错版或非法请求。角色不能扩大预算、写正式指针、上传、推送、发布、直接晋升、调用任意工具或自动改用 API Key。

## F3.2　按需分派

[事件路由](role_router.py) · [16 条调用轨迹](role-work/verification/dispatch.json)

只检查镜头意图时只读取导演记录。已有准确帧号的技术问题直接给技术角色。审美对照先查交付，再读镜头意图，最后保留两版。过渡需读取前后两镜。损坏第三镜后，事件停在技术检查，没有启动审美评审。另验证 8 个越权或错版事件被拒绝。

通用部分为哈希、镜头映射、依赖追踪、权限检查和证据汇总。发音、动效和配乐实现仍限 F2 两题。新题缺发音与镜头适配时报告缺口。DSH 只记录 deepseek-account 这个预期入口，没有探测账号或发起调用。授权、报价、账号可用证据均未取得，费用保留未知，禁止自动回退。本次实测外部调用为零。

## F3.3　四类候选与反例

[对照生成](blind_studies.py) · [套件版本与来源](role-work/studies/suite.json) · [评审逻辑](skill_gate.py) · [真人评价状态](role-work/verification/assessment.json) · [合成票隔离](role-work/verification/synthetic-check.json)

每个对照绑定原 ZIP、计划摘要、候选 Skill、试验代码、视频摘要、局部帧范围与反例。左右画面由同一视频时钟驱动，共用 F2 混音。基准按 F2 绘制代码和素材锁重绘，字幕区使用同一原片解码结果。原始画面对照在编码前比较。双画面合成后重新压缩，不能将压缩偏差解释成用户偏好。

| 变量 | 两题共同对照 | 反例检查 |
|---|---|---|
| 构图 | 原位置与主体上移 50 个源像素 | 页眉干扰和安全区 |
| 配色 | 暖白字与薄荷色字，仅改字形着色 | 蓝底对比度，未做等亮度校准 |
| 运动 | 原逐字进度与五次缓入缓出，端点固定 | 中段过快与末尾漏读 |
| 衔接 | 原镜间淡变与切点前后各 8 帧叠化 | 两题切点前一帧可观察到文字交叠，原片帧 329 和 299。技术观察不计票 |

评审输入按套件、试验摘要、会话、顺序、帧号、完整播放、理由与选择核验。测试票会被拒绝。浏览器导出默认处于待核实状态。同一会话重复导出只保留一份，冲突则隔离。只有另行提供与版本、会话和导出摘要绑定的独立人工核实记录后才计入。确认文件是人工信任边界，程序不能独立鉴别人类身份。

每类候选均要求两题分别获得严格多数并通过反例检查。无票、冲突、结果不同向、反例退化或复测缺失均保留现状。两题都来自英语词汇题材，结果不外推至武侠或其他类型。此阶段没有自动晋升写入接口。

## 评价导入与独立复核

从项目根目录执行 `python -B -X utf8 -m pipeline.skill_gate 评价文件.json` 可查看待核实的 session 和规范化内容摘要。只打印结果。原导出留在本机，不改写验收用空白记录。

人工确认证据由独立复核者保管，不由盲评页生成。只有明确完成核实后才使用 `--confirmation 复核文件.json`。该文件的 version 与 skill 须等于评审输出的套件及候选摘要。sessions 按会话编号索引，记录 export 摘要、verifiedHuman、blind、witness 和匿名 reviewer 标识。counterexamples 按变量英文名索引，记录 state、reason 及套件顺序的 pairs 摘要。出现退化填 regression，证据缺失保持 pending。复核通过的 checked 状态需要理由及两题试验摘要。不要把测试记录改写成人工结果。

## 复跑

从项目根目录执行以下命令。评审页的浏览器试验使用临时配置，合成选择不会进入真人汇总。重建前保留个人导出的 JSON。验收报告单独描述空白真人输入状态。

```powershell
python -B -m pipeline.blind_studies
python -B -m pipeline.accept_roles
python -B -m pipeline.role_router --verify
python -B -m pipeline.verify_roles
python -B -X utf8 -m pipeline.skill_gate
python -B -m unittest pipeline.test_roles pipeline.test_executor pipeline.test_planner pipeline.test_drafts pipeline.test_jobs pipeline.test_shelf pipeline.tools.test_audio_assets pipeline.test_cut pipeline.test_revision pipeline.test_studio pipeline.test_voiceflow pipeline.tools.test_soundtrack pipeline.tools.test_speech pipeline.tools.test_prism_audio
```

[自动验收](accept_roles.py) · [浏览器检查](role-work/verification/browser.json) · [保护项与反例](role-work/verification/verified.json) · [151 项回归](role-work/verification/regression.txt) · [最终复核](role-work/verification/final.json)


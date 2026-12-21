# 阶段 D1 · 离线配音工作流

在 agent-video-editor 根目录执行。系统要求沿用原片的 Python 3.11、NumPy、SciPy、本机 Kokoro 模型，以及 Zira 和 pywin32。Kokoro 以 IPA 发音，改词需同步修改音标。Zira 的 rate 是近似值。

```powershell
python -B -m pipeline.voiceflow plan --provider kokoro
python -B -m pipeline.voiceflow execute --provider kokoro --max-new 0
python -B -m pipeline.voiceflow execute --provider sapi --speed 1=1.37 --max-new 0
python -B -m unittest pipeline.tools.test_speech pipeline.test_voiceflow
```

--max-new 0 只允许使用已合成的录音。首次运行空缓存可设为 25。默认输入 production/fine/story.json。每条语音的内容摘要包括提供方、工具代码、模型文件或本机系统版本、文案、音标与速度。时间轴调整只重排录音。每个工作目录实行单写锁，正常结束与意外退出后由系统释放。单句 WAV 与摘要校验成功才可复用。输出目录 work/jobs 下保留 plan、事件记录、状态、时标、成品及验收单。超出时长写 retime 状态，禁止直接截断人声。

实测原版 Zira 有 7 句超时，去除头尾静音并留保护余量后剩第 1 句超时。只重配第 1 句即通过。两版均为 26 句、25 条不同录音、75 秒、48 kHz 单声道。Kokoro.wav 与 Zira.wav 为对照干声，未替换精剪工程的混音。测试中使用真实本机引擎验证工具，用可控的测试替身模拟中断、损坏、预算不足、并发、超时与局部改动。仅支持无付费调用的本机工具，不代表 DSH 额度或付费接口已通过结算测试。

## DSH 通道核验

本机桌面端和插件使用同一个 DSH 主目录和内置登录服务。插件两个档位核验时均为 deepseek-account。新任务 8e65a322 显式选择 deepseek-account / deepseek-flash，已完成。插件状态记录和 DSH 的独立会话文件均确认了该提供方。本机安装包中 dsh-llm-deepseek-account 使用账户授权，dsh-llm-deepseek-api-key 的提供方标识为 deepseek-official。之前三个任务 af6e6b06、09041936、c858c4ee 均记录为 deepseek-official。没有读取或复制密钥内容，无法据此判断历史密钥归属或实际金额。

后续委派在新任务中明确指定 deepseek-account，若账号不可用则暂停该项或在本机处理。以前使用 deepseek-official 的会话不直接续用。

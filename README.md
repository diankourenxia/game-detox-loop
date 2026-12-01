# game-detox-loop — 极简自动化循环骨架（AI 友好版）

配合博文《戒游邪修：卸载重装好几回戒不掉，最后靠 AI 帮我彻底脱坑了》整理的独立开源小项目。纯 Python 3.10+ 标准库、零第三方依赖，既方便人 3 分钟读完，也专门补齐了 `AGENTS.md`、接入样板和日志诊断器，方便丢给 Gemini / Cursor / Codex 等 AI 助手直接接入你自己的本地重复任务。

## 声明

- 本项目仅分享个人「戒游邪修」思路与通用本地状态机骨架（看状态 -> 规则决策 -> 卡住跳过 -> 开关防误切 -> 日志复盘）；
- 无任何商业推广，不卖课、不接广；
- 本仓库**不包含**任何具体游戏的识图、点击驱动、坐标模板、抓包、外挂或挂机代码，不鼓励违反任何游戏或软件服务条款的行为，仅供学习工程容错与合规本地自动化思路。

## 底层设计思路（为什么这样拆 AI 接得快、跑得稳）

很多自动化脚本写着写着就失控，常见原因有三个：识别和点击揉成一团难调试、遇到弹窗卡死原地死点、单帧误识别把正常面板反手关掉。这个骨架按下面 5 条原则拆开，AI 改起来几乎不会改串：

```text
Observer.observe(tick) -> ScreenState
        -> ToggleGuard 防单帧误切
        -> policy(纯函数规则表，单轮只返回 1 个 Action)
        -> Executor.run(单动作执行 + 如实反馈 ExecResult)
        -> StuckGuard 连续失败冷却跳过
        -> 逐行刷盘 run_journal.jsonl -> diagnose.py 生成 AI 排错摘要
```

1. **单轮单动作（One-Action-Per-Tick）**：每轮只返回一个 `Action`，做完后下一轮重新观察画面，绝不在执行器里盲目串联一串点击；哪一步出问题一眼定位。
2. **观察、规则、执行彻底解耦**：`Observer` 负责把外部画面翻译成最小 `ScreenState`，规则函数零 IO 纯计算，`Executor` 只管执行并验证结果。规则单测跑一遍只要几毫秒，不用每次都拉起目标软件试错。
3. **两道极简护栏兜住 90% 的翻车**：
   - `StuckGuard`：同一个动作连续失败 `max_fails` 次后自动冷却 `skip_ticks` 轮，避免卡死在一个点不开的按钮上饿死主流程；
   - `ToggleGuard`：单键切换面板连续 `confirm_frames` 帧看到变化才认，并且执行器反馈真值时立刻同步，避免单帧识别抖动反手误关。
4. **逐行落盘日志 + 一键压摘要**：`run_loop` 每跑完一轮立刻把 JSONL 刷到磁盘，中途 `Ctrl+C` 也不丢现场；用 `python3 diagnose.py` 能把几百行日志压成干等占比、卡点频次和异常前后文，直接贴给 AI 修规则极省 token。
5. **先 `dry_run` 本地验通，再上实跑**：`adapter_template.py` 默认开 `dry_run=True`，先在本地用模拟帧把规则、护栏和单测跑绿，再切换真实执行器。

## 文件一览

| 文件 | 做什么 |
| --- | --- |
| `AGENTS.md` | 专门写给 AI 编程助手的接入契约：3 个扩展槽位、5 条硬约定、日志排错闭环与校验命令 |
| `guards.py` | 两道轻量护栏：`StuckGuard`（连败冷却跳过）与 `ToggleGuard`（开关防单帧误切） |
| `rules.py` | 最小 `ScreenState` / `Action` 与按优先级判断的大白话示例规则表 |
| `runner.py` | 核心主循环：支持离线回放 `run_all` 与流式 `run_loop`、可插拔 `policy`、逐行刷盘 JSONL |
| `adapter_template.py` | 50 行标准 3 槽位接入样板（自带 `dry_run=True`），AI 或人类照着填空即可跑通 |
| `diagnose.py` | 把 `run_journal.jsonl` 压缩成精简故障摘要（干等占比 + 卡点前后文），直接喂给 AI 修 Bug |
| `demo_mock.py` | 零设备依赖的本地模拟试跑（复现干等、卡死跳过、开关防抖） |
| `benchmark.py` | 100 局固定随机种子（`seed=42`）A/B 对照基准脚本，验证护栏容错效果 |
| `test_runner.py` | 全套单元测试（覆盖护栏、回放、流式循环、样板、日志诊断与基准回归） |

## 实测对照数据（可一键复现）

执行 `python3 benchmark.py` 即可在本地 100% 复现同一批 100 局固定种子（`seed=42`，每局上限 30 步）模拟对照实验，覆盖等待画面、辅助子面板持续点不开卡死、单帧识别抖动误切三类高频故障：

| 指标 | A：裸规则循环（无护栏） | B：本骨架（StuckGuard + ToggleGuard + 日志） |
| --- | ---: | ---: |
| 完整跑通率（Completion Rate） | 47.0% (47/100) | 100.0% (100/100) |
| 卡死超时率（Stuck Timeout Rate） | 53.0% (53/100) | 0.0% (0/100) |
| 无效死点次数（Total Wasted Failed Clicks） | 1423 | 182 |
| 单帧抖动误关次数（Accidental Panel Mis-toggles） | 55 | 0 |
| 平均完成步数（Avg Ticks per Episode） | 21.13 | 10.30 |

### 个人实操体感（仅个人经历参考）

- 把大厅、匹配、结算这类干等环节和固定套路拆进规则表后，每天看日志修卡点比手动盯着重复点省心得多；
- `StuckGuard` 和 `ToggleGuard` 补齐后，常见翻车从「原地卡死 / 误关面板」降到可按流水账定位修复；
- 流程全交给工具跑完、自己只剩看日志微调规则后，对同类机械刷局的新鲜感明显下降，顺手完成了脱坑。

## 一键试跑

```bash
git clone https://github.com/diankourenxia/game-detox-loop.git
cd game-detox-loop
python3 -m unittest test_runner.py -v
python3 demo_mock.py
python3 diagnose.py run_journal.jsonl
python3 adapter_template.py
python3 benchmark.py
```

## 让 AI 帮你快速接入（复制即用）

把本仓库在 Gemini Neon / Cursor / Claude Code / Codex 中打开，直接贴下面任一段提示词即可（助手会自动读取 `AGENTS.md` 和 `adapter_template.py`）：

**1. 接入你自己的本地重复任务**

```text
请先阅读 AGENTS.md 和 adapter_template.py。我要接入一个本地重复任务：
- 观察方式：<说明怎么拿到当前画面/DOM/接口状态>
- 常见等待状态：<列 1-3 个需要干等的界面>
- 固定操作顺序：<按优先级写 3-5 条大白话规则>
- 执行方式：<说明单个动作怎么执行，以及怎么验证生效>
请复制 adapter_template.py 新建我的适配器，保留 dry_run=True，补齐离线单测并跑通 unittest 后再让我试跑。
```

**2. 跑完对着日志修卡点**

```text
请先阅读 AGENTS.md。下面是我刚运行 `python3 diagnose.py run_journal.jsonl` 导出的异常摘要：
<粘贴 diagnose.py 输出>
请先在 test_runner.py 补一条复现这个卡点的单元测试，再最小化修改规则或护栏参数，跑通全部 unittest 后告诉我改了什么。
```

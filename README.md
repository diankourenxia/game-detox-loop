# game-detox-loop — 极简自动化循环骨架

配合博文《戒游邪修：卸载重装好几回戒不掉，最后靠 AI 帮我彻底脱坑了》整理的独立开源小项目。

## 声明

- 本项目仅分享个人「戒游邪修」思路与通用本地状态机骨架（看状态 -> 规则决策 -> 卡住跳过 -> 开关防误切 -> 日志复盘）；
- 无任何商业推广，不卖课、不接广；
- 本仓库**不包含**任何具体游戏的识图、点击驱动、坐标模板、抓包、外挂或挂机代码，不鼓励违反任何游戏或软件服务条款的行为，仅供学习工程容错与合规本地自动化思路。

## 核心结构

去掉了和具体业务绑定的部分，核心只留 4 个任何人 3 分钟都能看懂的小文件（纯 Python 3.10+ 标准库，零第三方依赖）：

```text
看状态 (ScreenState) -> 护栏防抖 (ToggleGuard) -> 按顺序做决定 (rules.py)
        -> 执行 (Executor) -> 卡住跳过 (StuckGuard) -> 记流水账 (run_journal.jsonl)
```

## 文件一览

| 文件 | 做什么 |
| --- | --- |
| `guards.py` | 两个防翻车小工具：`StuckGuard`（连续失败自动跳过防卡死）与 `ToggleGuard`（单键开关防单帧误切） |
| `rules.py` | 按顺序判断的大白话规则表，接自己任务时改这里就行 |
| `runner.py` | 主循环 + JSONL 流水账日志记录，方便把日志直接丢给 AI 排错 |
| `demo_mock.py` | 零设备依赖的本地模拟试跑（复现干等、卡死跳过、开关防抖） |
| `benchmark.py` | 100 局固定随机种子（`seed=42`）A/B 对照基准脚本，验证护栏容错效果 |
| `test_runner.py` | 单元测试（含基准对比回归验证） |

## 实测对照数据（可一键复现）

执行以下命令即可在本地 100% 复现同一批 100 局固定种子（`seed=42`，每局上限 30 步）模拟对照实验，覆盖等待画面、辅助子面板持续点不开卡死、单帧识别抖动误切三类高频故障：

```bash
python3 benchmark.py
```

实测输出：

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
- 流程全交给脚本跑完、自己只剩看日志微调规则后，对同类机械刷局的新鲜感明显下降，顺手完成了脱坑。

## 一键试跑

```bash
git clone https://github.com/diankourenxia/game-detox-loop.git
cd game-detox-loop
python3 -m unittest test_runner.py -v
python3 demo_mock.py
python3 benchmark.py
```

执行 `demo_mock.py` 后会在当前目录生成 `run_journal.jsonl` 流水账日志，每轮状态、动作、成败与护栏触发一目了然。

## 怎么改造成自己的本地小工具

1. 用你自己的方式采集当前状态，填进 `ScreenState`；
2. 把你自己的固定步骤写进 `rules.py` 的 `choose_action`；
3. 实现一个 `Executor.run(action) -> ExecResult` 接你的执行动作；
4. 跑完直接把 `run_journal.jsonl` 丢给 AI 对着日志修卡点。

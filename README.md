# game-detox-loop — 极简自动化循环骨架

配合博文《戒游邪修：卸载重装好几回戒不掉，最后靠 AI 帮我彻底脱坑了》整理的独立开源小项目。

去掉了和具体游戏绑定的部分，只留最核心、任何人 3 分钟都能看懂的 4 个小文件（纯 Python 3.10+ 标准库，零第三方依赖）：

```text
看状态 (ScreenState) -> 护栏防抖 (ToggleGuard) -> 按顺序做决定 (rules.py)
        -> 执行 (Executor) -> 卡住跳过 (StuckGuard) -> 记流水账 (run_journal.jsonl)
```

## 合规说明

本仓库**不包含**任何针对具体网游的点击驱动、坐标模板、抓包或外挂代码，仅提供脱敏后的通用自动化循环骨架和本地模拟试跑，用来参考写合规的本地小工具或 UI 自动化脚本。

## 文件一览

| 文件 | 做什么 |
| --- | --- |
| `guards.py` | 两个防翻车小工具：`StuckGuard`（连续失败自动跳过防卡死）与 `ToggleGuard`（单键开关防单帧误切） |
| `rules.py` | 按顺序判断的大白话规则表，接自己任务时改这里就行 |
| `runner.py` | 主循环 + JSONL 流水账日志记录，方便把日志直接丢给 AI 排错 |
| `demo_mock.py` | 零设备依赖的本地模拟试跑（复现干等、卡死跳过、开关防抖） |
| `test_runner.py` | 单元测试 |

## 一键试跑

```bash
git clone https://github.com/diankourenxia/game-detox-loop.git
cd game-detox-loop
python3 -m unittest test_runner.py -v
python3 demo_mock.py
```

执行后会在当前目录生成 `run_journal.jsonl` 流水账日志，每轮状态、动作、成败与护栏触发一目了然。

## 怎么改造成自己的本地小工具

1. 用你自己的方式采集当前状态，填进 `ScreenState`；
2. 把你自己的固定步骤写进 `rules.py` 的 `choose_action`；
3. 实现一个 `Executor.run(action) -> ExecResult` 接你的执行动作；
4. 跑完直接把 `run_journal.jsonl` 丢给 AI 对着日志修卡点。

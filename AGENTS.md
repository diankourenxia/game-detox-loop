# AGENTS.md — AI 编程助手接入契约

当你（Gemini / Cursor / Claude Code / Codex 等 AI 编程助手）被要求基于本仓库改造或接入一个新的本地自动化流程时，请先读完本文件再动手改代码。

## 1. 仓库定位与合规边界

- 本仓库只提供通用本地状态机循环骨架、两道容错护栏（`StuckGuard`、`ToggleGuard`）和日志诊断工具。
- **合规红线**：禁止生成针对特定网络游戏的内存注入、协议抓包、反作弊绕过或违反软件服务条款的外挂代码；仅支持用户自有或合规授权的本地自动化流程（如本地测试巡检、表单/工具批处理、重复桌面操作验证）。

## 2. 3 个扩展槽位（不要重写主循环）

除新增领域字段外，通常**不要改动 `guards.py` 和 `runner.py`**。接入新任务时，直接以 `adapter_template.py` 为起点，只实现这 3 个槽位：

| 槽位 | 接口 / 文件 | 职责 |
| --- | --- | --- |
| 1. 观察层 | `Observer.observe(tick) -> ScreenState \| None` | 采集当前一帧最小状态；任务结束时返回 `None` 退出循环 |
| 2. 决策层 | `policy(state, panel_open, is_skipped) -> Action` | 纯函数按优先级返回**单个动作**；零 IO、零睡眠、零副作用 |
| 3. 执行层 | `Executor.run(action) -> ExecResult` | 只执行这一个动作，校验后置条件并如实返回 `ok` / `detail` / `actual_panel_open` |

## 3. 五条核心设计约定（防 AI 写崩循环）

1. **单轮单动作（One-Action-Per-Tick）**：`Executor.run()` 内禁止串联一长串盲目点击。每轮只做一件事，下一轮交给 `Observer` 重新确认画面，这样卡点能精确落到单条日志。
2. **规则必须纯函数**：`choose_action` / 自定义 `policy` 禁止做文件、网络、截屏或 `time.sleep`，保证每条规则都能在毫秒级跑通离线单测。
3. **易失败动作必须接入护栏**：凡可能点不开、加载失败、被弹窗遮挡的动作，规则里必须检查 `not is_skipped(action.key)`；凡单键切换开/关的面板，必须依赖 `ToggleGuard` 输出的 `panel_open` 并在执行后回填 `actual_panel_open`。
4. **执行器如实报失败**：发送点击成功不等于业务动作生效。若预期面板未出现或状态未变化，必须返回 `ExecResult(ok=False, detail="具体原因")`，护栏和日志才能接管。
5. **先本地 `dry_run` 与单测，再实跑**：新写 `Executor` 默认带 `dry_run=True`；遇到线上翻车时，先运行 `python3 diagnose.py run_journal.jsonl`，把异常帧抽成 `test_runner.py` 回归用例，再改规则或参数。

## 4. 日志驱动排错标准闭环

当用户把 `run_journal.jsonl` 或 `python3 diagnose.py` 摘要贴给你时，按以下顺序修复：

1. 看摘要里的 `高频失败动作`、`StuckGuard 冷却跳过` 和 `ToggleGuard 拦截`，区分是「观察误判」「规则优先级错」还是「执行器没校验后置状态」；
2. 先在 `test_runner.py` 中构造对应 `ScreenState` 序列复现该问题；
3. 最小化修改 `rules.py` / 自定义 `policy` / `Executor`；
4. 运行下方全部本地校验命令通过后再交付。

## 5. 修改后必跑校验命令

```bash
python3 -m unittest test_runner.py -v
python3 demo_mock.py
python3 diagnose.py run_journal.jsonl
python3 adapter_template.py
python3 benchmark.py
```

提交前确保工作区干净（清理临时生成的 `run_journal.jsonl` 与 `__pycache__/`）。

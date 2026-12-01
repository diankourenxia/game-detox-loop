#!/usr/bin/env python3
"""最小接入样板：给开发者和 AI 编程助手照着填空的 3 个标准槽位。

接入你自己的合规本地自动化任务（表单批处理 / 本地测试巡检 / 定时桌面流程等）时：
1. 在 `MyObserver.observe` 里采集当前状态，返回 `ScreenState`（结束时返回 `None`）；
2. 在 `my_rules` 里写纯函数规则（零 IO、单轮只返回一个 `Action`）；
3. 在 `MyExecutor.run` 里执行单个动作并校验后置结果，默认先开 `dry_run=True` 本地跑通再切实跑。
"""

from __future__ import annotations

from pathlib import Path
from typing import Callable

from rules import Action, ScreenState
from runner import AutoLoopRunner, ExecResult


class MyObserver:
    """槽位 1：把外部画面 / DOM / CLI 输出翻译成最小结构化状态。"""

    def __init__(self, total_items: int = 3) -> None:
        self.remaining = total_items
        self.started = False

    def observe(self, tick: int) -> ScreenState | None:
        if not self.started:
            return ScreenState(tick=tick, page="lobby")
        if self.remaining <= 0:
            return None  # 返回 None 通知主循环干净收尾
        return ScreenState(
            tick=tick,
            page="playing",
            panel_seen_open=True,
            has_target_action=True,
            extra={"remaining": str(self.remaining)},
        )


def my_rules(
    state: ScreenState,
    panel_open: bool,
    is_skipped: Callable[[str], bool],
) -> Action:
    """槽位 2：纯函数规则表（严禁在规则里做网络、文件或点击 IO，方便 2ms 跑单测）。"""
    if state.page == "lobby":
        return Action("start", note="初始化任务")
    if state.has_target_action and not is_skipped("process_item"):
        if not panel_open:
            return Action("toggle_panel", target="open", note="面板未开，先打开")
        return Action("process_item", note=f"处理下一项（剩余 {state.extra.get('remaining', '?')}）")
    return Action("wait", note="等待条件满足")


class MyExecutor:
    """槽位 3：单动作执行器，默认 `dry_run=True` 仅打印不真操作，确保本地先验通。"""

    def __init__(self, observer: MyObserver, *, dry_run: bool = True) -> None:
        self.observer = observer
        self.dry_run = dry_run

    def run(self, action: Action) -> ExecResult:
        mode = "DRY-RUN" if self.dry_run else "LIVE"
        if action.op == "start":
            self.observer.started = True
            return ExecResult(ok=True, detail=f"[{mode}] 已启动")
        if action.op == "process_item":
            # 实际接入时：执行一次操作并校验结果是否生效，失败必须返回 ok=False
            self.observer.remaining -= 1
            return ExecResult(ok=True, detail=f"[{mode}] 处理完成，剩余 {self.observer.remaining}")
        return ExecResult(ok=True, detail=f"[{mode}] 跳过动作 {action.key}")


def main() -> None:
    observer = MyObserver(total_items=3)
    executor = MyExecutor(observer, dry_run=True)
    journal = Path(__file__).resolve().parent / "run_journal.jsonl"
    runner = AutoLoopRunner(executor, policy=my_rules, journal_path=journal)

    runner.run_loop(
        observer,
        max_ticks=20,
        interval_sec=0.0,
        on_step=lambda r: print(f"[第{int(r['tick']):02d}轮] {r['page']:<7} | {r['action']:<12} | {r['detail']}"),
    )
    print(f"\n样板试跑完成，日志已写入：{journal}")


if __name__ == "__main__":
    main()

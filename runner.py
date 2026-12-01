"""核心主循环：看状态 -> 防抖 -> 按规则做决定 -> 执行 -> 逐行落盘流水账日志。

不包含任何真实游戏点击驱动；接入自己的本地自动化任务只需实现 `Observer`、`Executor` 与规则函数。
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Protocol

from guards import StuckGuard, ToggleGuard
from rules import Action, ScreenState, choose_action


@dataclass(frozen=True)
class ExecResult:
    ok: bool
    detail: str = ""
    actual_panel_open: bool | None = None


class Observer(Protocol):
    """采集当前一帧状态；返回 None 表示任务已结束、主动退出循环。"""

    def observe(self, tick: int) -> ScreenState | None: ...


class Executor(Protocol):
    """单次只执行一个动作，并如实反馈成败（禁止盲目返回 ok=True）。"""

    def run(self, action: Action) -> ExecResult: ...


PolicyFn = Callable[[ScreenState, bool, Callable[[str], bool]], Action]


def _default_policy(state: ScreenState, panel_open: bool, is_skipped: Callable[[str], bool]) -> Action:
    return choose_action(state, panel_open=panel_open, is_skipped=is_skipped)


class AutoLoopRunner:
    def __init__(
        self,
        executor: Executor,
        *,
        policy: PolicyFn = _default_policy,
        journal_path: Path | None = None,
        max_fails: int = 2,
        skip_ticks: int = 4,
        confirm_frames: int = 2,
    ) -> None:
        self.executor = executor
        self.policy = policy
        self.journal_path = journal_path
        self.stuck = StuckGuard(max_fails=max_fails, skip_ticks=skip_ticks)
        self.toggle = ToggleGuard(confirm_frames=confirm_frames)
        self.records: list[dict[str, object]] = []
        self._journal_initialized = False

    def _reset_journal(self) -> None:
        if self.journal_path is None:
            return
        self.journal_path.parent.mkdir(parents=True, exist_ok=True)
        self.journal_path.write_text("", encoding="utf-8")
        self._journal_initialized = True

    def _append_journal(self, row: dict[str, object]) -> None:
        if self.journal_path is None:
            return
        if not self._journal_initialized:
            self._reset_journal()
        with self.journal_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
            f.flush()

    def step(self, state: ScreenState) -> dict[str, object]:
        panel_open, glitched = self.toggle.update(state.panel_seen_open)
        action = self.policy(
            state,
            panel_open,
            lambda key: self.stuck.should_skip(key, state.tick),
        )
        res = self.executor.run(action)

        # 用执行结果反哺护栏：失败累计触发跳过；有面板真值立刻同步
        guard_note = self.stuck.record(action.key, state.tick, res.ok)
        if res.actual_panel_open is not None:
            self.toggle.sync(res.actual_panel_open)
        if glitched:
            extra = "单帧开关抖动已拦截"
            guard_note = f"{extra}；{guard_note}" if guard_note else extra

        row: dict[str, object] = {
            "tick": state.tick,
            "page": state.page,
            "action": action.key,
            "note": action.note,
            "ok": res.ok,
            "detail": res.detail,
            "guard": guard_note,
        }
        self.records.append(row)
        self._append_journal(row)
        return row

    def run_all(
        self,
        states: list[ScreenState],
        on_step: Callable[[dict[str, object]], None] | None = None,
    ) -> list[dict[str, object]]:
        """离线回放固定帧序列（适合单元测试与日志复现）。"""
        self._reset_journal()
        for st in states:
            row = self.step(st)
            if on_step:
                on_step(row)
        return self.records

    def run_loop(
        self,
        observer: Observer,
        *,
        max_ticks: int = 200,
        interval_sec: float = 0.0,
        stop_when: Callable[[ScreenState, dict[str, object]], bool] | None = None,
        on_step: Callable[[dict[str, object]], None] | None = None,
    ) -> list[dict[str, object]]:
        """流式主循环：每轮采集一帧 -> 执行一步 -> 立刻刷盘，中途 Ctrl+C 也不丢日志。"""
        self._reset_journal()
        for tick in range(1, max_ticks + 1):
            state = observer.observe(tick)
            if state is None:
                break
            row = self.step(state)
            if on_step:
                on_step(row)
            if stop_when is not None and stop_when(state, row):
                break
            if interval_sec > 0:
                time.sleep(interval_sec)
        return self.records

"""核心主循环：看状态 -> 防抖 -> 按规则做决定 -> 执行 -> 记流水账日志。

不包含任何真实游戏点击驱动；接入自己的自动化任务只需实现 `Executor`。
"""

from __future__ import annotations

import json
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


class Executor(Protocol):
    def run(self, action: Action) -> ExecResult: ...


class AutoLoopRunner:
    def __init__(
        self,
        executor: Executor,
        *,
        journal_path: Path | None = None,
        max_fails: int = 2,
        skip_ticks: int = 4,
        confirm_frames: int = 2,
    ) -> None:
        self.executor = executor
        self.journal_path = journal_path
        self.stuck = StuckGuard(max_fails=max_fails, skip_ticks=skip_ticks)
        self.toggle = ToggleGuard(confirm_frames=confirm_frames)
        self.records: list[dict[str, object]] = []

    def step(self, state: ScreenState) -> dict[str, object]:
        panel_open, glitched = self.toggle.update(state.panel_seen_open)
        action = choose_action(
            state,
            panel_open=panel_open,
            is_skipped=lambda key: self.stuck.should_skip(key, state.tick),
        )
        res = self.executor.run(action)

        # 用执行结果反哺护栏：失败累计触发跳过；有面板真值立刻同步
        guard_note = self.stuck.record(action.key, state.tick, res.ok)
        if res.actual_panel_open is not None:
            self.toggle.sync(res.actual_panel_open)
        if glitched:
            extra = "单帧开关抖动已拦截"
            guard_note = f"{extra}；{guard_note}" if guard_note else extra

        row = {
            "tick": state.tick,
            "page": state.page,
            "action": action.key,
            "note": action.note,
            "ok": res.ok,
            "detail": res.detail,
            "guard": guard_note,
        }
        self.records.append(row)
        return row

    def run_all(self, states: list[ScreenState], on_step: Callable[[dict[str, object]], None] | None = None) -> list[dict[str, object]]:
        for st in states:
            row = self.step(st)
            if on_step:
                on_step(row)
        if self.journal_path is not None:
            self.journal_path.parent.mkdir(parents=True, exist_ok=True)
            with self.journal_path.open("w", encoding="utf-8") as f:
                for row in self.records:
                    f.write(json.dumps(row, ensure_ascii=False) + "\n")
        return self.records

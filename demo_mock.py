#!/usr/bin/env python3
"""本地零依赖试跑：模拟一整轮常见翻车点（干等 / 弹窗点不开卡死 / 单帧误判开关）并输出流水账日志。"""

from __future__ import annotations

from pathlib import Path

from rules import Action, ScreenState
from runner import AutoLoopRunner, ExecResult


class DemoMockExecutor:
    """只做本地打印演示，不碰任何真实窗口或设备。"""

    def __init__(self) -> None:
        self.panel_open = True
        self.cleanup_attempts = 0

    def run(self, action: Action) -> ExecResult:
        if action.op == "cleanup":
            self.cleanup_attempts += 1
            # 模拟前 2 次详情弹窗没点开 -> 触发 StuckGuard 跳过，不把后面动作饿死
            if self.cleanup_attempts <= 2:
                return ExecResult(ok=False, detail="模拟翻车：子面板没弹出来")
            return ExecResult(ok=True, detail="清理完成")

        if action.op == "toggle_panel":
            self.panel_open = not self.panel_open
            return ExecResult(ok=True, detail=f"切换面板 -> open={self.panel_open}", actual_panel_open=self.panel_open)

        return ExecResult(ok=True, detail="执行完成")


def build_sample_frames() -> list[ScreenState]:
    return [
        ScreenState(tick=1, page="lobby"),
        ScreenState(tick=2, page="waiting"),
        ScreenState(tick=3, page="playing", has_pending_cleanup=True, has_target_action=True),
        ScreenState(tick=4, page="playing", has_pending_cleanup=True, has_target_action=True),
        # 第 5 轮：cleanup 已被冷却跳过，顺畅执行核心目标动作
        ScreenState(tick=5, page="playing", has_pending_cleanup=True, has_target_action=True),
        # 第 6 轮：模拟单帧识别抖动（panel_seen_open=False），ToggleGuard 拦下，不反手误关面板
        ScreenState(tick=6, page="playing", panel_seen_open=False, has_target_action=True),
        ScreenState(tick=7, page="playing", panel_seen_open=True, resource=64),
        ScreenState(tick=8, page="result"),
    ]


def main() -> None:
    journal = Path(__file__).resolve().parent / "run_journal.jsonl"
    runner = AutoLoopRunner(DemoMockExecutor(), journal_path=journal)

    def show(row: dict[str, object]) -> None:
        status = "OK" if row["ok"] else "FAIL"
        guard = f" | 护栏={row['guard']}" if row["guard"] else ""
        print(
            f"[第{int(row['tick']):02d}轮] 页面={row['page']:<7} | "
            f"动作={row['action']:<14} | {status:<4} | {row['detail']}{guard}"
        )

    runner.run_all(build_sample_frames(), on_step=show)
    print(f"\n流水账日志已写入：{journal}")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""可复现 A/B 对照基准：100 局固定随机种子模拟，对比裸规则循环与本骨架的容错表现。"""

from __future__ import annotations

import random
from dataclasses import dataclass

from rules import Action, ScreenState, choose_action
from runner import AutoLoopRunner, ExecResult


@dataclass(frozen=True)
class EpisodeSpec:
    wait_ticks: int
    target_steps: int
    has_cleanup: bool
    cleanup_broken: bool
    glitches: tuple[bool, ...]


@dataclass(frozen=True)
class BenchStats:
    episodes: int
    completed: int
    timed_out: int
    failed_clicks: int
    mis_toggles: int
    total_ticks: int


class SimEnv:
    """闭环模拟环境：复现干等、子面板点不开卡死、单帧识别抖动误切三类常见故障。"""

    def __init__(self, spec: EpisodeSpec) -> None:
        self.spec, self.page, self.done = spec, "lobby", False
        self.wait_left, self.target_left = spec.wait_ticks, spec.target_steps
        self.cleanup_pending, self.panel_open = spec.has_cleanup, True
        self.failed_clicks = self.mis_toggles = 0

    def observe(self, tick: int) -> ScreenState:
        glitch = self.page == "playing" and self.spec.glitches[tick - 1]
        return ScreenState(
            tick=tick,
            page=self.page,
            panel_seen_open=(not self.panel_open) if glitch else self.panel_open,
            has_pending_cleanup=self.cleanup_pending,
            has_target_action=(self.page == "playing" and self.target_left > 0),
        )

    def run(self, action: Action) -> ExecResult:
        op = action.op
        if op == "start" and self.page == "lobby":
            self.page = "waiting" if self.wait_left > 0 else "playing"
        elif op == "wait" and self.page == "waiting":
            self.wait_left -= 1
            if self.wait_left <= 0:
                self.page = "playing"
        elif op == "cleanup":
            if self.spec.cleanup_broken:
                self.failed_clicks += 1
                return ExecResult(ok=False, detail="子面板未弹出")
            self.cleanup_pending = False
        elif op == "toggle_panel":
            self.mis_toggles += int(self.panel_open)
            self.panel_open = not self.panel_open
            return ExecResult(ok=True, detail="切换面板", actual_panel_open=self.panel_open)
        elif op == "do_target" and self.page == "playing":
            if not self.panel_open:
                self.failed_clicks += 1
                return ExecResult(ok=False, detail="面板未打开")
            self.target_left -= 1
            if self.target_left <= 0:
                self.page = "result"
        elif op == "exit" and self.page == "result":
            self.done = True
        return ExecResult(ok=True, detail="ok")


def make_episodes(n: int = 100, seed: int = 42, max_ticks: int = 30) -> list[EpisodeSpec]:
    rng = random.Random(seed)
    specs: list[EpisodeSpec] = []
    for _ in range(n):
        glitches: list[bool] = []
        for _ in range(max_ticks):
            glitches.append((not glitches[-1] if glitches else True) and rng.random() < 0.25)
        has_cleanup = rng.random() < 0.70
        specs.append(EpisodeSpec(
            rng.randint(1, 3), rng.randint(3, 5), has_cleanup,
            has_cleanup and rng.random() < 0.65, tuple(glitches),
        ))
    return specs


def run_benchmark(episodes: int = 100, seed: int = 42, max_ticks: int = 30) -> tuple[BenchStats, BenchStats]:
    specs = make_episodes(episodes, seed=seed, max_ticks=max_ticks)

    def run_mode(guarded: bool) -> BenchStats:
        completed = failed = mis_toggles = ticks = 0
        for spec in specs:
            env = SimEnv(spec)
            runner = AutoLoopRunner(env) if guarded else None
            for t in range(1, max_ticks + 1):
                st = env.observe(t)
                if runner is not None:
                    runner.step(st)
                else:
                    env.run(choose_action(st, panel_open=st.panel_seen_open, is_skipped=lambda _: False))
                ticks += 1
                if env.done:
                    completed += 1
                    break
            failed, mis_toggles = failed + env.failed_clicks, mis_toggles + env.mis_toggles
        return BenchStats(len(specs), completed, len(specs) - completed, failed, mis_toggles, ticks)

    return run_mode(False), run_mode(True)


def main() -> None:
    a, b = run_benchmark()
    n = a.episodes
    rows = [
        ("完整跑通率（Completion Rate）", f"{a.completed/n*100:.1f}% ({a.completed}/{n})", f"{b.completed/n*100:.1f}% ({b.completed}/{n})"),
        ("卡死超时率（Stuck Timeout Rate）", f"{a.timed_out/n*100:.1f}% ({a.timed_out}/{n})", f"{b.timed_out/n*100:.1f}% ({b.timed_out}/{n})"),
        ("无效死点次数（Total Wasted Failed Clicks）", str(a.failed_clicks), str(b.failed_clicks)),
        ("单帧抖动误关次数（Accidental Panel Mis-toggles）", str(a.mis_toggles), str(b.mis_toggles)),
        ("平均完成步数（Avg Ticks per Episode）", f"{a.total_ticks/n:.2f}", f"{b.total_ticks/n:.2f}"),
    ]
    print(f"固定随机种子对照实验：seed=42，共 {n} 局，每局上限 30 步\n")
    print("| 指标 | A：裸规则循环（无护栏） | B：本骨架（StuckGuard + ToggleGuard + 日志） |")
    print("| --- | ---: | ---: |")
    for label, va, vb in rows:
        print(f"| {label} | {va} | {vb} |")


if __name__ == "__main__":
    main()

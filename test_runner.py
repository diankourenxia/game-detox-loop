#!/usr/bin/env python3
"""极简单元测试：验证干等托管、卡住跳过、开关防抖和流水账日志。"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from benchmark import run_benchmark
from demo_mock import DemoMockExecutor, build_sample_frames
from guards import StuckGuard, ToggleGuard
from runner import AutoLoopRunner


class TestAutoLoopSkeleton(unittest.TestCase):
    def test_stuck_guard_skips_after_consecutive_failures(self) -> None:
        g = StuckGuard(max_fails=2, skip_ticks=3)
        self.assertFalse(g.should_skip("cleanup:extra", tick=1))
        g.record("cleanup:extra", tick=1, ok=False)
        g.record("cleanup:extra", tick=2, ok=False)
        self.assertTrue(g.should_skip("cleanup:extra", tick=3))
        self.assertTrue(g.should_skip("cleanup:extra", tick=4))
        self.assertFalse(g.should_skip("cleanup:extra", tick=5))

    def test_toggle_guard_blocks_single_frame_glitch(self) -> None:
        tg = ToggleGuard(confirm_frames=2, initial_open=True)
        state, glitched = tg.update(False)
        self.assertTrue(state)
        self.assertTrue(glitched)
        # 连续第 2 帧还是 False 才确认面板确实关了
        state2, glitched2 = tg.update(False)
        self.assertFalse(state2)
        self.assertFalse(glitched2)

    def test_demo_flow_recovers_from_stuck_and_writes_journal(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            jpath = Path(tmp) / "journal.jsonl"
            runner = AutoLoopRunner(DemoMockExecutor(), journal_path=jpath)
            rows = runner.run_all(build_sample_frames())

            # 第 3、4 轮清理失败后，第 5 轮必须自动跳过清理、执行核心动作
            self.assertEqual(rows[2]["action"], "cleanup:extra")
            self.assertFalse(rows[2]["ok"])
            self.assertEqual(rows[3]["action"], "cleanup:extra")
            self.assertFalse(rows[3]["ok"])
            self.assertEqual(rows[4]["action"], "do_target")
            self.assertTrue(rows[4]["ok"])

            # 第 6 轮单帧抖动不得触发 toggle_panel，应直接继续执行 do_target
            self.assertEqual(rows[5]["action"], "do_target")
            self.assertIn("单帧开关抖动已拦截", str(rows[5]["guard"]))

            # 流水账文件正常落盘
            lines = [json.loads(line) for line in jpath.read_text(encoding="utf-8").splitlines()]
            self.assertEqual(len(lines), 8)

    def test_benchmark_guarded_outperforms_naive(self) -> None:
        naive, guarded = run_benchmark(episodes=100, seed=42, max_ticks=30)
        self.assertEqual(guarded.completed, 100)
        self.assertEqual(guarded.timed_out, 0)
        self.assertEqual(guarded.mis_toggles, 0)
        self.assertGreater(guarded.completed, naive.completed)
        self.assertLess(guarded.failed_clicks, naive.failed_clicks)
        self.assertGreater(naive.mis_toggles, 0)
        self.assertLess(guarded.total_ticks, naive.total_ticks)


if __name__ == "__main__":
    unittest.main()

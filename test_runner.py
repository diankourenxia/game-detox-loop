#!/usr/bin/env python3
"""单元测试：验证护栏、离线回放、流式循环、接入样板、日志诊断与 100 局基准回归。"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from adapter_template import MyExecutor, MyObserver, my_rules
from benchmark import run_benchmark
from demo_mock import DemoMockExecutor, build_sample_frames
from diagnose import format_report, load_journal, summarize_journal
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

            # 流水账文件正常逐行落盘，诊断器可提取关键故障统计
            loaded = load_journal(jpath)
            self.assertEqual(len(loaded), 8)
            stats = summarize_journal(loaded)
            self.assertEqual(stats["fail_count"], 2)
            self.assertEqual(stats["stuck_skips"], 1)
            self.assertEqual(stats["toggle_blocks"], 1)
            report = format_report(loaded)
            self.assertIn("cleanup:extra", report)
            self.assertIn("单帧开关抖动已拦截", report)

    def test_run_loop_streaming_and_adapter_template_dry_run(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            jpath = Path(tmp) / "stream.jsonl"
            observer = MyObserver(total_items=3)
            executor = MyExecutor(observer, dry_run=True)
            runner = AutoLoopRunner(executor, policy=my_rules, journal_path=jpath)
            flushed_counts: list[int] = []

            def check_flushed(_row: dict[str, object]) -> None:
                flushed_counts.append(len(jpath.read_text(encoding="utf-8").splitlines()))

            rows = runner.run_loop(observer, max_ticks=10, on_step=check_flushed)
            # 1 次 start + 3 次 process_item -> 第 5 轮 observe 返回 None 正常退出
            self.assertEqual(len(rows), 4)
            self.assertEqual(flushed_counts, [1, 2, 3, 4])
            parsed = [json.loads(line) for line in jpath.read_text(encoding="utf-8").splitlines()]
            self.assertEqual([r["action"] for r in parsed], ["start", "process_item", "process_item", "process_item"])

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

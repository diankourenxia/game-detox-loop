#!/usr/bin/env python3
"""流水账日志诊断器：把几百行 run_journal.jsonl 压成一份精简摘要，直接丢给 AI 修规则。"""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path


def load_journal(path: Path) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        text = line.strip()
        if text:
            rows.append(json.loads(text))
    return rows


def summarize_journal(rows: list[dict[str, object]]) -> dict[str, object]:
    total = len(rows)
    wait_ticks = sum(1 for r in rows if r.get("action") == "wait")
    fail_rows = [r for r in rows if not r.get("ok", True)]
    stuck_skips = sum(1 for r in rows if "跳过至第" in str(r.get("guard", "")))
    toggle_blocks = sum(1 for r in rows if "单帧开关抖动已拦截" in str(r.get("guard", "")))
    action_counts = Counter(str(r.get("action", "")) for r in rows)
    fail_by_action = Counter(str(r.get("action", "")) for r in fail_rows)

    return {
        "total_ticks": total,
        "wait_ticks": wait_ticks,
        "wait_ratio": (wait_ticks / total) if total else 0.0,
        "fail_count": len(fail_rows),
        "stuck_skips": stuck_skips,
        "toggle_blocks": toggle_blocks,
        "action_counts": dict(action_counts),
        "fail_by_action": dict(fail_by_action),
    }


def format_report(rows: list[dict[str, object]], *, context_window: int = 1) -> str:
    stats = summarize_journal(rows)
    total = int(stats["total_ticks"])
    if total == 0:
        return "日志为空，暂无可分析记录。"

    lines = [
        "## 运行日志诊断摘要（可直接贴给 AI 修规则）",
        f"- 总轮数：{total} | 失败：{stats['fail_count']} 次 | 干等(wait)：{stats['wait_ticks']} 轮（{float(stats['wait_ratio']) * 100:.1f}%）",
        f"- 护栏触发：StuckGuard 冷却跳过 {stats['stuck_skips']} 次 | ToggleGuard 拦截单帧误切 {stats['toggle_blocks']} 次",
    ]

    fail_by_action = stats["fail_by_action"]
    if isinstance(fail_by_action, dict) and fail_by_action:
        top = "、".join(f"`{k}` ({v}次)" for k, v in fail_by_action.items())
        lines.append(f"- 高频失败动作：{top}")
    else:
        lines.append("- 高频失败动作：无")

    # 收集失败或护栏触发的前后上下文（去重保序），避免整本日志塞爆 AI 上下文
    picked: set[int] = set()
    for idx, r in enumerate(rows):
        if (not r.get("ok", True)) or bool(r.get("guard")):
            for j in range(max(0, idx - context_window), min(total, idx + context_window + 1)):
                picked.add(j)

    if picked:
        lines.append("\n### 异常与护栏上下文片段")
        prev = -2
        for idx in sorted(picked):
            if prev >= 0 and idx > prev + 1:
                lines.append("  ...")
            r = rows[idx]
            flag = "OK" if r.get("ok", True) else "FAIL"
            guard = f" | guard={r['guard']}" if r.get("guard") else ""
            lines.append(
                f"- [tick={r.get('tick')}] page={r.get('page')} | action={r.get('action')} | {flag} | {r.get('detail')}{guard}"
            )
            prev = idx

    return "\n".join(lines)


def main(argv: list[str] | None = None) -> None:
    args = argv if argv is not None else sys.argv[1:]
    target = Path(args[0]) if args else Path(__file__).resolve().parent / "run_journal.jsonl"
    if not target.exists():
        raise SystemExit(f"找不到日志文件：{target}（先跑一次 python3 demo_mock.py 生成）")
    print(format_report(load_journal(target)))


if __name__ == "__main__":
    main()

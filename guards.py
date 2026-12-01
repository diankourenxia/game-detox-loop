"""两个实战防翻车小工具：卡住跳过（冷却）+ 开关防误切（连续确认）。"""

from __future__ import annotations


class StuckGuard:
    """同一个动作连续失败 N 次就暂时跳过几轮，防止原地死点卡死整局。"""

    def __init__(self, max_fails: int = 2, skip_ticks: int = 4) -> None:
        self.max_fails = max(1, max_fails)
        self.skip_ticks = max(1, skip_ticks)
        self._fail_count: dict[str, int] = {}
        self._skip_until: dict[str, int] = {}

    def should_skip(self, action_key: str, tick: int) -> bool:
        return tick < self._skip_until.get(action_key, -1)

    def record(self, action_key: str, tick: int, ok: bool) -> str:
        if ok:
            self._fail_count.pop(action_key, None)
            self._skip_until.pop(action_key, None)
            return ""
        n = self._fail_count.get(action_key, 0) + 1
        self._fail_count[action_key] = n
        if n >= self.max_fails:
            until = tick + self.skip_ticks
            self._skip_until[action_key] = until
            self._fail_count[action_key] = 0
            return f"连续失败{self.max_fails}次，跳过至第{until}轮"
        return f"第{n}次失败"


class ToggleGuard:
    """单键开关面板防抖：连续多帧看到同一状态才认，避免单帧识别抖动反手误关。"""

    def __init__(self, confirm_frames: int = 2, initial_open: bool = True) -> None:
        self.confirm_frames = max(1, confirm_frames)
        self.confirmed_open = initial_open
        self._last_seen: bool | None = None
        self._streak = 0

    def update(self, seen_open: bool) -> tuple[bool, bool]:
        """返回 (当前可信状态, 本帧是否拦截了抖动)。"""
        if seen_open == self._last_seen:
            self._streak += 1
        else:
            self._last_seen = seen_open
            self._streak = 1

        if self._streak >= self.confirm_frames:
            self.confirmed_open = seen_open
            return self.confirmed_open, False
        glitched = seen_open != self.confirmed_open
        return self.confirmed_open, glitched

    def sync(self, actual_open: bool) -> None:
        """执行器明确反馈面板开/关状态时，立刻对齐真值。"""
        self.confirmed_open = actual_open
        self._last_seen = actual_open
        self._streak = self.confirm_frames

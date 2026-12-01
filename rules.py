"""极简规则表：把重复套路拆成按顺序判断的大白话规则。

接入你自己的本地自动化任务时，只需改这里的 `choose_action`。
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class ScreenState:
    """每轮观察到的最小画面状态（由你自己的截屏/识别层填充）。"""

    tick: int
    page: str                           # lobby | waiting | playing | result
    panel_seen_open: bool = True        # 识别层看到的面板开关状态（允许偶发抖动）
    has_popup: bool = False             # 是否有需要优先点掉的弹窗
    has_pending_cleanup: bool = False   # 是否有待清理的多余项
    has_target_action: bool = False     # 是否有套路里的常规目标动作
    resource: int = 0                   # 当前可支配资源（比如金币/次数）
    extra: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class Action:
    op: str
    target: str = ""
    note: str = ""

    @property
    def key(self) -> str:
        return f"{self.op}:{self.target}" if self.target else self.op


def choose_action(
    state: ScreenState,
    panel_open: bool,
    is_skipped,
    *,
    save_threshold: int = 50,
) -> Action:
    """按固定顺序做决定：一次只返回一个动作，方便记日志和排错。"""
    # 第 1 步：先把各种「干等」界面托管掉
    if state.page == "lobby":
        return Action("start", note="在大厅，自动点开始")
    if state.page == "waiting":
        return Action("wait", note="匹配/动画等待中，直接跳过")
    if state.page == "result":
        return Action("exit", note="结算页，退出回大厅")

    # 第 2 步：对局/任务进行中，按优先级走固定套路
    if state.has_popup:
        return Action("handle_popup", note="先处理弹窗")

    if state.has_pending_cleanup and not is_skipped("cleanup:extra"):
        return Action("cleanup", target="extra", note="清理多余项")

    if state.has_target_action:
        if not panel_open:
            return Action("toggle_panel", target="open", note="面板关着，先打开")
        return Action("do_target", note="执行固定套路里的核心动作")

    if state.resource > save_threshold:
        return Action("spend_overflow", note=f"资源({state.resource})超过保留线({save_threshold})，花掉多余部分")

    return Action("wait", note="本轮无事可做，继续等下一轮")

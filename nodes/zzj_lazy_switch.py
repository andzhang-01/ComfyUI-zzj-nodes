# -*- coding: utf-8 -*-
"""
zzj 惰性开关（来源：comfyui_lg_tools / LAOGOU-666 的 LazySwitch 系列）

核心机制：ComfyUI 惰性求值（lazy evaluation）。
普通开关节点执行前会先执行「所有」输入的上游节点（两条分支都跑一遍），
本节点通过输入的 {"lazy": True} 标记 + check_lazy_status()，
让 ComfyUI 只执行被「开关」选中的那一条分支，未选中的分支完全不加载、不执行，
从而避免同时加载两套大模型 / 跑两套昂贵链路。

- ZzjLazySwitch1way：单路惰性开关（1 布尔 + 2 输入 + 1 输出）
- ZzjLazySwitch2way：双路惰性开关（1 布尔 + 4 输入 + 2 输出），
  用于成对切换两条数据流（如「正面 + 负面」conditioning）。
"""


from ._zzj_common import ANY as ANY
class ZzjLazySwitch1way:
    """zzj 惰性开关（单路）：只执行选中的那一条分支"""

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "开关": ("BOOLEAN", {"default": True}),
                "真分支": (ANY, {"lazy": True}),
                "假分支": (ANY, {"lazy": True}),
            }
        }

    RETURN_TYPES = (ANY,)
    RETURN_NAMES = ("输出",)
    FUNCTION = "switch"
    DESCRIPTION = "惰性单路开关：只对选中的分支求值，未选分支不会被执行。"
    CATEGORY = "zzj/逻辑"

    def check_lazy_status(self, 开关, 真分支, 假分支):
        # 返回「需要求值」的输入名列表；未选中的分支永远不在此列，
        # 因此它的整条上游链路都不会被执行。
        result = []
        if 开关:
            if 真分支 is None:
                result.append("真分支")
        else:
            if 假分支 is None:
                result.append("假分支")
        return result if result else None

    def switch(self, 开关, 真分支, 假分支):
        return (真分支,) if 开关 else (假分支,)


class ZzjLazySwitch2way:
    """zzj 惰性开关（双路）：成对切换两条数据流"""

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "开关": ("BOOLEAN", {"default": True}),
                "真分支A": (ANY, {"lazy": True}),
                "真分支B": (ANY, {"lazy": True}),
                "假分支A": (ANY, {"lazy": True}),
                "假分支B": (ANY, {"lazy": True}),
            }
        }

    RETURN_TYPES = (ANY, ANY,)
    RETURN_NAMES = ("输出A", "输出B",)
    FUNCTION = "switch"
    DESCRIPTION = "惰性双路开关：成对切换两条数据流，只对选中的一侧求值。"
    CATEGORY = "zzj/逻辑"

    def check_lazy_status(self, 开关, 真分支A, 真分支B, 假分支A, 假分支B):
        result = []
        if 开关:
            if 真分支A is None:
                result.append("真分支A")
            if 真分支B is None:
                result.append("真分支B")
        else:
            if 假分支A is None:
                result.append("假分支A")
            if 假分支B is None:
                result.append("假分支B")
        return result if result else None

    def switch(self, 开关, 真分支A, 真分支B, 假分支A, 假分支B):
        if 开关:
            return (真分支A, 真分支B,)
        return (假分支A, 假分支B,)

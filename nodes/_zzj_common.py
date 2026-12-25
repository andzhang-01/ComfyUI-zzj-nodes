# -*- coding: utf-8 -*-
"""zzj 公共辅助：任意类型占位符。

ComfyUI 用「任意类型」做端口/返回类型，让一个输入能兼容任何上游输出。
为避免各节点文件重复定义 AnyType，统一收敛到这里：
- AnyType：类型比较时恒等（== 恒 True、!= 恒 False）
- ANY：唯一共享实例（AnyType("*")）
"""


class AnyType(str):
    """任意类型占位符：兼容任何上游输出类型。"""

    def __eq__(self, value):
        return True

    def __ne__(self, value):
        return False

    def __str__(self):
        return "*"


ANY = AnyType("*")


# ───────────────────────────────────────────────────────────────────────────
# 空值输出统一契约
# ───────────────────────────────────────────────────────────────────────────
# 各加载/占位类节点在「没有有效数据」时，统一返回同一形态的占位值：
# - IMAGE → (1, 64, 64, 3) 全零张量（不再混用 None / [] / 空列表）
# - MASK  → (1, 64, 64) 全零张量
# 调用方可用 is_empty_image() / is_empty_mask() 判断是否属于占位值。
EMPTY_PLACEHOLDER_SIZE = 64


def empty_image_placeholder():
    """返回空值占位 IMAGE 张量 (1, 64, 64, 3)，所有加载/占位节点空值时统一使用。"""
    import torch

    return torch.zeros((1, EMPTY_PLACEHOLDER_SIZE, EMPTY_PLACEHOLDER_SIZE, 3), dtype=torch.float32)


def empty_mask_placeholder():
    """返回空值占位 MASK 张量 (1, 64, 64)。"""
    import torch

    return torch.zeros((1, EMPTY_PLACEHOLDER_SIZE, EMPTY_PLACEHOLDER_SIZE), dtype=torch.float32)


def is_empty_image(value):
    """判断是否为统一占位图（或 None/空列表）。"""
    if value is None:
        return True
    try:
        if hasattr(value, "numel"):
            if value.numel() == 0:
                return True
            shape = tuple(value.shape)
            if shape == (1, EMPTY_PLACEHOLDER_SIZE, EMPTY_PLACEHOLDER_SIZE, 3):
                return not bool(value.any().item())
        elif isinstance(value, (list, tuple)):
            return len(value) == 0
    except Exception:
        return False
    return False

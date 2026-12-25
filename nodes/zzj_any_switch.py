# -*- coding: utf-8 -*-
import re

import torch

try:
    from comfy_execution.graph import ExecutionBlocker
except Exception:
    ExecutionBlocker = ()


from ._zzj_common import ANY as ANY
MAX_INPUTS = 16


class ZzjAnySwitch:

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "optional": {f"any_{i:02d}": (ANY,) for i in range(1, MAX_INPUTS + 1)},
            "hidden": {"zzj_input_type": ("STRING", {"default": "ANY"})},
        }

    RETURN_TYPES = (ANY,)
    RETURN_NAMES = ("any",)
    FUNCTION = "switch"
    DESCRIPTION = "从多路任意类型输入中按顺序取第一个非空值输出；类型不一致时报错。"
    CATEGORY = "zzj/逻辑"

    @classmethod
    def VALIDATE_INPUTS(cls, input_types):
        return True

    @staticmethod
    def _empty(v):
        if v is None or (ExecutionBlocker and isinstance(v, ExecutionBlocker)):
            return True
        if isinstance(v, dict) and "samples" in v:
            s = v.get("samples")
            return s is None or (torch.is_tensor(s) and s.numel() == 0)
        if isinstance(v, str):
            return v == ""
        if isinstance(v, (list, tuple, dict, set)):
            return len(v) == 0
        if torch.is_tensor(v):
            return v.numel() == 0
        return False

    def switch(self, zzj_input_type="ANY", **kwargs):
        # 前端可能把插槽显示名改成中文（如“图像_1”），这里按数字后缀还原稳定的槽位索引，
        # 避免动态标签改变输入优先级或导致已连接的值消失。
        indexed_values = {}
        for key, value in kwargs.items():
            if key == "zzj_input_type":
                continue
            match = re.search(r"(\d+)$", str(key))
            if not match:
                continue
            index = int(match.group(1))
            if 1 <= index <= MAX_INPUTS:
                indexed_values.setdefault(index, value)
        values = [indexed_values[index] for index in sorted(indexed_values)]
        types = []
        for v in values:
            if self._empty(v):
                continue
            if torch.is_tensor(v):
                types.append("IMAGE" if v.ndim >= 4 else "TENSOR")
            elif isinstance(v, dict) and "samples" in v:
                types.append("LATENT")
            else:
                types.append(type(v).__name__)
        if len(set(types)) > 1:
            raise RuntimeError(f"zzj任意切换：输入类型不一致：{', '.join(types)}")
        for v in values:
            if not self._empty(v):
                return (v,)
        raise RuntimeError("zzj任意切换：所有输入均为空，无法输出。")

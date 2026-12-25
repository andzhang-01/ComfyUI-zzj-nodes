# -*- coding: utf-8 -*-


class ZzjBoolSwitch:
    """zzj 布尔开关"""

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"开关": ("BOOLEAN", {"default": True})}}

    RETURN_TYPES = ("BOOLEAN",)
    RETURN_NAMES = ("布尔",)
    FUNCTION = "execute"
    DESCRIPTION = "布尔开关：把开关状态原样输出（前端提供自定义开关样式）。"
    CATEGORY = "zzj/逻辑"

    def execute(self, 开关):
        return (开关,)

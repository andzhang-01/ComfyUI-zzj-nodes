# -*- coding: utf-8 -*-
"""zzj 选择器 / 布尔 / 反向布尔（从原插件根 __init__.py 提取）。"""
import json

from ._zzj_common import ANY


class ZzjSelector:
    """zzj 标签选择器：点击按钮选择标签，输出对应的整数值。"""

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "label": ("STRING", {"default": "0"}),
                "_xz_settings": ("STRING", {"default": "", "multiline": True}),
            },
        }

    RETURN_TYPES = (ANY,)
    RETURN_NAMES = ("value",)
    FUNCTION = "select"
    DESCRIPTION = "标签选择器：点击按钮选择标签，输出对应的整数值（标签由前端编辑器配置）。"
    CATEGORY = "zzj/逻辑"

    def select(self, label, _xz_settings=""):
        try:
            settings = json.loads(_xz_settings) if _xz_settings else {}
            outputs = settings.get("outputs", {}) if isinstance(settings, dict) else {}
            custom = outputs.get(str(label)) if isinstance(outputs, dict) else None
            if custom is not None and str(custom).strip() != "":
                return (str(custom),)
        except (TypeError, ValueError, json.JSONDecodeError):
            pass
        try:
            val = int(label)
            return (val,)
        except (ValueError, TypeError):
            return (0,)


class ZzjBooleanSelector:
    """zzj 布尔选择器：开关切换 True/False。"""

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "boolean_value": ("BOOLEAN", {"default": False}),
                "_xz_settings": ("STRING", {"default": "", "multiline": True}),
            },
        }

    RETURN_TYPES = ("BOOLEAN",)
    RETURN_NAMES = ("boolean",)
    FUNCTION = "execute"
    DESCRIPTION = "开关式布尔选择器：在 True/False 之间切换并输出布尔值。"
    CATEGORY = "zzj/逻辑"

    def execute(self, boolean_value, _xz_settings=""):
        return (boolean_value,)


class ZzjBoolNot:
    """zzj 反向布尔：输入 true 输出 false，输入 false 输出 true。"""

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "boolean": ("BOOLEAN", {"forceInput": True}),
            },
        }

    RETURN_TYPES = ("BOOLEAN",)
    RETURN_NAMES = ("inverted_boolean",)
    FUNCTION = "execute"
    DESCRIPTION = "对布尔输入取反输出。"
    CATEGORY = "zzj/逻辑"

    def execute(self, boolean):
        return (not boolean,)

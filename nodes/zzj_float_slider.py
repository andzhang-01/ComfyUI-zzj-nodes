# -*- coding: utf-8 -*-


class ZzjFloatSlider:

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "数值": ("FLOAT", {
                    "default": 1.00,
                    "min": 0.00,
                    "max": 1.00,
                    "step": 0.05,
                    "display": "slider",
                }),
            },
        }

    RETURN_TYPES = ("FLOAT",)
    RETURN_NAMES = ("浮点",)
    CATEGORY = "zzj/数值"
    DESCRIPTION = "0–1 范围的浮点滑条。"
    FUNCTION = "get_value"

    def get_value(self, 数值):
        value = round(数值, 2)
        return (value,)


class ZzjFloatSlider02:

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "数值": ("FLOAT", {
                    "default": 1.00,
                    "min": 0.00,
                    "max": 2.00,
                    "step": 0.05,
                    "display": "slider",
                }),
            },
        }

    RETURN_TYPES = ("FLOAT",)
    RETURN_NAMES = ("浮点",)
    CATEGORY = "zzj/数值"
    DESCRIPTION = "0–2 范围的浮点滑条。"
    FUNCTION = "get_value"

    def get_value(self, 数值):
        value = round(数值, 2)
        return (value,)

# -*- coding: utf-8 -*-


from ._zzj_common import ANY as any_type
class ZzjUniversalSlider:

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "值": ("FLOAT", {
                    "default": 0.75,
                    "min": -999999,
                    "max": 999999,
                    "step": 0.01,
                    "display": "slider",
                }),
            },
            "optional": {
                # 由前端 zzj_universal_slider.js 隐藏并同步（滑块类型 float/int），
                # 放在 optional 而非 hidden：ComfyUI 只认 hidden 里的 PROMPT/UNIQUE_ID 等
                # 系统标记，自定义枚举放 hidden 既不会被序列化也不会被校验。
                "output_type": (["float", "int"], {"default": "float"}),
            },
        }

    RETURN_TYPES = (any_type,)
    RETURN_NAMES = ("*",)
    FUNCTION = "execute"
    DESCRIPTION = "通用滑条：输出类型可在 float/int 间切换，范围与步长可调。"
    CATEGORY = "zzj/数值"

    def execute(self, 值, output_type="float"):
        processed_value = round(值, 10)
        if output_type == "int":
            return (int(round(processed_value)),)
        return (float(processed_value),)

    @classmethod
    def IS_CHANGED(cls, 值, output_type="float"):
        processed_value = round(float(值), 10)
        if output_type == "int":
            return int(round(processed_value))
        return processed_value

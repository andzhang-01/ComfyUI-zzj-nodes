# -*- coding: utf-8 -*-
"""zzj小红点注释：画布注释节点，由前端渲染为红点 + 可展开便签。

参考 Time-image 的 TimePinNote 交互思路，按 zzj 规范独立重写实现。
前端 web/zzj_pin_note.js 负责顶层 DOM 渲染、展开/编辑/设置与节点吸附。
"""


class ZzjPinNote:
    """小红点画布注释。点击红点展开便签，双击编辑，设置可改颜色/字号并吸附到节点。"""

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "text": ("STRING", {"default": "在这里输入注释…", "multiline": True}),
            }
        }

    RETURN_TYPES = ()
    FUNCTION = "keep_note"
    CATEGORY = "zzj/注释"
    DESCRIPTION = "小红点画布注释。点击红点展开便签，双击编辑，设置按钮可改颜色/字号并吸附到节点。"

    def keep_note(self, text):
        return ()

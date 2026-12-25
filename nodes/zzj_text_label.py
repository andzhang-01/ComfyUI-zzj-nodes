# -*- coding: utf-8 -*-
"""zzj文字标签：画布注释节点，前端负责绘制与编辑。

参考 Time-image 的 TimeTextLabel 交互思路，按 zzj 规范独立重写实现。
前端 web/zzj_text_label.js 负责绘制透明标签、双击编辑与拖拽调整字号。
"""


class ZzjTextLabel:
    """画布文字标签。双击文字编辑，右键设置字体属性，拖拽右下角调整字号。"""

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "text": ("STRING", {"default": "双击编辑文字", "multiline": True}),
            }
        }

    RETURN_TYPES = ()
    FUNCTION = "keep_label"
    CATEGORY = "zzj/注释"
    DESCRIPTION = "画布文字标签。双击文字编辑，右键设置字体属性，拖拽右下角调整字号。"

    def keep_label(self, text):
        return ()

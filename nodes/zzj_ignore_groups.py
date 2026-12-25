# -*- coding: utf-8 -*-


class ZzjIgnoreGroups:
    """zzj 忽略多组 — 通过开关控制工作流中各编组的忽略/旁路状态"""

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {}}

    RETURN_TYPES = ()
    FUNCTION = "execute"
    DESCRIPTION = "通过开关控制工作流中指定编组的忽略/旁路状态（前端交互，后端为空壳）。"
    CATEGORY = "zzj/逻辑"
    OUTPUT_NODE = True

    def execute(self):
        return ()

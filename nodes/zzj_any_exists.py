# -*- coding: utf-8 -*-
import torch

try:
    from comfy_execution.graph import ExecutionBlocker
except Exception:
    ExecutionBlocker = ()


from ._zzj_common import ANY as ANY
MASK_VISIBLE_THRESHOLD = 0.02


class ZzjAnyExists:
    """检测 Any 输入是否存在，并在空值时提供轻量类型占位值。"""

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "optional": {"Any": (ANY,)},
            "hidden": {"zzj_input_type": ("STRING", {"default": "ANY"})},
        }

    RETURN_TYPES = (ANY, "BOOLEAN")
    RETURN_NAMES = ("Any", "布尔")
    FUNCTION = "check"
    DESCRIPTION = "检查任意输入是否有效（非空），输出原值（空时为类型占位）与“是否存在”布尔值。"
    CATEGORY = "zzj/逻辑"

    @classmethod
    def VALIDATE_INPUTS(cls, input_types):
        return True

    @staticmethod
    def _is_black_tensor(value):
        try:
            return hasattr(value, "numel") and value.numel() > 0 and not bool(torch.any(value != 0).item())
        except Exception:
            return False

    @staticmethod
    def _clean_mask_tensor(value):
        """移除视觉上不可见的近黑遮罩噪声。"""
        if not torch.is_tensor(value) or value.numel() == 0:
            return value
        return torch.where(value > MASK_VISIBLE_THRESHOLD, value, torch.zeros_like(value))

    @classmethod
    def _is_empty(cls, value, input_type):
        if value is None or (ExecutionBlocker and isinstance(value, ExecutionBlocker)):
            return True
        if input_type == "MASK":
            return cls._is_black_tensor(value)
        if input_type == "LATENT" and isinstance(value, dict) and "samples" in value:
            return cls._is_black_tensor(value.get("samples"))
        if isinstance(value, str):
            return value == ""
        if isinstance(value, (list, tuple, dict, set)):
            return len(value) == 0
        return False  # 0 和 False 均为有效内容

    @staticmethod
    def _placeholder(input_type):
        t = str(input_type or "ANY").upper()
        if t == "IMAGE":
            return torch.zeros((1, 64, 64, 3), dtype=torch.float32)
        if t == "MASK":
            return torch.zeros((1, 64, 64), dtype=torch.float32)
        if t == "STRING":
            return ""
        if t in ("INT", "INTEGER"):
            return 0
        if t in ("FLOAT", "DOUBLE"):
            return 0.0
        if t == "BOOLEAN":
            return False
        if t == "LATENT":
            return {"samples": torch.zeros((1, 4, 1, 1), dtype=torch.float32)}
        if t in ("CONDITIONING", "CONDITION"):
            return []
        # MODEL / CLIP / VAE 及未知复杂类型不能凭空构造有效对象。
        return None

    @staticmethod
    def _runtime_type(value, declared_type):
        t = str(declared_type or "ANY").upper()
        if t not in ("ANY", "*") or value is None:
            return "ANY" if t == "*" else t
        if torch.is_tensor(value):
            if value.ndim >= 4 and value.shape[-1] in (1, 3, 4):
                return "IMAGE"
            if value.ndim in (2, 3):
                return "MASK"
        if isinstance(value, dict) and "samples" in value:
            return "LATENT"
        if isinstance(value, bool):
            return "BOOLEAN"
        if isinstance(value, int):
            return "INT"
        if isinstance(value, float):
            return "FLOAT"
        if isinstance(value, str):
            return "STRING"
        return "ANY"

    def check(self, Any=None, zzj_input_type="ANY", **kwargs):
        # 前端会把插槽显示名改成中文名称，ComfyUI 用该名称作为执行参数名，这里兼容动态名称。
        if Any is None and kwargs:
            for key, value in kwargs.items():
                if key != "zzj_input_type":
                    Any = value
                    if str(zzj_input_type).upper() == "ANY":
                        zzj_input_type = {
                            "图像": "IMAGE", "遮罩": "MASK", "音频": "AUDIO",
                            "视频": "VIDEO", "模型": "MODEL", "CLIP": "CLIP",
                            "VAE": "VAE", "字符串": "STRING", "条件": "CONDITIONING",
                            "Latent": "LATENT", "整数": "INT", "浮点": "FLOAT",
                            "布尔": "BOOLEAN", "Any": "ANY",
                        }.get(key, key)
                    break
        input_type = self._runtime_type(Any, zzj_input_type)
        if input_type == "MASK":
            # Qwen Image 2.1 RGBA 输出重载为遮罩时可能残留极小的 alpha 残差，
            # 在判定或透传前先移除视觉上仍呈黑色的值。
            Any = self._clean_mask_tensor(Any)
        empty = self._is_empty(Any, input_type)
        if not empty:
            return (Any, True)
        # 空 MASK 保留清理后的原尺寸对象；None 则生成 64x64 黑遮罩。
        if input_type == "MASK" and Any is not None:
            return (Any, False)
        if Any is None and input_type == "ANY":
            return (None, False)
        return (self._placeholder(input_type), False)


class ZzjRouteBlocker:
    """按开关透传、输出空值或静默阻断一条 Any 类型线路。"""

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "是否阻断": (
                    "BOOLEAN",
                    {
                        "default": False,
                        "label_on": "阻断",
                        "label_off": "通过",
                    },
                ),
                "阻断模式": (
                    ["仅输出空值", "中断后续分支"],
                    {"default": "仅输出空值"},
                ),
            },
            "optional": {
                "any": (ANY,),
            },
        }

    RETURN_TYPES = (ANY,)
    RETURN_NAMES = ("any",)
    FUNCTION = "route"
    DESCRIPTION = "按开关透传任意输入，或输出空值/静默阻断该线路。"
    CATEGORY = "zzj/逻辑"

    @classmethod
    def VALIDATE_INPUTS(cls, input_types):
        return True

    @staticmethod
    def route(any=None, 是否阻断=False, 阻断模式="仅输出空值"):
        if not 是否阻断:
            return (any,)
        if 阻断模式 == "仅输出空值":
            return (None,)
        # ComfyUI 原生的静默执行阻断，效果等同于 Ctrl+M 禁用后续线路。
        if isinstance(ExecutionBlocker, type):
            return (ExecutionBlocker(None),)
        return (None,)

# -*- coding: utf-8 -*-
"""
zzj提示词+图像+分辨率（ZzjPromptImageResolution）

紧凑的提示词 + 最多十张可选图像 + 输出尺寸选择器：
- 提示词支持 @图N / @图像N 引用，运行时自动替换为 <Picture N>。
- 图像可来自导入（images JSON）或外部 IMAGE 输入，支持最大边限制与对齐倍数。
- 分辨率支持 边长像素 / 自定义宽高 / 百万像素 三种模式，可选「使用图像 1 分辨率」。
- 输出 width / height / prompt + image_1..image_10。

交互思路参考 Time-image（https://github.com/shiguanggougouo/Time-image）
的 PromptImageResolution 独立实现。
"""

import json
import math
import re

import torch
import torch.nn.functional as F

import nodes


_ASPECTS = {
    "1:1": (1, 1), "3:2": (3, 2), "2:3": (2, 3),
    "4:3": (4, 3), "3:4": (3, 4), "16:9": (16, 9),
    "9:16": (9, 16), "2:1": (2, 1), "1:2": (1, 2),
    "21:9": (21, 9), "9:21": (9, 21),
}

_SNAP_MULTIPLES = (8, 16, 32, 64)


def _snap_to_multiple(image, multiple):
    """把图像每条边向上对齐到 multiple 的整数倍，反射填充补足（等价 smart_fill）。"""
    height, width = image.shape[1:3]
    target_w = math.ceil(width / multiple) * multiple
    target_h = math.ceil(height / multiple) * multiple
    if (target_w, target_h) == (width, height):
        return image

    # 等比缩放到不超过目标尺寸的最大整数尺寸，再反射填充到目标尺寸。
    scale = min(target_w / width, target_h / height)
    resized_w = max(1, int(width * scale))
    resized_h = max(1, int(height * scale))
    if (resized_w, resized_h) != (width, height):
        image = F.interpolate(
            image.movedim(-1, 1), size=(resized_h, resized_w),
            mode="bicubic", align_corners=False, antialias=True,
        ).movedim(1, -1).clamp(0, 1)

    pad_w = target_w - resized_w
    pad_h = target_h - resized_h
    if pad_w or pad_h:
        left, top = pad_w // 2, pad_h // 2
        right, bottom = pad_w - left, pad_h - top
        # reflect 要求每侧 pad < 尺寸，超限时退回 replicate（仅极小图会遇到）。
        mode = "reflect"
        if pad_w >= resized_w or pad_h >= resized_h:
            mode = "replicate"
        image = F.pad(
            image.movedim(-1, 1), (left, right, top, bottom), mode=mode
        ).movedim(1, -1)
    return image.clamp(0, 1)


class ZzjPromptImageResolution:
    """紧凑提示词 + 最多十张可选图像 + 输出尺寸选择器。"""

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "prompt": ("STRING", {"multiline": True, "default": ""}),
                "aspect_ratio": (list(_ASPECTS), {"default": "1:1"}),
                "edge_limit": (["最小边", "最大边"], {"default": "最大边"}),
                "edge_resolution": ("INT", {"default": 1024, "min": 64, "max": 16384, "step": 1}),
                "resolution_mode": (["边长像素", "自定义宽高", "百万像素"], {"default": "边长像素"}),
                "megapixels": ("FLOAT", {"default": 1.0, "min": 0.1, "max": 32.0, "step": 0.1}),
                "round_to_multiple": (["OFF", 8, 16, 32, 64], {"default": 32}),
                "enable_images": ("BOOLEAN", {"default": False}),
                "limit_image_max_edge": ("BOOLEAN", {"default": False}),
                "image_max_edge": ([512, 640, 768, 896, 1024, 1280, 1536, 1792, 2048, 2560, 3072, 4096], {"default": 2048}),
                "enable_resolution": ("BOOLEAN", {"default": False}),
                "use_image1_resolution": ("BOOLEAN", {"default": False}),
                "image_snap_multiple": (["OFF", 8, 16, 32, 64], {"default": "OFF"}),
                "images": ("STRING", {"default": "", "multiline": True}),
                "custom_width": ("INT", {"default": 1024, "min": 1, "max": 32768, "step": 1}),
                "custom_height": ("INT", {"default": 1024, "min": 1, "max": 32768, "step": 1}),
            },
            "optional": {
                "image_1": ("IMAGE",),
                "image_2": ("IMAGE",),
                "image_3": ("IMAGE",),
                "image_4": ("IMAGE",),
                "image_5": ("IMAGE",),
                "image_6": ("IMAGE",),
                "image_7": ("IMAGE",),
                "image_8": ("IMAGE",),
                "image_9": ("IMAGE",),
                "image_10": ("IMAGE",),
            },
        }

    RETURN_TYPES = ("INT", "INT", "STRING") + ("IMAGE",) * 10
    RETURN_NAMES = ("width", "height", "prompt") + tuple(f"image_{i}" for i in range(1, 11))
    FUNCTION = "build"
    CATEGORY = "zzj/图片"
    DESCRIPTION = (
        "紧凑提示词 + 最多十张可选图像 + 输出尺寸选择器。提示词用 @图N / @图像N 引用导入"
        "图片；分辨率支持边长像素、自定义宽高、百万像素，可对齐倍数或使用图像 1 的分辨率。"
    )

    def build(self, prompt, aspect_ratio, edge_limit, edge_resolution,
              resolution_mode="边长像素", megapixels=1.0, round_to_multiple=32,
              enable_images=False, limit_image_max_edge=False,
              image_max_edge=2048, enable_resolution=False,
              use_image1_resolution=False, image_snap_multiple="OFF", images="",
              custom_width=1024, custom_height=1024,
              image_1=None, image_2=None, image_3=None, image_4=None, image_5=None,
              image_6=None, image_7=None, image_8=None, image_9=None, image_10=None):
        if aspect_ratio not in _ASPECTS:
            raise ValueError(f"Unknown aspect ratio: {aspect_ratio}")
        if resolution_mode not in ("边长像素", "百万像素", "自定义宽高"):
            raise ValueError(f"Unknown resolution mode: {resolution_mode}")
        if round_to_multiple != "OFF" and int(round_to_multiple) not in _SNAP_MULTIPLES:
            raise ValueError("分辨率对齐倍数必须是 OFF、8、16、32 或 64。")

        try:
            image_items = json.loads(images) if images else []
        except (TypeError, json.JSONDecodeError):
            image_items = [{"name": name, "enabled": True} for name in images.splitlines() if name.strip()]
        image_items = image_items[:10]

        external_images = (image_1, image_2, image_3, image_4, image_5,
                           image_6, image_7, image_8, image_9, image_10)

        snap = None
        if image_snap_multiple != "OFF":
            snap = int(image_snap_multiple)
            if snap not in _SNAP_MULTIPLES:
                raise ValueError("图像对齐倍数必须是 OFF、8、16、32 或 64。")

        loaded = []
        first_image = None
        for index, external in enumerate(external_images):
            tensor = None
            if external is not None:
                # 已连接的输入口始终控制对应输出槽。
                tensor = external
                if enable_images:
                    tensor = self._apply_image_options(tensor, limit_image_max_edge, image_max_edge, snap)
            elif index < len(image_items):
                item = image_items[index]
                enabled = bool(item.get("enabled", True))
                needs_for_resolution = enable_resolution and enable_images and use_image1_resolution and index == 0
                if (enable_images and enabled) or needs_for_resolution:
                    tensor, _mask = nodes.LoadImage().load_image(item["name"])
                    if enable_images:
                        tensor = self._apply_image_options(tensor, limit_image_max_edge, image_max_edge, snap)
            if index == 0:
                first_image = tensor if (enable_images or external is not None) else None
            loaded.append(tensor if (enable_images or external is not None) else None)

        if enable_resolution and enable_images and use_image1_resolution:
            if first_image is None:
                raise ValueError("启用“使用图像 1 分辨率”时，请先导入图像 1。")
            height, width = first_image.shape[1:3]
        else:
            ratio_w, ratio_h = _ASPECTS[aspect_ratio] if enable_resolution else (1, 1)
            ratio = ratio_w / ratio_h
            multiple = round_to_multiple if enable_resolution else 32
            if enable_resolution and resolution_mode == "自定义宽高":
                width = max(1, int(custom_width))
                height = max(1, int(custom_height))
            elif enable_resolution and resolution_mode == "百万像素":
                area = max(0.1, float(megapixels)) * 1_000_000
                width = math.sqrt(area * ratio)
                height = width / ratio
            else:
                edge = int(edge_resolution) if enable_resolution else 1024
                if enable_resolution and edge_limit == "最小边":
                    width, height = (edge * ratio, edge) if ratio >= 1 else (edge, edge / ratio)
                else:
                    width, height = (edge, edge / ratio) if ratio >= 1 else (edge * ratio, edge)
            if multiple == "OFF":
                width = max(1, int(math.floor(width + 0.5)))
                height = max(1, int(math.floor(height + 0.5)))
            else:
                multiple = int(multiple)
                width = max(multiple, int(math.floor(width / multiple + 0.5)) * multiple)
                height = max(multiple, int(math.floor(height / multiple + 0.5)) * multiple)

        prompt = re.sub(r"@图(?:像)?\s*(\d+)", r"<Picture \1>", prompt)
        # 输出保持稳定槽位；未使用的图像输出为 None。
        return (width, height, prompt, *(loaded + [None] * (10 - len(loaded))))

    @staticmethod
    def _apply_image_options(tensor, limit_image_max_edge, image_max_edge, snap):
        if limit_image_max_edge:
            tensor = ZzjPromptImageResolution._limit_long_edge(tensor, int(image_max_edge))
        if snap:
            tensor = _snap_to_multiple(tensor, snap)
        return tensor

    @staticmethod
    def _limit_long_edge(image, max_edge):
        if max_edge < 1:
            raise ValueError("图像最大边必须大于 0")
        height, width = image.shape[1:3]
        long_edge = max(width, height)
        if long_edge <= max_edge:
            return image
        scale = max_edge / long_edge
        target_width = max(1, int(round(width * scale)))
        target_height = max(1, int(round(height * scale)))
        resized = F.interpolate(
            image.movedim(-1, 1), size=(target_height, target_width),
            mode="bicubic", align_corners=False, antialias=True,
        ).movedim(1, -1)
        return resized.clamp(0, 1)

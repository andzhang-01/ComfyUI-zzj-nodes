# -*- coding: utf-8 -*-
"""zzj空值安全批量图像：合并最多 6 路图像输入，自动跳过未连接/空通道。

参考 Time-image 的 TimeCharStudioImageBatch 交互思路，按 zzj 规范独立重写实现。
"""

import torch

from ._zzj_common import empty_image_placeholder


class ZzjNullSafeBatch:
    """把已连接的图像批量合并，空通道自动跳过；全部为空时返回 64x64 占位图（不再返回 None）。"""

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {},
            "optional": {f"image{i}": ("IMAGE",) for i in range(6)},
        }

    RETURN_TYPES = ("IMAGE",)
    RETURN_NAMES = ("图像",)
    FUNCTION = "batch"
    CATEGORY = "zzj/图片"
    DESCRIPTION = "批量合并最多 6 路图像输入，自动跳过未连接或空的通道；全部为空时输出 1x64x64 占位图，避免下游拿到 None。"

    def batch(self, **kwargs):
        images = [
            kwargs.get(f"image{i}")
            for i in range(6)
            if kwargs.get(f"image{i}") is not None and kwargs.get(f"image{i}").shape[0] > 0
        ]
        if not images:
            # 统一空值契约：返回占位张量而非 None，下游不会因 None 崩溃
            return (empty_image_placeholder(),)

        import comfy.utils

        target = images[0]
        target_height, target_width = target.shape[1:3]
        target_channels = max(image.shape[-1] for image in images)

        aligned = []
        for image in images:
            channels = image.shape[-1]
            if channels < target_channels:
                image = torch.nn.functional.pad(image, (0, target_channels - channels), value=1.0)
            if image.shape[1:3] != (target_height, target_width):
                image = comfy.utils.common_upscale(
                    image.movedim(-1, 1), target_width, target_height, "bilinear", "center"
                ).movedim(1, -1)
            aligned.append(image)
        return (torch.cat(aligned, dim=0),)

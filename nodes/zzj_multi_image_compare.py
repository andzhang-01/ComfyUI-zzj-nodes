# -*- coding: utf-8 -*-
"""
zzj多图对比（ZzjMultiImageCompare）

「只看结果」的末端显示节点：只接一张来自「zzj多图排版」的 IMAGE，
用 ComfyUI 原生图像预览显示，经典画布与 Nodes 2.0 行为一致，无计算输出。

交互思路参考 Time-image（https://github.com/shiguanggougouo/Time-image）
的 TimeMultiImageCompare 独立实现。
"""

import torch

import nodes


class ZzjMultiImageCompare:
    """显示已拼好的横向对比图，仅一个 IMAGE 输入，无 widget、无自定义画布。"""

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "image": ("IMAGE",),
            }
        }

    RETURN_TYPES = ()
    OUTPUT_NODE = True
    FUNCTION = "show"
    CATEGORY = "zzj/图片"
    DESCRIPTION = (
        "多图对比（只看结果）。把 zzj多图排版 输出的横向对比图接进来，用 ComfyUI "
        "原生图像预览显示，经典画布与 Nodes 2.0 都一致。只有一个必需输入，没有计算输出。"
    )

    def show(self, image):
        if not isinstance(image, torch.Tensor):
            raise ValueError("请输入 IMAGE 类型 / Connect an IMAGE input.")
        if image.ndim != 4 or image.shape[-1] not in (1, 3, 4):
            raise ValueError(
                f"IMAGE 维度应为 [B,H,W,C] 且通道为 1/3/4；实际为 {tuple(image.shape)}"
            )
        preview = image.detach().to(device="cpu", dtype=torch.float32).clamp(0, 1)
        if preview.shape[-1] == 1:
            preview = preview.repeat(1, 1, 1, 3)
        elif preview.shape[-1] == 4:
            preview = preview[..., :3]
        saved = nodes.PreviewImage().save_images(preview.contiguous())
        return {"ui": {"images": saved["ui"]["images"]}, "result": ()}

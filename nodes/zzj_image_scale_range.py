# -*- coding: utf-8 -*-
import torch
import numpy as np
from PIL import Image

HIGH_QUALITY_INTERPOLATION = Image.LANCZOS
MASK_INTERPOLATION = Image.BILINEAR


class ZzjImageScaleRange:

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {},
            "optional": {
                "图像": ("IMAGE",),
                "遮罩": ("MASK",),
                "限制模式": (["长边", "短边", "宽度", "高度", "宽度与高度"], {"default": "长边"}),
                "最小尺寸": ("INT", {"default": 1024, "min": 10, "max": 10240, "step": 1}),
                "最大尺寸": ("INT", {"default": 3000, "min": 10, "max": 10240, "step": 1}),
                "整除数": ("INT", {"default": 0, "min": 0, "max": 512, "step": 1}),
            },
        }

    RETURN_TYPES = ("IMAGE", "MASK")
    RETURN_NAMES = ("图像", "遮罩")
    FUNCTION = "resize_image_range"
    CATEGORY = "zzj/图片"
    DESCRIPTION = "把图像与遮罩尺寸限制到指定范围 - 支持多种限制模式的高质量图像缩放"

    def resize_image_range(self, 图像=None, 遮罩=None, 限制模式="长边", 最小尺寸=1024, 最大尺寸=3000, 整除数=0):
        if 图像 is None and 遮罩 is None:
            return (None, None)

        if 图像 is not None and 遮罩 is not None:
            batch_size_img = 图像.shape[0] if 图像.ndim == 4 else 1
            batch_size_mask = 遮罩.shape[0] if 遮罩.ndim == 3 else 1

            if batch_size_img != batch_size_mask:
                raise ValueError(f"错误: 图像和遮罩的批次大小不匹配: 图像={batch_size_img}, 遮罩={batch_size_mask}")

        最小尺寸 = max(1, 最小尺寸)
        最大尺寸 = max(最小尺寸, 最大尺寸)

        resized_images = []
        if 图像 is not None:
            for img in 图像:
                resized_img = self.resize_single_image(img, 限制模式, 最小尺寸, 最大尺寸, 整除数, True)
                resized_images.append(resized_img)

            if resized_images:
                resized_images = torch.cat(resized_images, dim=0)
            else:
                resized_images = None

        resized_masks = []
        if 遮罩 is not None:
            all_black_mask = True
            for mask in 遮罩:
                if not self.is_black_mask(mask):
                    all_black_mask = False
                    break

            if not all_black_mask:
                for mask in 遮罩:
                    if mask.ndim == 2:
                        mask = mask.unsqueeze(-1)

                    resized_mask = self.resize_single_image(mask, 限制模式, 最小尺寸, 最大尺寸, 整除数, False)
                    resized_masks.append(resized_mask)

                if resized_masks:
                    resized_masks = torch.cat(resized_masks, dim=0)
                    if resized_masks.shape[-1] == 1:
                        resized_masks = resized_masks.squeeze(-1)
                else:
                    resized_masks = None
            else:
                resized_masks = None
        else:
            resized_masks = None

        if 图像 is not None and (遮罩 is None or (遮罩 is not None and self.is_black_mask(遮罩))):
            if resized_images is not None:
                batch_size = resized_images.shape[0]
                height = resized_images.shape[1]
                width = resized_images.shape[2]
                resized_masks = torch.zeros((batch_size, height, width), dtype=torch.float32)

        if 图像 is None and resized_masks is not None:
            resized_images = None

        return (resized_images, resized_masks)

    def is_black_mask(self, mask_tensor):
        if mask_tensor is None:
            return True

        if mask_tensor.ndim == 3:
            for i in range(mask_tensor.shape[0]):
                if torch.any(mask_tensor[i] > 0.01):
                    return False
            return True
        elif mask_tensor.ndim == 2:
            return not torch.any(mask_tensor > 0.01)
        return False

    def resize_single_image(self, img_tensor, 限制模式, 最小尺寸, 最大尺寸, 整除数, is_image=True):
        if is_image:
            img_pil = Image.fromarray((img_tensor.cpu().numpy() * 255).astype(np.uint8))
        else:
            if img_tensor.shape[-1] == 1:
                mask_array = (img_tensor.cpu().numpy().squeeze(-1) * 255).astype(np.uint8)
            else:
                mask_array = (img_tensor.cpu().numpy() * 255).astype(np.uint8)
            img_pil = Image.fromarray(mask_array, mode='L')

        original_width, original_height = img_pil.size
        原始比例 = original_width / original_height

        目标宽度, 目标高度 = self.calculate_target_size(
            original_width, original_height, 限制模式, 最小尺寸, 最大尺寸, 原始比例,
        )

        if 整除数 > 0:
            目标宽度, 目标高度 = self.apply_divisor_with_crop(
                目标宽度, 目标高度, 整除数, 原始比例,
            )

        目标宽度 = max(1, 目标宽度)
        目标高度 = max(1, 目标高度)

        interpolation = HIGH_QUALITY_INTERPOLATION if is_image else MASK_INTERPOLATION

        scaled_pil = self.resize_with_aspect_ratio(img_pil, 目标宽度, 目标高度, interpolation)

        if 整除数 > 0:
            scaled_pil = self.center_crop_to_divisor(scaled_pil, 整除数)

        if is_image:
            resized_array = np.array(scaled_pil).astype(np.float32) / 255.0
            resized_tensor = torch.from_numpy(resized_array)
        else:
            resized_array = np.array(scaled_pil).astype(np.float32) / 255.0
            resized_tensor = torch.from_numpy(resized_array)
            if resized_tensor.ndim == 2:
                resized_tensor = resized_tensor.unsqueeze(-1)

        return resized_tensor.unsqueeze(0)

    def apply_divisor_with_crop(self, 宽度, 高度, 整除数, 原始比例):
        方案1_宽度 = (宽度 // 整除数) * 整除数
        方案1_高度 = int(方案1_宽度 / 原始比例)
        方案1_高度 = (方案1_高度 // 整除数) * 整除数

        方案2_高度 = (高度 // 整除数) * 整除数
        方案2_宽度 = int(方案2_高度 * 原始比例)
        方案2_宽度 = (方案2_宽度 // 整除数) * 整除数

        方案1_面积 = 方案1_宽度 * 方案1_高度
        方案2_面积 = 方案2_宽度 * 方案2_高度
        目标面积 = 宽度 * 高度

        if abs(方案1_面积 - 目标面积) <= abs(方案2_面积 - 目标面积):
            return 方案1_宽度, 方案1_高度
        return 方案2_宽度, 方案2_高度

    def resize_with_aspect_ratio(self, img_pil, 目标宽度, 目标高度, interpolation):
        当前宽度, 当前高度 = img_pil.size
        当前比例 = 当前宽度 / 当前高度
        目标比例 = 目标宽度 / 目标高度

        if 当前比例 > 目标比例:
            缩放高度 = 目标高度
            缩放宽度 = int(缩放高度 * 当前比例)
        else:
            缩放宽度 = 目标宽度
            缩放高度 = int(缩放宽度 / 当前比例)

        scaled_img = img_pil.resize((缩放宽度, 缩放高度), interpolation)
        return scaled_img

    def center_crop_to_divisor(self, img_pil, 整除数):
        当前宽度, 当前高度 = img_pil.size

        裁剪宽度 = (当前宽度 // 整除数) * 整除数
        裁剪高度 = (当前高度 // 整除数) * 整除数

        裁剪宽度 = max(整除数, 裁剪宽度)
        裁剪高度 = max(整除数, 裁剪高度)

        左边 = (当前宽度 - 裁剪宽度) // 2
        上边 = (当前高度 - 裁剪高度) // 2
        右边 = 左边 + 裁剪宽度
        下边 = 上边 + 裁剪高度

        cropped_img = img_pil.crop((左边, 上边, 右边, 下边))
        return cropped_img

    def calculate_target_size(self, 原始宽度, 原始高度, 限制模式, 最小尺寸, 最大尺寸, 原始比例):
        if 限制模式 == "长边":
            长边 = max(原始宽度, 原始高度)
            if 长边 < 最小尺寸:
                缩放比例 = 最小尺寸 / 长边
            elif 长边 > 最大尺寸:
                缩放比例 = 最大尺寸 / 长边
            else:
                缩放比例 = 1.0

            目标宽度 = int(round(原始宽度 * 缩放比例))
            目标高度 = int(round(原始高度 * 缩放比例))

        elif 限制模式 == "短边":
            短边 = min(原始宽度, 原始高度)
            if 短边 < 最小尺寸:
                缩放比例 = 最小尺寸 / 短边
            elif 短边 > 最大尺寸:
                缩放比例 = 最大尺寸 / 短边
            else:
                缩放比例 = 1.0

            目标宽度 = int(round(原始宽度 * 缩放比例))
            目标高度 = int(round(原始高度 * 缩放比例))

        elif 限制模式 == "宽度":
            if 原始宽度 < 最小尺寸:
                缩放比例 = 最小尺寸 / 原始宽度
            elif 原始宽度 > 最大尺寸:
                缩放比例 = 最大尺寸 / 原始宽度
            else:
                缩放比例 = 1.0

            目标宽度 = int(round(原始宽度 * 缩放比例))
            目标高度 = int(round(原始高度 * 缩放比例))

        elif 限制模式 == "高度":
            if 原始高度 < 最小尺寸:
                缩放比例 = 最小尺寸 / 原始高度
            elif 原始高度 > 最大尺寸:
                缩放比例 = 最大尺寸 / 原始高度
            else:
                缩放比例 = 1.0

            目标宽度 = int(round(原始宽度 * 缩放比例))
            目标高度 = int(round(原始高度 * 缩放比例))

        elif 限制模式 == "宽度与高度":
            较小边 = min(原始宽度, 原始高度)
            较大边 = max(原始宽度, 原始高度)

            if 较小边 < 最小尺寸:
                缩放比例 = 最小尺寸 / 较小边
                目标宽度 = int(round(原始宽度 * 缩放比例))
                目标高度 = int(round(原始高度 * 缩放比例))

                if max(目标宽度, 目标高度) > 最大尺寸:
                    pass
            elif 较大边 > 最大尺寸:
                缩放比例 = 最大尺寸 / 较大边
                目标宽度 = int(round(原始宽度 * 缩放比例))
                目标高度 = int(round(原始高度 * 缩放比例))

                if min(目标宽度, 目标高度) < 最小尺寸:
                    缩放比例 = 最小尺寸 / 较小边
                    目标宽度 = int(round(原始宽度 * 缩放比例))
                    目标高度 = int(round(原始高度 * 缩放比例))
            else:
                目标宽度 = 原始宽度
                目标高度 = 原始高度
        else:
            目标宽度 = 原始宽度
            目标高度 = 原始高度

        return 目标宽度, 目标高度

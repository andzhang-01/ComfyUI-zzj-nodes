# -*- coding: utf-8 -*-
import os
import re
import numpy as np
from PIL import Image
import folder_paths


class ZzjImageSaveAdvanced:

    _FORMAT_CHOICES = ["png", "jpg", "jpeg", "webp", "bmp", "gif", "tif", "tiff"]

    def __init__(self):
        self.output_dir = folder_paths.get_output_directory()

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "图像输入": ("IMAGE",),
                "输出路径": ("STRING", {"default": ""}),
                "文件名前缀": ("STRING", {"default": "Image"}),
                "文件名分隔符": ("STRING", {"default": "_"}),
                "文件名自动序号": (["开头", "末尾"], {"default": "末尾"}),
                "文件名序号位数": ("INT", {"default": 2, "min": 1, "max": 8}),
                "dpi": ("INT", {"default": 300, "min": 1, "max": 5000}),
                "质量": ("INT", {"default": 100, "min": 10, "max": 100}),
                "使用原始文件名": ("BOOLEAN", {"default": True}),
                "图片格式": (cls._FORMAT_CHOICES, {"default": "png"}),
            }
        }

    RETURN_TYPES = ("IMAGE",)
    RETURN_NAMES = ("图像输出",)
    FUNCTION = "save_image"
    CATEGORY = "zzj/图片"
    OUTPUT_NODE = True
    DESCRIPTION = "按自定义路径/格式/DPI/序号保存图像（不覆盖同名文件，保留原始文件名时自动追加序号）。输出透传输入图像。"

    def get_next_sequence(self, path, prefix, delimiter, num_digits, img_format):
        pattern = re.compile(
            rf"^{re.escape(prefix)}{re.escape(delimiter)}(\d+)\.{re.escape(img_format)}$",
            flags=re.IGNORECASE,
        )
        existing_files = [f for f in os.listdir(path) if pattern.match(f)]
        max_num = max((int(pattern.match(f).group(1)) for f in existing_files), default=-1)
        return max_num + 1 if max_num != -1 else 1

    def save_image(self, 图像输入, 输出路径, 文件名前缀, 文件名分隔符, 文件名自动序号, 文件名序号位数, dpi, 质量, 使用原始文件名, 图片格式):
        allowed_formats = {'jpg', 'jpeg', 'png', 'bmp', 'gif', 'webp', 'tif', 'tiff'}
        img_format = 图片格式.strip().lower()
        if not img_format or img_format not in allowed_formats:
            raise ValueError(f"无效图片格式：{图片格式}，支持的格式为：{', '.join(allowed_formats)}")

        output_path = 输出路径 if 输出路径 else self.output_dir
        os.makedirs(output_path, exist_ok=True)

        tensor = 图像输入.cpu().numpy().squeeze()
        if tensor.ndim not in (2, 3):
            raise ValueError("输入图像维度必须为2D（灰度）或3D（RGB/RGBA）")

        image_np = np.clip(tensor * 255, 0, 255).astype(np.uint8)

        if image_np.ndim == 3:
            channels = image_np.shape[-1]
            if channels == 4:
                alpha = image_np[..., 3:4].astype(np.float32) / 255.0
                rgb = image_np[..., :3].astype(np.float32)
                unpremultiplied_rgb = np.clip(rgb / np.where(alpha > 0, alpha, 1.0), 0, 255).astype(np.uint8)
                alpha_channel = image_np[..., 3].astype(np.uint8)
                combined = np.concatenate([unpremultiplied_rgb, alpha_channel[..., np.newaxis]], axis=-1)
                pil_image = Image.fromarray(combined, mode='RGBA')
            elif channels == 3:
                pil_image = Image.fromarray(image_np[..., :3], mode='RGB')
            else:
                raise ValueError(f"不支持的通道数：{channels}")
        else:
            pil_image = Image.fromarray(image_np, mode='L')

        if 使用原始文件名:
            # 固定文件名：若同名文件已存在，自动追加序号，避免静默覆盖已有文件
            candidate = f"{文件名前缀}.{img_format}"
            if os.path.exists(os.path.join(output_path, candidate)):
                next_num = self.get_next_sequence(output_path, 文件名前缀, 文件名分隔符, 文件名序号位数, img_format)
                idx = next_num
                while True:
                    num_str = f"{idx:0{文件名序号位数}d}"
                    candidate = f"{文件名前缀}{文件名分隔符}{num_str}.{img_format}"
                    if not os.path.exists(os.path.join(output_path, candidate)):
                        break
                    idx += 1
            filename = candidate
        else:
            next_num = self.get_next_sequence(output_path, 文件名前缀, 文件名分隔符, 文件名序号位数, img_format)
            num_str = f"{next_num:0{文件名序号位数}d}"
            filename = (
                f"{num_str}{文件名分隔符}{文件名前缀}.{img_format}"
                if 文件名自动序号 == "开头"
                else f"{文件名前缀}{文件名分隔符}{num_str}.{img_format}"
            )

        format_mapping = {
            'jpg': 'JPEG',
            'jpeg': 'JPEG',
            'png': 'PNG',
            'bmp': 'BMP',
            'gif': 'GIF',
            'webp': 'WEBP',
            'tif': 'TIFF',
            'tiff': 'TIFF',
        }
        pil_format = format_mapping[img_format]

        save_args = {}
        if pil_format in ["JPEG", "WEBP"]:
            save_args["quality"] = 质量
        if pil_format == "WEBP":
            save_args["lossless"] = False
        if pil_format == "TIFF":
            save_args["compression"] = "tiff_deflate"

        if pil_format in ["JPEG", "BMP"] and pil_image.mode == 'RGBA':
            pil_image = pil_image.convert('RGB')
        elif pil_format == "PNG" and pil_image.mode == 'RGBA':
            pass

        full_path = os.path.join(output_path, filename)
        pil_image.save(
            full_path,
            format=pil_format,
            dpi=(dpi, dpi),
            **save_args,
        )

        return (图像输入,)

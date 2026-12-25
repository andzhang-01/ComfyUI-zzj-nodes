# -*- coding: utf-8 -*-
import os
import random
import threading
import torch
import numpy as np
from PIL import Image, ImageOps


class ZzjLoadBatchImage:
    """zzj 智能图像批次加载器，支持 EXIF 方向校正、格式筛选与图片总数统计"""

    # ComfyUI 每次执行都会新建节点实例（实例属性不跨执行保留），
    # 因此「递增模式」的计数必须放在类级别，并按节点 unique_id 隔离。
    _递增状态 = {}
    _状态锁 = threading.Lock()

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "文件夹路径": ("STRING", {
                    "default": "",
                    "folder_media": "",
                    "display_name": "图片目录",
                }),
                "起始索引": ("INT", {
                    "default": 0,
                    "min": 0,
                    "display_name": "开始索引",
                }),
                "加载模式": (["单张模式", "递增模式"], {"default": "递增模式"}),
                "保留透明通道": ("BOOLEAN", {
                    "default": False,
                    "display_name": "RGBA模式",
                }),
                "包含子文件夹": ("BOOLEAN", {
                    "default": True,
                    "display_name": "扫描子目录",
                }),
                "显示扩展名": ("BOOLEAN", {
                    "default": False,
                    "display_name": "文件名含后缀",
                }),
                "自定义扩展名": ("STRING", {
                    "default": "",
                    "display_name": "强制扩展名",
                }),
                "重置递增": ("BOOLEAN", {
                    "default": False,
                    "display_name": "重置递增序号",
                }),
                "seed": ("INT", {
                    "default": 0,
                    "min": 0,
                    "max": 0xffffffffffffffff,
                    "display_name": "随机种子",
                }),
                "图像筛选": (["全部", "JPG", "PNG", "BMP", "GIF", "TIFF", "Webp", "JPG和PNG"], {
                    "default": "全部",
                    "display_name": "图像筛选",
                }),
            },
            "hidden": {
                "unique_id": "UNIQUE_ID",
            },
        }

    RETURN_TYPES = ("IMAGE", "STRING", "STRING", "STRING", "STRING", "INT", "INT")
    RETURN_NAMES = ("图像", "文件名", "图像路径", "扩展名", "路径+文件名", "序号", "图像总数")
    FUNCTION = "加载图片"
    CATEGORY = "zzj/图片"
    DESCRIPTION = "按目录批量/单张加载图片；递增模式每次排队按序推进，seed 用于在递增模式下随机选图（seed=0 关闭随机）。"

    @classmethod
    def IS_CHANGED(cls, 文件夹路径="", 起始索引=0, 加载模式="递增模式", 重置递增=False,
                   seed=0, 保留透明通道=False, 包含子文件夹=False, 显示扩展名=False,
                   自定义扩展名="", 图像筛选="全部", unique_id=None):
        """缓存键：
        - 已加载的目录/筛选等配置变化时自然失效；
        - 递增模式用「当前计数」做指纹，保证每次排队都重新执行；
        - 其余模式用稳定指纹，避免无谓重复执行。
        """
        if 加载模式 == "递增模式":
            with cls._状态锁:
                state = cls._递增状态.get(str(unique_id), {})
                return (文件夹路径, 起始索引, 加载模式, 重置递增, seed, state.get("total", 0))
        return (文件夹路径, 起始索引, 加载模式, 保留透明通道, 包含子文件夹, 显示扩展名, 自定义扩展名, seed, 图像筛选)

    def 加载图片(self, 文件夹路径, 起始索引, 加载模式, 保留透明通道, 包含子文件夹, 显示扩展名, 自定义扩展名, 重置递增, seed, 图像筛选, unique_id=None):
        有效后缀 = self.获取有效后缀(图像筛选)
        图片列表 = self.遍历目录(文件夹路径, 包含子文件夹, 有效后缀)
        if not 图片列表:
            raise ValueError("❌❌ 目录中未发现符合筛选条件的图片文件")
        总数 = len(图片列表)

        key = str(unique_id)
        with self._状态锁:
            state = self._递增状态.setdefault(key, {"total": 0, "mode": None, "reset": False})
            if state["mode"] != 加载模式:
                state["total"] = 0
                state["mode"] = 加载模式
            if 重置递增 and not state["reset"]:
                state["total"] = 0
            state["reset"] = bool(重置递增)

            if 加载模式 == "递增模式":
                if 重置递增:
                    state["total"] = 0
                    实际索引 = 起始索引 % 总数
                    序号 = 实际索引 + 1
                else:
                    state["total"] += 1
                    实际索引 = (起始索引 + state["total"] - 1) % 总数
                    序号 = state["total"] % 总数 or 总数
                    if seed:
                        # 递增模式下的随机选图：用同一 seed + 序号派生稳定索引，结果可复现
                        实际索引 = random.Random(f"{seed}-{state['total']}").randrange(总数)
                        序号 = 实际索引 + 1
            else:
                实际索引 = 起始索引 % 总数
                序号 = 实际索引 + 1

            if 重置递增:
                state["reset"] = False

        选中路径 = 图片列表[实际索引]

        图像对象 = Image.open(选中路径)
        图像对象 = ImageOps.exif_transpose(图像对象)
        图像对象 = 图像对象.convert("RGBA" if 保留透明通道 else "RGB")
        图像张量 = torch.from_numpy(np.array(图像对象).astype(np.float32) / 255.0)[None,]

        基础路径 = os.path.normpath(文件夹路径)
        相对路径 = os.path.relpath(选中路径, 基础路径).replace("\\", "/")

        文件名带后缀 = os.path.basename(选中路径)
        文件名 = 文件名带后缀 if 显示扩展名 else os.path.splitext(文件名带后缀)[0]

        原始扩展名 = os.path.splitext(文件名带后缀)[1][1:]
        最终扩展名 = 自定义扩展名.strip() or 原始扩展名

        return (图像张量, 文件名, os.path.dirname(选中路径), 最终扩展名, 相对路径, 序号, 总数)

    def 遍历目录(self, 路径, 包含子目录, 有效后缀集合):
        文件列表 = []
        if os.path.isdir(路径):
            walk_method = os.walk(路径) if 包含子目录 else [next(os.walk(路径))]
            for 根目录, _, 文件 in walk_method:
                文件列表.extend(
                    os.path.join(根目录, f)
                    for f in 文件
                    if os.path.splitext(f)[-1].lower() in 有效后缀集合
                )
        return sorted(文件列表)

    def 获取有效后缀(self, 筛选选项):
        所有支持后缀 = {'.png', '.jpg', '.jpeg', '.bmp', '.gif', '.webp', '.tiff', '.tif'}

        if 筛选选项 == "全部":
            return 所有支持后缀
        elif 筛选选项 == "JPG":
            return {'.jpg', '.jpeg'}
        elif 筛选选项 == "PNG":
            return {'.png'}
        elif 筛选选项 == "BMP":
            return {'.bmp'}
        elif 筛选选项 == "GIF":
            return {'.gif'}
        elif 筛选选项 == "TIFF":
            return {'.tiff', '.tif'}
        elif 筛选选项 == "Webp":
            return {'.webp'}
        elif 筛选选项 == "JPG和PNG":
            return {'.jpg', '.jpeg', '.png'}
        return 所有支持后缀

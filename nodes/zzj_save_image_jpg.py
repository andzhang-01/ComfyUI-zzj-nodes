# -*- coding: utf-8 -*-
import os
import re
import shutil
from datetime import datetime
from PIL import Image
import numpy as np


class ZzjSaveImageJPG:
    """zzj 保存图像 JPG"""

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "图像": ("IMAGE",),
                "文件名前缀": ("STRING", {"default": "ComfyUI"}),
            },
        }

    RETURN_TYPES = ()
    RETURN_NAMES = ()
    FUNCTION = "保存_jpg"
    CATEGORY = "zzj/图片"
    OUTPUT_NODE = True
    DESCRIPTION = """保持图像画质不变，保存为体积非常小的JPG格式

自定义文件名变量：
① %date:yyyymmdd% - 年月日；%time:hhmmss% - 时分秒
② %INDEX% - 当前图片序号
③ %BATCH_SIZE% - 批次大小
④ %BATCH_INDEX% - 批次内序号
举例：
 %date:yyyy年M月dd日%/测试_%time:hhmmss% → 在output下自动新建"2026年1月20日"文件夹，并保存为：测试_143022.jpg
 %date:YYmmdd%/%date:mmdd%-%time:hhmmss% → 在output下新建"260120"文件夹，并保存为：0120-143022.jpg
 （支持绝对路径）D:\桌面\批量输出\高清_%time:h时m分s秒% → D:\桌面\批量输出\高清_8时12分56秒.jpg
"""

    def 保存_jpg(cls, 图像, 文件名前缀):
        文件名前缀 = 文件名前缀.strip()
        当前时间 = datetime.now()
        文件名前缀 = cls.处理日期时间变量(文件名前缀, 当前时间)

        是否是绝对路径 = os.path.isabs(文件名前缀)
        路径, 文件名模式 = cls.分离路径和文件名(文件名前缀, 是否是绝对路径)

        if 是否是绝对路径:
            输出目录 = 路径
            预览目录 = os.path.join("output", "preview_absolute")
        else:
            输出目录 = os.path.join("output", 路径) if 路径 else "output"
            预览目录 = 输出目录

        if not os.path.exists(输出目录):
            os.makedirs(输出目录, exist_ok=True)

        if 是否是绝对路径 and not os.path.exists(预览目录):
            os.makedirs(预览目录, exist_ok=True)

        批次大小 = 图像.shape[0]
        已保存图像列表 = []

        for 索引 in range(批次大小):
            单张图像 = 图像[索引]
            图像数组 = (单张图像.cpu().numpy() * 255).astype(np.uint8)

            if 图像数组.shape[-1] == 4:
                pil图像 = Image.fromarray(图像数组).convert("RGB")
            else:
                pil图像 = Image.fromarray(图像数组)

            文件名 = cls.格式化文件名(文件名模式, 当前时间, 索引, 批次大小)
            文件名完整 = cls.确保文件名唯一(输出目录, 文件名)
            文件路径 = os.path.join(输出目录, 文件名完整)

            pil图像.save(文件路径, format="JPEG", quality=90, optimize=True, subsampling=1)

            if 是否是绝对路径:
                预览文件路径 = os.path.join(预览目录, 文件名完整)
                预览文件名完整 = cls.确保文件名唯一(预览目录, 文件名)
                预览文件路径 = os.path.join(预览目录, 预览文件名完整)
                shutil.copy2(文件路径, 预览文件路径)
                子文件夹 = "preview_absolute"
            else:
                子文件夹 = 路径 if 路径 else ""

            已保存图像列表.append({
                "filename": 文件名完整 if not 是否是绝对路径 else 预览文件名完整,
                "subfolder": 子文件夹,
                "type": "output",
            })

        return {
            "ui": {
                "images": 已保存图像列表,
            },
            "result": (),
        }

    def 处理日期时间变量(cls, 字符串, 当前时间):
        def 替换日期变量(匹配):
            格式 = 匹配.group(1)
            return cls.自定义日期格式化(格式, 当前时间)

        def 替换时间变量(匹配):
            格式 = 匹配.group(1)
            return cls.自定义时间格式化(格式, 当前时间)

        字符串 = re.sub(r'%date:([^%]+)%', 替换日期变量, 字符串, flags=re.IGNORECASE)
        字符串 = re.sub(r'%time:([^%]+)%', 替换时间变量, 字符串, flags=re.IGNORECASE)
        return 字符串

    def 自定义日期格式化(cls, 格式, 当前时间):
        年 = 当前时间.year
        月 = 当前时间.month
        日 = 当前时间.day
        结果 = 格式

        结果 = 结果.replace('yyyy', f'{年:04d}').replace('YYYY', f'{年:04d}')
        结果 = 结果.replace('yy', f'{年 % 100:02d}').replace('YY', f'{年 % 100:02d}')

        结果 = 结果.replace('MM', f'{月:02d}').replace('mm', f'{月:02d}')
        if 'M' in 结果 and 'MM' not in 结果:
            结果 = 结果.replace('M', f'{月}')
        if 'm' in 结果 and 'mm' not in 结果:
            结果 = 结果.replace('m', f'{月}')

        结果 = 结果.replace('DD', f'{日:02d}').replace('dd', f'{日:02d}')
        if 'D' in 结果 and 'DD' not in 结果:
            结果 = 结果.replace('D', f'{日}')
        if 'd' in 结果 and 'dd' not in 结果:
            结果 = 结果.replace('d', f'{日}')

        return 结果

    def 自定义时间格式化(cls, 格式, 当前时间):
        小时 = 当前时间.hour
        分钟 = 当前时间.minute
        秒 = 当前时间.second
        结果 = 格式

        结果 = 结果.replace('HH', f'{小时:02d}').replace('hh', f'{小时:02d}')
        if 'H' in 结果 and 'HH' not in 结果:
            结果 = 结果.replace('H', f'{小时}')
        if 'h' in 结果 and 'hh' not in 结果:
            结果 = 结果.replace('h', f'{小时}')

        结果 = 结果.replace('MM', f'{分钟:02d}').replace('mm', f'{分钟:02d}')
        if 'M' in 结果 and 'MM' not in 结果:
            结果 = 结果.replace('M', f'{分钟}')
        if 'm' in 结果 and 'mm' not in 结果:
            结果 = 结果.replace('m', f'{分钟}')

        结果 = 结果.replace('SS', f'{秒:02d}').replace('ss', f'{秒:02d}')
        if 'S' in 结果 and 'SS' not in 结果:
            结果 = 结果.replace('S', f'{秒}')
        if 's' in 结果 and 'ss' not in 结果:
            结果 = 结果.replace('s', f'{秒}')

        return 结果

    def 清理路径(cls, 路径, 是否是绝对路径=False):
        if not 路径:
            return ""
        if 是否是绝对路径 and ':' in 路径:
            盘符, 剩余路径 = 路径.split(':', 1)
            盘符 += ':'
            清理后的剩余路径 = cls.清理路径部分(剩余路径)
            return 盘符 + 清理后的剩余路径
        return cls.清理路径部分(路径)

    def 清理路径部分(cls, 路径):
        路径部分 = 路径.replace('\\', '/').split('/')
        清理后的路径部分 = []
        for 部分 in 路径部分:
            if 部分:
                清理后的部分 = cls.移除文件名特殊字符(部分)
                if 清理后的部分:
                    清理后的路径部分.append(清理后的部分)
        return '/'.join(清理后的路径部分)

    def 移除文件名特殊字符(cls, 字符串):
        非法字符 = r'[<>"|?*]'
        return re.sub(非法字符, '', 字符串)

    def 分离路径和文件名(cls, 路径字符串, 是否是绝对路径=False):
        if not 路径字符串:
            return "", "ComfyUI"

        路径字符串 = 路径字符串.replace('\\', '/')

        if 是否是绝对路径:
            分割结果 = 路径字符串.rsplit('/', 1)
            if len(分割结果) == 1:
                路径 = 路径字符串
                文件名 = "ComfyUI"
            else:
                路径 = 分割结果[0]
                文件名 = 分割结果[1] if 分割结果[1] else "ComfyUI"
            路径 = cls.清理路径(路径, 是否是绝对路径)
        else:
            if 路径字符串.endswith('/'):
                路径 = 路径字符串.rstrip('/')
                文件名 = "ComfyUI"
            else:
                分割结果 = 路径字符串.rsplit('/', 1)
                if len(分割结果) == 1:
                    路径 = ""
                    文件名 = 分割结果[0] if 分割结果[0] else "ComfyUI"
                else:
                    路径 = 分割结果[0]
                    文件名 = 分割结果[1] if 分割结果[1] else "ComfyUI"
            路径 = cls.清理路径(路径, 是否是绝对路径)

        路径 = 路径.rstrip('/')
        return 路径, 文件名

    def 格式化文件名(cls, 文件名模式, 当前时间, 索引, 批次大小):
        文件名 = cls.处理日期时间变量(文件名模式, 当前时间)
        文件名 = cls.移除文件名特殊字符(文件名)

        文件名 = 文件名.replace("%INDEX%", f"{索引+1:03d}")
        文件名 = 文件名.replace("%BATCH_SIZE%", f"{批次大小:03d}")
        文件名 = 文件名.replace("%BATCH_INDEX%", f"{索引+1:03d}")

        if 批次大小 > 1:
            文件名主体, 扩展名 = os.path.splitext(文件名)
            文件名 = f"{文件名主体}_{索引+1:03d}{扩展名}"

        if not 文件名.endswith('.jpg') and not 文件名.endswith('.jpeg'):
            文件名 += '.jpg'

        return 文件名

    def 确保文件名唯一(cls, 目录, 文件名):
        文件名主体, 扩展名 = os.path.splitext(文件名)
        序号 = 1
        新文件名 = 文件名

        while os.path.exists(os.path.join(目录, 新文件名)):
            新文件名 = f"{文件名主体}_{序号:03d}{扩展名}"
            序号 += 1

        return 新文件名

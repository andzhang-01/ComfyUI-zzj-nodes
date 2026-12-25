# -*- coding: utf-8 -*-
"""
ComfyUI-zzj-nodes · 独立精简包
从「小珠光」「孤海工具箱（GoohaiTools）」「Comfyui-Memory_Cleanup」「lg_tools（LAOGOU）」四个插件中提取 50 个经典节点，并从「孤海图库（Goohai-ImageLibrary-Comfyui）」提取 1 个 V3 节点（ZzjImageLibrary），统一改名为 zzj 标识，独立安装即可用。

小珠光来源（13 个）：
  图片类：ZzjImageLoader / ZzjImageSave / ZzjImageSaveCustom / ZzjImageCompare
          ZzjImageCompareCustom / ZzjImageSize / ZzjImageScaleByAspectRatioV2 / ZzjBigDisplay
  逻辑：ZzjSelector / ZzjBooleanSelector / ZzjBoolNot
  模型/其他：ZzjLoraManager

孤海工具箱来源（33 个）：
  图片类：ZzjLoadImage / ZzjLoadBatchImage / ZzjImageSaveAdvanced
          ZzjImageScaleV2 / ZzjLongShortEdge / ZzjImageScaleRange / ZzjImageScalePixel / ZzjRatioResolution
  逻辑：ZzjBoolSwitch / ZzjAnySwitch / ZzjAnyExists / ZzjRouteBlocker / ZzjIgnoreGroups
  数值：ZzjUniversalSlider / ZzjMathExpression / ZzjFloatSlider / ZzjFloatSlider02
  遮罩：ZzjMaskAnalysis / ZzjMaskDetect / ZzjMaskCrop / ZzjMaskCropV2 / ZzjCropRestore
        ZzjMaskAlign / ZzjMaskCenterAlign / ZzjMaskRatio / ZzjMaskBlend / ZzjMaskGrowthBlur
        ZzjMaskCornerFixer / ZzjMaskTopExpansion
  Qwen：ZzjQwenImagePromptOptimizer / ZzjTextEncodeQwenImage21 / ZzjRestoreQwenImage21

孤海图库来源（1 个）：ZzjImageLibrary（V3 节点，zzj加载图库）

内存清理来源（2 个）：ZzjVRAMCleanup（zzj显存清理）/ ZzjRAMCleanup（zzj内存清理）

lg_tools 来源（2 个）：ZzjLazySwitch1way（zzj惰性开关）/ ZzjLazySwitch2way（zzj惰性开关双路）

Time-image 参考（6 个，交互思路参考、独立重写）：
  ZzjPromptImageResolution（zzj提示词+图像+分辨率）/ ZzjMultiImageCompare（zzj多图对比）
  ZzjMultiImageLayout（zzj多图排版）/ ZzjNullSafeBatch（zzj空值安全批量图像）
  ZzjTextLabel（zzj文字标签）/ ZzjPinNote（zzj小红点注释）
"""

import os
import random
import asyncio
import functools
import traceback

from PIL import Image
import folder_paths

from aiohttp import web
from server import PromptServer
import importlib.util

# ============ 可选依赖自检 ============
# 相关节点各自在运行时也会给出明确报错；这里只在插件加载时统一提示一次，
# 用 find_spec 判断是否已安装，不触发真正 import（避免拖慢启动）。
try:
    _ZZJ_OPTIONAL_DEPS = (
        ("cv2", "opencv-python-headless", "遮罩圆角/检测/裁剪 V2 等节点"),
        ("psutil", "psutil", "内存清理节点"),
        ("scipy", "scipy", "遮罩裁剪 V2 的孔洞填充"),
        ("diskcache", "diskcache", "图库缩略图缓存（可选加速）"),
    )
    _zzj_missing = [item for item in _ZZJ_OPTIONAL_DEPS if importlib.util.find_spec(item[0]) is None]
    if _zzj_missing:
        print("[zzj节点] 以下可选依赖未安装，相关节点运行时会提示缺失：")
        for _mod, _pkg, _usage in _zzj_missing:
            print(f"  - {_pkg}（{_usage}）: pip install {_pkg}")
except Exception as _e:  # 自检失败绝不能影响插件加载
    print(f"[zzj节点] 可选依赖自检跳过：{_e}")

# ============ 通用工具：路由安全装饰器 ============


def zzj_safe_handler(fn):
    """给zzj自定义 aiohttp 路由 handler 统一兜底异常 + 打完整 traceback。"""

    def _fmt_resp(exc, status=500):
        tb_str = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
        try:
            return web.json_response(
                {"error": f"{type(exc).__name__}: {exc}", "traceback": tb_str},
                status=status,
            )
        except Exception:
            return web.Response(status=500, text=f"{type(exc).__name__}: {exc}\n\n{tb_str}")

    if asyncio.iscoroutinefunction(fn):
        @functools.wraps(fn)
        async def _async_wrap(*a, **kw):
            try:
                return await fn(*a, **kw)
            except web.HTTPException:
                raise
            except BaseException as e:
                print(f"[zzj图像节点路由异常] {fn.__name__}: {type(e).__name__}: {e}")
                traceback.print_exc()
                return _fmt_resp(e)
        return _async_wrap
    else:
        @functools.wraps(fn)
        def _sync_wrap(*a, **kw):
            try:
                return fn(*a, **kw)
            except web.HTTPException:
                raise
            except BaseException as e:
                print(f"[zzj图像节点路由异常] {fn.__name__}: {type(e).__name__}: {e}")
                traceback.print_exc()
                return _fmt_resp(e)
        return _sync_wrap


def _safe_dir(fn_name, fallback_subdir):
    """folder_paths.*_directory() 可能返回 None → 兜底到 ComfyUI/models/<subdir>。"""
    d = getattr(folder_paths, fn_name)()
    if d:
        os.makedirs(d, exist_ok=True)
        return d
    fallback = os.path.join(getattr(folder_paths, "models_dir", os.getcwd()), fallback_subdir)
    os.makedirs(fallback, exist_ok=True)
    print(f"[zzj图像节点] folder_paths.{fn_name}() 返回 None，兜底使用: {fallback}")
    return fallback


def _routes():
    """防御性取 routes：正常启动时 PromptServer 已有 instance。"""
    inst = getattr(PromptServer, "instance", None)
    if inst is not None:
        return inst.routes

    class _Fallback:
        def _noop(self, path):
            def deco(fn):
                return fn
            return deco
        post = get = put = delete = patch = _noop
    return _Fallback()


routes = _routes()

# ============ 导入节点实现 ============
from .nodes.zzj_image_save import REAL_STORE, _zzj_composite_checkerboard  # noqa: E402
from .nodes.zzj_image_loader import ZzjImageLoader  # noqa: E402
from .nodes.zzj_image_save import ZzjImageSave  # noqa: E402
from .nodes.zzj_image_save_custom import ZzjImageSaveCustom  # noqa: E402
from .nodes.zzj_image_compare import (  # noqa: E402
    ZzjImageCompare,
    ZzjImageCompareCustom,
)
from .nodes.zzj_image_size import ZzjImageSize  # noqa: E402
from .nodes.zzj_image_scale_aspect import ZzjImageScaleByAspectRatioV2  # noqa: E402
from .nodes.zzj_big_display import ZzjBigDisplay  # noqa: E402
from .nodes.zzj_selector import ZzjSelector, ZzjBooleanSelector, ZzjBoolNot  # noqa: E402
from .nodes.zzj_lora_manager import ZzjLoraManager  # noqa: E402
from .nodes.zzj_load_image import ZzjLoadImage  # noqa: E402
from .nodes.zzj_load_batch_image import ZzjLoadBatchImage  # noqa: E402
from .nodes.zzj_save_image_custom import ZzjImageSaveAdvanced  # noqa: E402
from .nodes.zzj_image_scale_v2 import ZzjImageScaleV2, ZzjLongShortEdge  # noqa: E402
from .nodes.zzj_image_scale_range import ZzjImageScaleRange  # noqa: E402
from .nodes.zzj_image_scale_pixel import ZzjImageScalePixel  # noqa: E402
from .nodes.zzj_ratio_resolution import ZzjRatioResolution  # noqa: E402
from .nodes.zzj_bool_switch import ZzjBoolSwitch  # noqa: E402
from .nodes.zzj_any_switch import ZzjAnySwitch  # noqa: E402
from .nodes.zzj_any_exists import ZzjAnyExists, ZzjRouteBlocker  # noqa: E402
from .nodes.zzj_ignore_groups import ZzjIgnoreGroups  # noqa: E402
from .nodes.zzj_universal_slider import ZzjUniversalSlider  # noqa: E402
from .nodes.zzj_math_expression import ZzjMathExpression  # noqa: E402
from .nodes.zzj_float_slider import ZzjFloatSlider, ZzjFloatSlider02  # noqa: E402
from .zzj_image_library import ZzjImageLibrary, ZzjImageLibraryExtension  # noqa: E402  # 孤海图库来源（V3 节点，经 comfy_entrypoint 导出）
from .nodes.zzj_mask_analysis import ZzjMaskAnalysis  # noqa: E402
from .nodes.zzj_mask_detect import ZzjMaskDetect  # noqa: E402
from .nodes.zzj_mask_crop import ZzjMaskCrop  # noqa: E402
from .nodes.zzj_mask_crop_v2 import ZzjMaskCropV2, ZzjCropRestore  # noqa: E402
from .nodes.zzj_mask_align import ZzjMaskAlign  # noqa: E402
from .nodes.zzj_mask_center_align import ZzjMaskCenterAlign  # noqa: E402
from .nodes.zzj_mask_ratio import ZzjMaskRatio  # noqa: E402
from .nodes.zzj_mask_blend import ZzjMaskBlend  # noqa: E402
from .nodes.zzj_mask_growth_blur import ZzjMaskGrowthBlur  # noqa: E402
from .nodes.zzj_mask_corner_fixer import ZzjMaskCornerFixer  # noqa: E402
from .nodes.zzj_mask_top_expansion import ZzjMaskTopExpansion  # noqa: E402
from .nodes.zzj_qwen_prompt_optimizer import ZzjQwenImagePromptOptimizer  # noqa: E402
from .nodes.zzj_qwen_text_encode import ZzjTextEncodeQwenImage21, ZzjRestoreQwenImage21  # noqa: E402
from .nodes.zzj_memory_cleanup import ZzjVRAMCleanup, ZzjRAMCleanup  # noqa: E402
from .nodes.zzj_lazy_switch import ZzjLazySwitch1way, ZzjLazySwitch2way  # noqa: E402
from .nodes.zzj_prompt_image_resolution import ZzjPromptImageResolution  # noqa: E402
from .nodes.zzj_multi_image_compare import ZzjMultiImageCompare  # noqa: E402
from .nodes.zzj_multi_image_layout import ZzjMultiImageLayout  # noqa: E402
from .nodes.zzj_null_safe_batch import ZzjNullSafeBatch  # noqa: E402
from .nodes.zzj_text_label import ZzjTextLabel  # noqa: E402
from .nodes.zzj_pin_note import ZzjPinNote  # noqa: E402

# ============ 图像保存节点的配套路由 ============
# （高清图懒编码下载 / 原生剪贴板复制 / 自定义保存节点的文件夹选择器）


@routes.post("/zzj_copy_image_clipboard")
@zzj_safe_handler
async def zzj_copy_image_clipboard(request):
    from .zzj_windows_clipboard import is_local_clipboard_request, copy_windows_image
    if not is_local_clipboard_request(request):
        return web.json_response({"error": "原生剪贴板仅允许本机同源访问"}, status=403)
    if os.name != "nt":
        return web.json_response({"error": "原生图片剪贴板仅支持 Windows"}, status=501)
    try:
        data = await request.json()
        token = data.get("token")
        index = int(data.get("index", 0))
        images = REAL_STORE.get(token)
        if not images or index < 0 or index >= len(images) or images[index] is None:
            return web.json_response({"error": "高清原图不可用，请重新执行保存节点"}, status=404)
        image = Image.fromarray(images[index])
    except (ValueError, TypeError, AttributeError):
        return web.json_response({"error": "图片参数无效"}, status=400)
    try:
        await asyncio.to_thread(copy_windows_image, image)
    except Exception as error:
        return web.json_response({"error": str(error)}, status=500)
    return web.json_response({"copied": True, "native": True})


@routes.post("/zzj_save_real")
@zzj_safe_handler
async def zzj_save_real(request):
    try:
        data = await request.json()
    except Exception:
        return web.json_response({"error": "bad request"}, status=400)

    token = data.get("token")
    try:
        index = int(data.get("index", 0))
    except Exception:
        return web.json_response({"error": "bad index"}, status=400)

    fmt = str(data.get("format", "png") or "png").lower()
    if fmt == "jpeg":
        fmt = "jpg"
    if fmt not in ("png", "jpg"):
        fmt = "png"
    try:
        quality = int(data.get("quality", 90))
    except Exception:
        quality = 80
    quality = max(1, min(100, quality))

    store = REAL_STORE.get(token)
    if not store or index < 0 or index >= len(store):
        return web.json_response({"error": "not found"}, status=404)

    arr = store[index]
    if arr is None:
        return web.json_response({"error": "already served"}, status=404)

    output_dir = _safe_dir("get_temp_directory", "temp")
    ext = "png" if fmt == "png" else "jpg"
    fname = "zzj_real_" + "".join(random.choice("abcdefghijklmnopqrstuvwxyz0123456789") for _ in range(12)) + "." + ext
    pil_img = Image.fromarray(arr)
    if fmt == "png":
        pil_img.save(os.path.join(output_dir, fname), "PNG")
    else:
        if pil_img.mode != "RGB":
            if pil_img.mode == "RGBA":
                w, h = pil_img.size
                cell = max(16, min(40, max(w, h) // 32))
                pil_img = _zzj_composite_checkerboard(pil_img, cell=cell)
            else:
                pil_img = pil_img.convert("RGB")
        pil_img.save(os.path.join(output_dir, fname), "JPEG", quality=quality, optimize=True)

    return web.json_response({"filename": fname, "subfolder": "", "type": "temp"})


@routes.post("/zzj_list_dirs")
@zzj_safe_handler
async def zzj_list_dirs(request):
    try:
        data = await request.json()
    except Exception:
        return web.json_response({"error": "bad request"}, status=400)
    path = (data.get("path") or "").strip()
    result = {"path": path, "dirs": [], "drives": [], "parent": "", "error": None}

    try:
        if not path:
            if os.name == "nt":
                import string as _str
                drives = []
                try:
                    desktop = os.path.join(os.path.expanduser("~"), "Desktop")
                    if os.path.isdir(desktop):
                        drives.append({"name": "桌面", "full_path": desktop})
                except Exception:
                    pass
                for letter in _str.ascii_uppercase:
                    drv = f"{letter}:\\"
                    if os.path.isdir(drv):
                        drives.append({"name": f"{letter}:", "full_path": drv})
                result["drives"] = drives
                result["is_root"] = True
                return web.json_response(result)
            else:
                path = "/"

        if not os.path.isdir(path):
            result["error"] = f"不是有效目录: {path}"
            return web.json_response(result)

        if os.name == "nt":
            norm = path.rstrip("\\").rstrip("/")
            if len(norm) == 2 and norm[1] == ":":
                result["parent"] = ""
            else:
                parent = os.path.dirname(norm)
                result["parent"] = parent if parent else ""
        else:
            result["parent"] = "" if path == "/" else (os.path.dirname(path) or "/")

        dirs = []
        try:
            for name in sorted(os.listdir(path)):
                if os.name != "nt" and name.startswith("."):
                    continue
                if os.name == "nt":
                    try:
                        import ctypes
                        attrs = ctypes.windll.kernel32.GetFileAttributesW(os.path.join(path, name))
                        if attrs != -1 and (attrs & 0x2):
                            continue
                    except Exception:
                        pass
                full = os.path.join(path, name)
                try:
                    if os.path.isdir(full):
                        dirs.append({"name": name, "full_path": full})
                except OSError:
                    continue
        except PermissionError:
            result["error"] = "无权限访问该目录"
        except OSError as e:
            result["error"] = f"读取目录失败: {e}"

        result["dirs"] = dirs
    except Exception as e:
        result["error"] = f"{type(e).__name__}: {e}"

    return web.json_response(result)


@routes.post("/zzj_mkdir")
@zzj_safe_handler
async def zzj_mkdir(request):
    try:
        data = await request.json()
    except Exception:
        return web.json_response({"error": "bad request"}, status=400)
    parent = (data.get("parent") or "").strip()
    name = (data.get("name") or "").strip()
    if not parent or not name:
        return web.json_response({"error": "parent 和 name 不能为空"})
    if not os.path.isdir(parent):
        return web.json_response({"error": f"父目录不存在: {parent}"})
    safe_name = name.replace("/", "_").replace("\\", "_").strip().strip(".")
    for ch in '<>:"|?*\x00':
        safe_name = safe_name.replace(ch, "_")
    if not safe_name:
        return web.json_response({"error": "文件夹名称无效"})
    full_path = os.path.join(parent, safe_name)
    try:
        os.makedirs(full_path, exist_ok=True)
        return web.json_response({"path": full_path, "name": safe_name, "error": None})
    except PermissionError:
        return web.json_response({"error": "无权限创建目录"})
    except OSError as e:
        return web.json_response({"error": f"创建失败: {e}"})


@routes.post("/zzj_quick_dirs")
@zzj_safe_handler
async def zzj_quick_dirs(request):
    items = []
    drives = []

    def _add_if_exists(name, icon, path):
        try:
            if path and os.path.isdir(path):
                items.append({"name": name, "icon": icon, "path": path})
                return True
        except Exception:
            pass
        return False

    if os.name == "nt":
        home = os.path.expanduser("~")
        _add_if_exists("桌面", "🏠", os.path.join(home, "Desktop"))
        _add_if_exists("文档", "📄", os.path.join(home, "Documents"))
        _add_if_exists("图片", "🖼", os.path.join(home, "Pictures"))
        _add_if_exists("下载", "⬇", os.path.join(home, "Downloads"))
        try:
            onedrive = os.environ.get("OneDrive") or ""
            if onedrive:
                _add_if_exists("桌面(OneDrive)", "☁️", os.path.join(onedrive, "Desktop"))
        except Exception:
            pass
        try:
            import string as _str
            for letter in _str.ascii_uppercase:
                drv = f"{letter}:\\"
                if os.path.isdir(drv):
                    drives.append({"name": f"{letter}:", "full_path": drv})
        except Exception:
            pass
    else:
        home = os.path.expanduser("~")
        _add_if_exists("桌面", "🏠", os.path.join(home, "Desktop"))
        _add_if_exists("文档", "📄", os.path.join(home, "Documents"))
        _add_if_exists("图片", "🖼", os.path.join(home, "Pictures"))
        _add_if_exists("下载", "⬇", os.path.join(home, "Downloads"))
        _add_if_exists("Home", "🏠", home)

    try:
        od = folder_paths.get_output_directory()
        if od:
            items.append({"name": "ComfyUI输出", "icon": "🎬", "path": od})
    except Exception:
        pass

    return web.json_response({"items": items, "drives": drives})


# ============ 节点注册 ============
NODE_CLASS_MAPPINGS = {
    "ZzjImageLoader": ZzjImageLoader,
    "ZzjImageSave": ZzjImageSave,
    "ZzjImageSaveCustom": ZzjImageSaveCustom,
    "ZzjImageCompare": ZzjImageCompare,
    "ZzjImageCompareCustom": ZzjImageCompareCustom,
    "ZzjImageSize": ZzjImageSize,
    "ZzjImageScaleByAspectRatioV2": ZzjImageScaleByAspectRatioV2,
    "ZzjBigDisplay": ZzjBigDisplay,
    "ZzjSelector": ZzjSelector,
    "ZzjBooleanSelector": ZzjBooleanSelector,
    "ZzjBoolNot": ZzjBoolNot,
    "ZzjLoraManager": ZzjLoraManager,
    "ZzjLoadImage": ZzjLoadImage,
    "ZzjLoadBatchImage": ZzjLoadBatchImage,
    "ZzjImageSaveAdvanced": ZzjImageSaveAdvanced,
    "ZzjImageScaleV2": ZzjImageScaleV2,
    "ZzjLongShortEdge": ZzjLongShortEdge,
    "ZzjImageScaleRange": ZzjImageScaleRange,
    "ZzjImageScalePixel": ZzjImageScalePixel,
    "ZzjRatioResolution": ZzjRatioResolution,
    "ZzjBoolSwitch": ZzjBoolSwitch,
    "ZzjAnySwitch": ZzjAnySwitch,
    "ZzjAnyExists": ZzjAnyExists,
    "ZzjRouteBlocker": ZzjRouteBlocker,
    "ZzjIgnoreGroups": ZzjIgnoreGroups,
    "ZzjUniversalSlider": ZzjUniversalSlider,
    "ZzjMathExpression": ZzjMathExpression,
    "ZzjFloatSlider": ZzjFloatSlider,
    "ZzjFloatSlider02": ZzjFloatSlider02,
    "ZzjMaskAnalysis": ZzjMaskAnalysis,
    "ZzjMaskDetect": ZzjMaskDetect,
    "ZzjMaskCrop": ZzjMaskCrop,
    "ZzjMaskCropV2": ZzjMaskCropV2,
    "ZzjCropRestore": ZzjCropRestore,
    "ZzjMaskAlign": ZzjMaskAlign,
    "ZzjMaskCenterAlign": ZzjMaskCenterAlign,
    "ZzjMaskRatio": ZzjMaskRatio,
    "ZzjMaskBlend": ZzjMaskBlend,
    "ZzjMaskGrowthBlur": ZzjMaskGrowthBlur,
    "ZzjMaskCornerFixer": ZzjMaskCornerFixer,
    "ZzjMaskTopExpansion": ZzjMaskTopExpansion,
    "ZzjQwenImagePromptOptimizer": ZzjQwenImagePromptOptimizer,
    "ZzjTextEncodeQwenImage21": ZzjTextEncodeQwenImage21,
    "ZzjRestoreQwenImage21": ZzjRestoreQwenImage21,
    "ZzjVRAMCleanup": ZzjVRAMCleanup,
    "ZzjRAMCleanup": ZzjRAMCleanup,
    "ZzjLazySwitch1way": ZzjLazySwitch1way,
    "ZzjLazySwitch2way": ZzjLazySwitch2way,
    "ZzjPromptImageResolution": ZzjPromptImageResolution,
    "ZzjMultiImageCompare": ZzjMultiImageCompare,
    "ZzjMultiImageLayout": ZzjMultiImageLayout,
    "ZzjNullSafeBatch": ZzjNullSafeBatch,
    "ZzjTextLabel": ZzjTextLabel,
    "ZzjPinNote": ZzjPinNote,
}

NODE_DISPLAY_NAME_MAPPINGS = {
    "ZzjImageLoader": "zzj图像加载器（高级）",
    "ZzjImageSave": "zzj图像保存",
    "ZzjImageSaveCustom": "zzj图像保存（高级）",
    "ZzjImageCompare": "zzj图像对比",
    "ZzjImageCompareCustom": "zzj图像对比（高级）",
    "ZzjImageSize": "zzj获取尺寸",
    "ZzjImageScaleByAspectRatioV2": "zzj图片缩放高速版",
    "ZzjBigDisplay": "zzj展示任意",
    "ZzjSelector": "zzj选择器（高级）",
    "ZzjBooleanSelector": "zzj布尔",
    "ZzjBoolNot": "zzj反向布尔",
    "ZzjLoraManager": "zzj LoRA 管理加载器",
    "ZzjLoadImage": "zzj加载图像",
    "ZzjLoadBatchImage": "zzj加载批次图像",
    "ZzjImageSaveAdvanced": "zzj图像保存（自定义）",
    "ZzjImageScaleV2": "zzj图像缩放V2",
    "ZzjLongShortEdge": "zzj长边短边",
    "ZzjImageScaleRange": "zzj图像缩放（范围）",
    "ZzjImageScalePixel": "zzj图像缩放按像素",
    "ZzjRatioResolution": "zzj比例与分辨率",
    "ZzjBoolSwitch": "zzj布尔开关",
    "ZzjAnySwitch": "zzj任意切换",
    "ZzjAnyExists": "zzj万能是否存在",
    "ZzjRouteBlocker": "zzj路由阻断",
    "ZzjIgnoreGroups": "zzj忽略多组",
    "ZzjUniversalSlider": "zzj万能滑条",
    "ZzjMathExpression": "zzj数学运算",
    "ZzjFloatSlider": "zzj浮点滑条",
    "ZzjFloatSlider02": "zzj浮点滑条 0-2",
    "ZzjMaskAnalysis": "zzj遮罩分析",
    "ZzjMaskDetect": "zzj遮罩检测",
    "ZzjMaskCrop": "zzj遮罩裁剪",
    "ZzjMaskCropV2": "zzj遮罩裁剪V2",
    "ZzjCropRestore": "zzj裁剪恢复",
    "ZzjMaskAlign": "zzj遮罩对齐v2",
    "ZzjMaskCenterAlign": "zzj遮罩中心对齐",
    "ZzjMaskRatio": "zzj遮罩比例计算",
    "ZzjMaskBlend": "zzj遮罩混合运算",
    "ZzjMaskGrowthBlur": "zzj遮罩模糊生长按比例",
    "ZzjMaskCornerFixer": "zzj遮罩圆角消除",
    "ZzjMaskTopExpansion": "zzj头顶遮罩",
    "ZzjQwenImagePromptOptimizer": "zzj Qwen提示词优化",
    "ZzjTextEncodeQwenImage21": "zzj Qwen文本编码",
    "ZzjRestoreQwenImage21": "zzj Qwen还原",
    "ZzjVRAMCleanup": "zzj显存清理",
    "ZzjRAMCleanup": "zzj内存清理",
    "ZzjLazySwitch1way": "zzj惰性开关",
    "ZzjLazySwitch2way": "zzj惰性开关双路",
    "ZzjPromptImageResolution": "zzj提示词+图像+分辨率",
    "ZzjMultiImageCompare": "zzj多图对比",
    "ZzjMultiImageLayout": "zzj多图排版",
    "ZzjNullSafeBatch": "zzj空值安全批量图像",
    "ZzjTextLabel": "zzj文字标签",
    "ZzjPinNote": "zzj小红点注释",
}

WEB_DIRECTORY = "./web"  # 已随包提取前端自定义 UI（ImageLoader 前端除外，详见 README.md）

# V3 节点 ZzjImageLibrary 按官方规范经 comfy_entrypoint 导出，不放入 NODE_CLASS_MAPPINGS；
# 旧版 ComfyUI（无 comfy_api.latest）没有该入口，节点自然不注册。
if ZzjImageLibraryExtension is not None:
    async def comfy_entrypoint():
        return ZzjImageLibraryExtension()


__all__ = ["NODE_CLASS_MAPPINGS", "NODE_DISPLAY_NAME_MAPPINGS"]

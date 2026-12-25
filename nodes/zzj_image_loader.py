import os
import io
import json
import base64
import shutil
import tempfile
import secrets
import contextvars
import subprocess
from contextlib import contextmanager
import torch
import numpy as np
from PIL import Image, ImageOps
import folder_paths
import node_helpers
from aiohttp import web
from server import PromptServer
from ._zzj_media_utils import VIDEO_EXTENSIONS, AUDIO_EXTENSIONS, _get_ffprobe_path

# ---------- zzj路由安全装饰器（复用根 __init__.py 的实现） ----------
import asyncio as _zzj_asyncio
import functools as _zzj_ft
from .. import zzj_safe_handler, _safe_dir


def _routes():
    """防御性取 routes：ComfyUI 正常启动时 PromptServer 已有 instance；导入测试阶段则返回临时兜底。"""
    inst = getattr(PromptServer, 'instance', None)
    if inst is not None:
        return inst.routes
    # 兜底：提供最小 duck-typed 路由对象，只保证装饰器语法不炸
    class _Fallback:
        def _noop(self, path):
            def deco(fn): return fn
            return deco
        post = put = delete = patch = get = _noop
    return _Fallback()


routes = _routes()


def _clear_thumb_cache_on_startup():
    """每次载入节点模块时清理 input/output 缩略图的后端磁盘缓存。"""
    try:
        temp_root = os.path.realpath(_safe_dir('get_temp_directory', 'temp'))
        cache_dir = os.path.join(temp_root, "zzj_thumbs")
        # 只处理预期的直属缓存目录；不跟随目录或文件符号链接。
        if os.path.islink(cache_dir) or not os.path.isdir(cache_dir):
            return
        removed = 0
        with os.scandir(cache_dir) as entries:
            for entry in entries:
                if (len(entry.name) != 32 or
                        any(ch not in "0123456789abcdef" for ch in entry.name) or
                        not entry.is_file(follow_symlinks=False)):
                    continue
                try:
                    os.remove(entry.path)
                    removed += 1
                except OSError as exc:
                    print(f"[zzj图片加载器] 清理缩略图失败: {entry.name}: {exc}")
        if removed:
            print(f"[zzj图片加载器] 启动时已清理 {removed} 个 input/output 缩略图缓存")
    except OSError as exc:
        print(f"[zzj图片加载器] 启动时清理缩略图缓存失败: {exc}")


_clear_thumb_cache_on_startup()


# PIL 无法解码 SVG，这里只接受可直接解码的位图格式
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".tiff", ".tif"}
MEDIA_IMAGE_EXTENSIONS = IMAGE_EXTENSIONS
MEDIA_MAX_FILE_BYTES = 100 * 1024 * 1024
MEDIA_MAX_VIDEO_BYTES = 10 * 1024 * 1024 * 1024
_media_kind = contextvars.ContextVar("zzj_media_library_kind", default="image")
MEDIA_VIDEO_FORMATS = "mov,matroska,webm,gif,avi,flv,asf,mpeg,mpegts"
MEDIA_AUDIO_FORMATS = "mp3,wav,ogg,flac,aac,mov,asf,amr,ac3,aiff,au,matroska,rm,voc,w64,mpeg"


@contextmanager
def _media_library_context(kind):
    token = _media_kind.set(kind)
    try:
        yield
    finally:
        _media_kind.reset(token)


def _media_library_handler(function):
    @_zzj_ft.wraps(function)
    async def wrapped(request):
        kind = request.query.get("kind", "image")
        if kind not in ("image", "video", "audio"):
            return web.json_response({"error": "invalid media kind"}, status=400)
        with _media_library_context(kind):
            return await function(request)
    return wrapped


def _media_max_file_bytes():
    return MEDIA_MAX_VIDEO_BYTES if _media_kind.get() != "image" else MEDIA_MAX_FILE_BYTES


def _media_library_dir():
    """媒体库文件保存在 ComfyUI 用户目录，供同一后端的浏览器会话共享。"""
    base = folder_paths.get_user_directory()
    path = os.path.join(base, "zzj", "media_library", {"image": "images", "video": "videos", "audio": "audio"}[_media_kind.get()])
    os.makedirs(path, exist_ok=True)
    return path


def _media_order_path():
    return os.path.join(os.path.dirname(_media_library_dir()), "order.json" if _media_kind.get() == "image" else _media_kind.get() + "-order.json")


def _media_ordered_names(directory):
    """返回媒体库全部图片的相对路径列表（含一级子文件夹）。
    根目录图片为 'name.ext'，文件夹图片为 'folder/name.ext'，按 order.json 记录排序（缺失时按修改时间倒序）。"""
    available = []
    for name in os.listdir(directory):
        full = os.path.join(directory, name)
        if os.path.isdir(full) and _media_safe_folder(name):
            for fname in os.listdir(full):
                if _media_safe_name(fname) and os.path.isfile(os.path.join(full, fname)):
                    available.append(name + "/" + fname)
        elif _media_safe_name(name) and os.path.isfile(full):
            available.append(name)
    available.sort(key=lambda rel: os.path.getmtime(_media_resolve_path(directory, rel)), reverse=True)
    try:
        with open(_media_order_path(), "r", encoding="utf-8") as source:
            saved = json.load(source)
        if not isinstance(saved, list):
            saved = []
    except (OSError, ValueError):
        saved = []
    current = set(available)
    ordered = []
    seen = set()
    for name in saved + available:
        if isinstance(name, str) and name in current and name not in seen:
            ordered.append(name)
            seen.add(name)
    return ordered


def _media_write_order(names):
    target = _media_order_path()
    fd, temp_path = tempfile.mkstemp(prefix=".order-", dir=os.path.dirname(target))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as out:
            json.dump(names, out, ensure_ascii=False)
        os.replace(temp_path, target)
    finally:
        if os.path.exists(temp_path):
            os.remove(temp_path)


def _media_safe_name(name):
    if not isinstance(name, str) or not name or len(name) > 240:
        return None
    if name != os.path.basename(name) or "/" in name or "\\" in name or name in (".", ".."):
        return None
    if name.rstrip(" .") != name or any(ord(ch) < 32 or ch in '<>:"|?*' for ch in name):
        return None
    if os.path.splitext(name)[0].upper() in {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}:
        return None
    extensions = {"." + ext for ext in (AUDIO_EXTENSIONS if _media_kind.get() == "audio" else VIDEO_EXTENSIONS)} if _media_kind.get() != "image" else MEDIA_IMAGE_EXTENSIONS
    if os.path.splitext(name)[1].lower() not in extensions:
        return None
    return name


def _media_unique_name(directory, name):
    stem, ext = os.path.splitext(name)
    candidate = name
    n = 1
    while os.path.exists(os.path.join(directory, candidate)):
        candidate = f"{stem}_{n}{ext}"
        n += 1
    return candidate


def _media_safe_folder(folder):
    """校验文件夹名（一级分类名），通过则原样返回，否则 None。"""
    if not isinstance(folder, str) or not folder or len(folder) > 120:
        return None
    if folder != os.path.basename(folder) or "/" in folder or "\\" in folder or folder in (".", ".."):
        return None
    if folder.rstrip(" .") != folder or any(ord(ch) < 32 or ch in '<>:"|?*' for ch in folder):
        return None
    if folder.upper() in {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}:
        return None
    return folder


def _media_safe_rel(rel):
    """校验媒体库相对路径：'name.ext'（根目录）或 'folder/name.ext'（一级文件夹），通过则原样返回，否则 None。"""
    if not isinstance(rel, str) or not rel or len(rel) > 480:
        return None
    parts = rel.split("/")
    if len(parts) == 1:
        folder = ""
        fname = parts[0]
    elif len(parts) == 2:
        folder, fname = parts
        if not _media_safe_folder(folder):
            return None
    else:
        return None
    if not _media_safe_name(fname):
        return None
    return rel


def _media_resolve_path(directory, rel):
    """把媒体库相对路径安全解析为绝对路径，防止目录穿越。非法路径抛 ValueError。"""
    rel = _media_safe_rel(rel)
    if not rel:
        raise ValueError("invalid media path")
    root_real = os.path.realpath(directory)
    path = os.path.realpath(os.path.join(root_real, *rel.split("/")))
    if path != root_real and os.path.commonpath([root_real, path]) != root_real:
        raise ValueError("invalid media path")
    return path


def _text_box_preview_dir():
    path = os.path.join(folder_paths.get_user_directory(), "zzj", "text_box_previews")
    os.makedirs(path, exist_ok=True)
    return path


def _text_box_preview_path(preview_id):
    if not isinstance(preview_id, str) or not re.fullmatch(r"[a-f0-9]{32}", preview_id):
        raise ValueError("invalid preview id")
    return os.path.join(_text_box_preview_dir(), preview_id + ".webp")


def _media_validate_image(path):
    if _media_kind.get() != "image":
        is_audio = _media_kind.get() == "audio"
        probe = _get_ffprobe_path()
        if not probe:
            raise ValueError("FFprobe is required for the video media library")
        result = subprocess.run([probe, "-v", "error", "-protocol_whitelist", "file,pipe", "-format_whitelist", MEDIA_AUDIO_FORMATS if is_audio else MEDIA_VIDEO_FORMATS,
            "-select_streams", "a:0" if is_audio else "v:0", "-show_entries",
            "stream=sample_rate,channels" if is_audio else "stream=width,height", "-of", "json", path], capture_output=True, timeout=30)
        streams = json.loads(result.stdout).get("streams", []) if result.returncode == 0 else []
        dimensions = ("sample_rate", "channels") if is_audio else ("width", "height")
        if not streams or any(not streams[0].get(key) for key in dimensions):
            raise ValueError("file has no readable audio stream" if is_audio else "file has no readable video stream")
        return
    with Image.open(path) as img:
        img.verify()


@routes.post("/zzj/media-library/upload")
@zzj_safe_handler
@_media_library_handler
async def zzj_media_library_upload(request):
    reader = await request.multipart()
    part = await reader.next()
    if not part or part.name != "file":
        return web.json_response({"error": "file required"}, status=400)
    preview_upload = request.query.get("purpose") == "text_box_preview"
    name = _media_safe_name(part.filename)
    if not name:
        return web.json_response({"error": "unsupported media name or type"}, status=400)
    root_dir = _text_box_preview_dir() if preview_upload else _media_library_dir()
    fd, temp_path = tempfile.mkstemp(prefix=".upload-", dir=root_dir)
    try:
        size = 0
        with os.fdopen(fd, "wb") as out:
            while chunk := await part.read_chunk(size=1024 * 1024):
                size += len(chunk)
                if size > (50 * 1024 * 1024 if preview_upload else _media_max_file_bytes()):
                    limit_message = "image exceeds 50 MB" if preview_upload else ("media exceeds 10 GB" if _media_kind.get() != "image" else "image exceeds 100 MB")
                    return web.json_response({"error": limit_message}, status=413)
                await _media_archive_io(out.write, chunk)
        # 先完整读取图片内容，再读 folder 字段（aiohttp 按顺序解析 multipart，
        # 若提前 next() 推进会破坏当前 part 数据流，导致图片内容损坏无法识别）
        folder = ""
        if not preview_upload:
            try:
                folder_part = await reader.next()
                if folder_part and folder_part.name == "folder":
                    folder = _media_safe_folder((await folder_part.read()).decode("utf-8", "replace").strip()) or ""
            except Exception:
                folder = ""
        directory = os.path.join(root_dir, folder) if folder else root_dir
        os.makedirs(directory, exist_ok=True)
        await _media_archive_io(_media_validate_image, temp_path)
        if preview_upload:
            preview_id = secrets.token_hex(16)
            target = _text_box_preview_path(preview_id)
            with Image.open(temp_path) as opened:
                if opened.width * opened.height > 100_000_000:
                    return web.json_response({"error": "image dimensions exceed 100 megapixels"}, status=413)
                opened.load()
                oriented = ImageOps.exif_transpose(opened)
                image = oriented.convert("RGBA" if "A" in oriented.getbands() else "RGB")
                if oriented is not opened:
                    oriented.close()
            image.thumbnail((1024, 1024), Image.Resampling.LANCZOS)
            image.save(temp_path, format="WEBP", quality=82, method=4)
            width, height = image.size
            image.close()
            os.replace(temp_path, target)
            return web.json_response({"id": preview_id, "width": width, "height": height, "size": os.path.getsize(target)})
        stored_name = _media_unique_name(directory, name)
        os.replace(temp_path, os.path.join(directory, stored_name))
        _media_write_order(_media_ordered_names(root_dir))
        return web.json_response({"name": (folder + "/" if folder else "") + stored_name})
    except Exception as exc:
        return web.json_response({"error": str(exc)}, status=400)
    finally:
        if os.path.exists(temp_path):
            os.remove(temp_path)


async def _media_archive_io(function, *args, **kwargs):
    task = _zzj_asyncio.create_task(_zzj_asyncio.to_thread(function, *args, **kwargs))
    try:
        return await _zzj_asyncio.shield(task)
    except _zzj_asyncio.CancelledError:
        # Finish disk work before the caller closes or deletes its temporary file.
        await task
        raise


def _parse_crop_data(crop_str, image_name=None):
    """解析前端上传的裁剪矩形 JSON。
    支持两种格式：
    1. 旧格式：[x, y, w, h]（原图像素），直接返回
    2. 新格式：{ "图片名1": [x,y,w,h], "图片名2": [x,y,w,h], ... }
       按 image_name 从映射中提取对应图片的裁剪区域（每张图独立维护裁剪）。
    无效输入返回 None（不裁剪）。"""
    if not crop_str or not str(crop_str).strip():
        return None
    try:
        v = json.loads(str(crop_str))
        if isinstance(v, (list, tuple)) and len(v) == 4:
            # 旧格式：纯数组，直接返回（兼容旧工作流）
            x, y, w, h = [int(round(float(a))) for a in v]
            if w > 0 and h > 0:
                return (x, y, w, h)
        if isinstance(v, dict) and image_name:
            # 新格式：映射，按当前图片名提取
            # 尝试精确匹配，然后尝试去掉 [output]/[input]/[temp] 后缀匹配
            names_to_try = [image_name]
            base_name = image_name
            for suffix in [" [output]", " [input]", " [temp]", "[output]", "[input]", "[temp]"]:
                if base_name.endswith(suffix):
                    base_name = base_name[:-len(suffix)]
                    break
            if base_name != image_name:
                names_to_try.append(base_name)
            for name in names_to_try:
                if name in v and isinstance(v[name], (list, tuple)) and len(v[name]) == 4:
                    x, y, w, h = [float(a) for a in v[name]]
                    if w > 0 and h > 0:
                        return (x, y, w, h)
    except Exception:
        pass
    return None


def _parse_crop_padding_color(crop_str):
    """Read the optional canvas padding color stored alongside crop rectangles."""
    try:
        value = crop_str if isinstance(crop_str, dict) else json.loads(str(crop_str or ""))
        color = value.get("__padding_color", "#ffffff") if isinstance(value, dict) else "#ffffff"
        color = str(color).strip().lstrip("#")
        if len(color) == 3:
            color = "".join(ch * 2 for ch in color)
        if len(color) == 6 and all(ch in "0123456789abcdefABCDEF" for ch in color):
            return tuple(int(color[i:i + 2], 16) for i in (0, 2, 4))
    except Exception:
        pass
    return (255, 255, 255)


def _parse_image_transform(crop_str, image_name):
    """Read per-image flip values stored with crop data."""
    default = {"flip_x": False, "flip_y": False}
    try:
        value = json.loads(str(crop_str or ""))
        transforms = value.get("__transforms", {}) if isinstance(value, dict) else {}
        item = {}
        if isinstance(transforms, dict):
            candidates = [image_name, _normalize_annotated_filename(image_name)]
            for suffix in (" [output]", " [input]", " [temp]"):
                if candidates[-1].endswith(suffix):
                    candidates.append(candidates[-1][:-len(suffix)])
                    break
            for candidate in candidates:
                if candidate in transforms:
                    item = transforms[candidate]
                    break
        if not isinstance(item, dict):
            return default
        return {
            "flip_x": bool(item.get("flip_x", False)),
            "flip_y": bool(item.get("flip_y", False)),
        }
    except (TypeError, ValueError, OverflowError):
        return default


def _transform_pil(image, transform):
    if transform.get("flip_x"):
        image = image.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    if transform.get("flip_y"):
        image = image.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
    return image


def _transform_tensor(img_t, transform):
    arr = (img_t[0].detach().cpu().numpy().clip(0, 1) * 255).astype(np.uint8)
    pil = Image.fromarray(arr, mode="RGBA" if arr.shape[-1] == 4 else "RGB")
    pil = _transform_pil(pil, transform)
    arr = np.array(pil).astype(np.float32) / 255.0
    return torch.from_numpy(arr)[None,]


def _transform_mask(mask_t, transform):
    mask = Image.fromarray((mask_t[0].detach().cpu().numpy().clip(0, 1) * 255).astype(np.uint8), mode="L")
    if transform.get("flip_x"):
        mask = mask.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    if transform.get("flip_y"):
        mask = mask.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
    arr = np.array(mask).astype(np.float32) / 255.0
    return torch.from_numpy(arr)[None,]


def _parse_mask_data(mask_str, image_name=None):
    """解析旧版单张遮罩或按图片名保存的遮罩映射。"""
    if not mask_str or not str(mask_str).strip():
        return ""
    value = str(mask_str).strip()
    try:
        parsed = json.loads(value)
    except (TypeError, ValueError):
        return value
    if not isinstance(parsed, dict) or not image_name:
        return ""
    # 前端会以界面文件名保存键；后端可能收到带/不带空格的注释文件名。
    names_to_try = [image_name]
    normalized = _normalize_annotated_filename(image_name)
    if normalized not in names_to_try:
        names_to_try.append(normalized)
    for suffix in (" [output]", " [input]", " [temp]"):
        if normalized.endswith(suffix):
            base_name = normalized[:-len(suffix)]
            if base_name not in names_to_try:
                names_to_try.append(base_name)
            break
    for name in names_to_try:
        data = parsed.get(name)
        if isinstance(data, str) and data:
            return data
        if isinstance(data, dict) and data.get("space") == "crop" and isinstance(data.get("png"), str):
            return data
    return ""


def _crop_tensor(img_t, crop, orig_w, orig_h, padding_rgb=(255, 255, 255)):
    """裁剪 IMAGE 张量；矩形超出原图时以白色补齐。"""
    x, y, w, h = (int(round(float(v))) for v in crop)
    w, h = max(1, w), max(1, h)
    if x == 0 and y == 0 and w == orig_w and h == orig_h:
        return img_t
    pil = Image.fromarray((img_t[0].numpy() * 255).astype(np.uint8))
    fill = tuple(padding_rgb[:len(pil.getbands())])
    if len(fill) != len(pil.getbands()):
        fill = (255,) * len(pil.getbands())
    out = Image.new(pil.mode, (w, h), fill)
    sx0, sy0 = max(0, x), max(0, y)
    sx1, sy1 = min(orig_w, x + w), min(orig_h, y + h)
    if sx1 > sx0 and sy1 > sy0:
        part = pil.crop((sx0, sy0, sx1, sy1))
        out.paste(part, (sx0 - x, sy0 - y))
    arr = np.array(out).astype(np.float32) / 255.0
    return torch.from_numpy(arr)[None,]


def _crop_mask(mask_t, crop, orig_w, orig_h):
    """裁剪遮罩；图像之外的补边区域保持未遮罩。"""
    x, y, w, h = (int(round(float(v))) for v in crop)
    w, h = max(1, w), max(1, h)
    out = torch.zeros((mask_t.shape[0], h, w), dtype=mask_t.dtype, device=mask_t.device)
    sx0, sy0 = max(0, x), max(0, y)
    sx1, sy1 = min(orig_w, x + w), min(orig_h, y + h)
    if sx1 > sx0 and sy1 > sy0:
        out[:, sy0 - y:sy1 - y, sx0 - x:sx1 - x] = mask_t[:, sy0:sy1, sx0:sx1]
    return out


def _normalize_annotated_filename(name: str) -> str:
    if not name:
        return name
    for suffix in ("[output]", "[input]", "[temp]"):
        spaced = " " + suffix
        if name.endswith(suffix) and not name.endswith(spaced):
            return name[: -len(suffix)] + spaced
    return name


# ═══════════════════════════════════════════════════════════════════════════
# 空选兜底图片（与「zzj视频加载（高级）」同一机制）
# 用户没在节点上加载任何图片，或所列图片全部丢失/加载失败时，自动加载内置占位图片，
# 让节点能留在工作流上直接跑通而不返回空列表。
# 图片随插件分发（assets/zzj_theme_icon.png）；若该资源缺失，则现场生成一张
# 64x64 的中性灰占位图（不落盘、不依赖任何外部文件），保证兜底始终成立。
# ═══════════════════════════════════════════════════════════════════════════
_FALLBACK_IMAGE = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "..", "assets", "zzj_theme_icon.png"
)
# ComfyUI 的 get_annotated_filepath 只接受 input 目录下的相对文件名，拒绝任意绝对路径。
# 因此首次使用时把内置占位图片复制到 input 目录下一个固定文件名，再传相对名给解码逻辑。
_FALLBACK_IMAGE_INPUT_NAME = "zzj_fallback_theme.png"
FALLBACK_IMAGE_SIZE = 64


def _empty_image_tensor():
    """无有效图时的统一占位张量（避免各分支再返回空列表/空值）。"""
    return torch.zeros((1, FALLBACK_IMAGE_SIZE, FALLBACK_IMAGE_SIZE, 3), dtype=torch.float32)


def _ensure_fallback_image_in_input():
    """确保 input 目录下存在兜底占位图片，返回它在 input 下的相对文件名。"""
    try:
        input_dir = folder_paths.get_input_directory()
        dst = os.path.join(input_dir, _FALLBACK_IMAGE_INPUT_NAME)
        if not os.path.isfile(dst):
            if os.path.isfile(_FALLBACK_IMAGE):
                shutil.copy2(_FALLBACK_IMAGE, dst)
                print(f"[zzj图像加载器] 已复制内置占位图片到 input/{_FALLBACK_IMAGE_INPUT_NAME}")
            else:
                # assets 未随包分发时的兜底：现场生成一张 64x64 占位图，保证 _load_names 能读到
                placeholder = Image.new("RGB", (FALLBACK_IMAGE_SIZE, FALLBACK_IMAGE_SIZE), (0, 0, 0))
                placeholder.save(dst, format="PNG")
                print(f"[zzj图像加载器] assets 缺少占位图，已生成 64x64 占位图到 input/{_FALLBACK_IMAGE_INPUT_NAME}")
        if os.path.isfile(dst):
            return _FALLBACK_IMAGE_INPUT_NAME
    except Exception as e:
        print(f"[zzj图像加载器] 准备兜底图片失败：{e}")
    return ""


def _fallback_image_names():
    """空选/全部丢失时回退到的图片文件名列表；无法准备占位图片时返回空列表。"""
    name = _ensure_fallback_image_in_input()
    return [name] if name else []


class ZzjImageLoader:
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "image_list": ("STRING", {"default": ""}),
                "index": ("INT", {"default": 0, "min": 0, "max": 999999}),
                "batch_mode": ("BOOLEAN", {"default": True, "label_on": "批次", "label_off": "列表"}),
                "batch_align": ("BOOLEAN", {"default": False, "label_on": "留边", "label_off": "裁剪"}),
                "max_images": ("INT", {"default": 0, "min": 0, "max": 999999, "step": 1}),
            },
            "hidden": {
                "unique_id": "UNIQUE_ID",
                "mask_data": ("STRING", {"default": ""}),
                "crop_data": ("STRING", {"default": ""}),  # 裁剪矩形 [x,y,w,h]，仅单图模式使用
                "upload_mode": ("STRING", {"default": "append"}),  # append=多图 / replace=单图，前端持久化用
                "mask_output_enabled": ("BOOLEAN", {"default": False}),
                "mask_output_color": ("STRING", {"default": "#ff0000"}),
                # 着色输出的着色透明度（百分比 0-100，前端“着色透明度”输入框写入）
                "mask_output_opacity": ("FLOAT", {"default": 100.0, "min": 0.0, "max": 100.0, "step": 1.0}),
            },
        }

    RETURN_TYPES = ("IMAGE", "MASK")
    RETURN_NAMES = ("images", "mask")
    OUTPUT_IS_LIST = (True, True)
    FUNCTION = "load_images"
    DESCRIPTION = "从 input 批量加载图片，支持索引/批量模式、裁剪、transform 与遮罩输出；空选时回退到 64×64 占位图。"
    CATEGORY = "zzj/图片"

    def load_images(self, image_list, index, batch_mode, batch_align=False, max_images=0, unique_id=None, mask_data="", crop_data="", upload_mode="append", mask_output_enabled=False, mask_output_color="#ff0000", mask_output_opacity=100.0):
        mask_output_enabled = mask_output_enabled is True or str(mask_output_enabled).strip().lower() in ("true", "1")
        # 着色透明度：数值即百分比（0-100），越界与非法值收敛到 0-100。
        try:
            _opacity_pct = float(mask_output_opacity)
        except (TypeError, ValueError):
            _opacity_pct = 100.0
        _opacity_pct = max(0.0, min(100.0, _opacity_pct))
        mask_output_alpha = _opacity_pct / 100.0
        crop_padding_rgb = _parse_crop_padding_color(crop_data)
        # 空选/所列图片全部丢失时回退到内置占位图片（防报错，与视频加载器同一机制）。
        names = [n.strip() for n in (image_list or "").split("\n") if n.strip()]

        # 裁剪矩形改为逐图解析（见下方 crops_loaded）：每张图按自己的映射矩形独立裁剪
        def _load_names(names_list):
            images = []
            loaded_names = []
            orig_sizes = []  # 每张图裁剪前的原始尺寸 (w, h)
            crops_loaded = []  # 与 images 对齐，每张图自己的裁剪矩形（原图像素，None=该图不裁剪）
            transforms_loaded = []
            for name in names_list:
                try:
                    name_norm = _normalize_annotated_filename(name)
                    if name_norm.endswith(" [output]"):
                        output_root = os.path.realpath(_safe_dir('get_output_directory', 'output'))
                        rel_path = name_norm[:-len(" [output]")]
                        image_path = os.path.realpath(os.path.join(output_root, rel_path))
                        if os.path.commonpath([output_root, image_path]) != output_root:
                            continue
                    else:
                        image_path = folder_paths.get_annotated_filepath(name_norm)
                    if not image_path or not os.path.isfile(image_path):
                        continue

                    img = node_helpers.pillow(Image.open, image_path)
                    img = ImageOps.exif_transpose(img)
                    orig_size = img.size  # (w, h)
                    # 每张图独立裁剪：解析该图在映射中的矩形，把"压缩预览(3840)"坐标换算回原图像素
                    _crop_i = _parse_crop_data(crop_data, name)
                    if _crop_i:
                        _ow0, _oh0 = orig_size
                        _spr0 = max(_ow0, _oh0)
                        if _spr0 > 3840:
                            _ratio0 = _spr0 / 3840.0
                            _crop_i = (int(round(_crop_i[0] * _ratio0)),
                                       int(round(_crop_i[1] * _ratio0)),
                                       int(round(_crop_i[2] * _ratio0)),
                                       int(round(_crop_i[3] * _ratio0)))
                    if any(band in ("A", "a") for band in img.getbands()) or "transparency" in img.info:
                        # 合成到不透明背景，避免透明像素的 RGB 残留造成色边。
                        if img.mode == "La":
                            img = img.convert("LA")
                        rgba = img.convert("RGBA")
                        opaque = Image.new("RGBA", rgba.size, (0, 0, 0, 255))
                        img = Image.alpha_composite(opaque, rgba).convert("RGB")
                    else:
                        img = img.convert("RGB")
                    image = img
                    image = np.array(image).astype(np.float32) / 255.0
                    image = torch.from_numpy(image)[None,]
                    images.append(image)
                    loaded_names.append(name)
                    orig_sizes.append(orig_size)
                    # 仅在图成功载入 images 后再对齐追加裁剪，避免失败图导致列表错位
                    crops_loaded.append(_crop_i)
                    transforms_loaded.append(_parse_image_transform(crop_data, name))
                except Exception:
                    continue
            return images, loaded_names, orig_sizes, crops_loaded, transforms_loaded

        images, loaded_names, orig_sizes, crops_loaded, transforms_loaded = _load_names(names)
        if not images:
            # 空选（image_list 为空）或所列文件全部缺失/加载失败：加载兜底占位图片，避免输出空列表。
            fallback_names = _fallback_image_names()
            if fallback_names:
                images, loaded_names, orig_sizes, crops_loaded, transforms_loaded = _load_names(fallback_names)
            if not images:
                # 最终保险：即便 input 目录不可写/占位图丢失，也返回 64x64 占位张量而非空列表
                images, loaded_names, orig_sizes, crops_loaded, transforms_loaded = [
                    torch.zeros((1, FALLBACK_IMAGE_SIZE, FALLBACK_IMAGE_SIZE, 3), dtype=torch.float32)
                ], [""], [(FALLBACK_IMAGE_SIZE, FALLBACK_IMAGE_SIZE)], [None], [
                    {"flip_x": False, "flip_y": False}
                ]

        # 加载图片上限：max_images>0 时最多加载前 N 张（默认 0 表示无限制），对批次/列表模式均生效
        try:
            limit = int(max_images)
        except (TypeError, ValueError):
            limit = 0
        if limit > 0:
            images = images[:limit]
            loaded_names = loaded_names[:limit]
            orig_sizes = orig_sizes[:limit]
            crops_loaded = crops_loaded[:limit]
            transforms_loaded = transforms_loaded[:limit]

        # 解析遮罩数据
        # 语义约定：白色(255 / 1.0) = 用户绘制过的区域；黑色(0 / 0.0) = 未绘制区域
        # 所有返回均为 3D 张量 (1, H, W)，匹配官方 LoadImage 的 MASK 输出形状
        def _decode_mask(mask_str, ref_h, ref_w):
            if ref_h <= 0 or ref_w <= 0:
                return torch.zeros((1, max(1, ref_h), max(1, ref_w)), dtype=torch.float32)
            if not mask_str:
                return torch.zeros((1, ref_h, ref_w), dtype=torch.float32)
            try:
                import base64
                # 支持 "data:image/png;base64,xxx" 格式或纯 base64
                if mask_str.startswith("data:"):
                    _, b64part = mask_str.split(",", 1)
                else:
                    b64part = mask_str
                # 容错修复：工作流 JSON 保存/载入/复制往返可能丢失 '=' 填充或混入空白/引号，
                # 这里只保留合法 base64 字符并按长度补齐填充，避免 Incorrect padding
                b64part = "".join(ch for ch in str(b64part).strip() if ch in "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/=")
                b64part += "=" * ((4 - len(b64part) % 4) % 4)
                # 1) 过滤/补齐后只剩填充或空 → 用户从未画过遮罩（常见 data: 前缀后空、只有脏字符），不告警
                if not b64part or b64part.strip("=") == "":
                    return torch.zeros((1, ref_h, ref_w), dtype=torch.float32)
                raw = base64.b64decode(b64part)
                # 2) 解码后字节过小（<8 字节的 PNG 签名也不够）→ 无效脏数据，不告警
                if len(raw) < 8:
                    return torch.zeros((1, ref_h, ref_w), dtype=torch.float32)
                mask_pil = Image.open(io.BytesIO(raw)).convert("L")
                if mask_pil.size != (ref_w, ref_h):
                    mask_pil = mask_pil.resize((ref_w, ref_h), Image.LANCZOS)
                arr = np.array(mask_pil).astype(np.float32) / 255.0
                return torch.from_numpy(arr).unsqueeze(0)  # (1, H, W) — 3D
            except Exception as e:
                # 3) 真正的解码失败（有完整 base64 payload 也解出足量字节，但 PIL 无法识别），才打印告警
                print(f"[zzj图像加载器] 遮罩解码失败: {e}")
                return torch.zeros((1, ref_h, ref_w), dtype=torch.float32)

        # 合成只作用于 IMAGE，独立的 MASK 输出保持原始遮罩值不变。
        overlay_rgb = (1.0, 0.0, 0.0)
        try:
            color = str(mask_output_color or "#ff0000").strip()
            if len(color) == 7 and color.startswith("#"):
                overlay_rgb = tuple(int(color[i:i + 2], 16) / 255.0 for i in (1, 3, 5))
        except (TypeError, ValueError):
            pass

        def _apply_mask_tint(image_tensor, mask_tensor):
            # IMAGE 输出为硬边纯色覆盖（不沿用编辑器预览的半透明度），
            # 覆盖强度由“着色透明度”控制：100% 完全不透明，0% 等于不着色。
            alpha = (mask_tensor >= 0.5).to(dtype=image_tensor.dtype).unsqueeze(-1) * mask_output_alpha
            color_tensor = torch.tensor(overlay_rgb, dtype=image_tensor.dtype, device=image_tensor.device)
            tinted_rgb = image_tensor * (1.0 - alpha) + color_tensor * alpha
            return tinted_rgb.clamp(0.0, 1.0)

        # 逐图裁剪图片与遮罩，保持每个输出项同尺寸。
        for _ci, _crop in enumerate(crops_loaded):
            if _crop:
                _ow, _oh = orig_sizes[_ci]
                images[_ci] = _crop_tensor(images[_ci], _crop, _ow, _oh, crop_padding_rgb)

        masks = []
        for i, name in enumerate(loaded_names):
            orig_w, orig_h = orig_sizes[i]
            saved_mask = _parse_mask_data(mask_data, name)
            if isinstance(saved_mask, dict):
                # The PNG already includes the filled area in cropped-image coordinates.
                _, height, width, _ = images[i].shape
                mask = _decode_mask(saved_mask["png"] if crops_loaded[i] else "", height, width)
            else:
                mask = _decode_mask(saved_mask, orig_h, orig_w)
                if crops_loaded[i]:
                    mask = _crop_mask(mask, crops_loaded[i], orig_w, orig_h)
            transform = transforms_loaded[i]
            if transform["flip_x"] or transform["flip_y"]:
                images[i] = _transform_tensor(images[i], transform)
                mask = _transform_mask(mask, transform)
            masks.append(mask)

        if batch_mode:
            if len(images) == 0:
                # 统一空值契约：不再返回空列表，改为 64x64 占位图 + 全零遮罩
                return ([_empty_image_tensor()], [torch.zeros((1, FALLBACK_IMAGE_SIZE, FALLBACK_IMAGE_SIZE), dtype=torch.float32)])

            # 目标尺寸：批次内所有图最长边的最大值，以第一张图的宽高比为基准
            first_h, first_w = images[0].shape[1], images[0].shape[2]
            max_long = max(max(img.shape[1], img.shape[2]) for img in images)
            if first_w >= first_h:
                max_w = max_long
                max_h = max(1, int(round(max_long * first_h / first_w)))
            else:
                max_h = max_long
                max_w = max(1, int(round(max_long * first_w / first_h)))

            use_letterbox = bool(batch_align)

            resized = []
            resized_masks = []
            for img, mask in zip(images, masks):
                _, h, w, _ = img.shape

                if h == max_h and w == max_w:
                    resized.append(img)
                    resized_masks.append(mask)
                    continue

                img_arr = (img[0].numpy().clip(0, 1) * 255).astype(np.uint8)
                img_pil = Image.fromarray(img_arr, mode="RGB")
                mask_pil = Image.fromarray((mask[0].numpy() * 255).clip(0, 255).astype(np.uint8))
                if use_letterbox:
                    # letterbox 留边：等比缩放至完全放入 max_w×max_h，四周用黑色填充补齐
                    scale = min(max_h / h, max_w / w)
                    new_h = max(1, int(round(h * scale)))
                    new_w = max(1, int(round(w * scale)))
                    img_pil = img_pil.resize((new_w, new_h), Image.LANCZOS)
                    canvas = Image.new("RGB", (max_w, max_h))
                    left = (max_w - new_w) // 2
                    top = (max_h - new_h) // 2
                    canvas.paste(img_pil, (left, top))
                    img_pil = canvas
                    mask_pil = mask_pil.resize((new_w, new_h), Image.LANCZOS)
                    mask_canvas = Image.new("L", (max_w, max_h), 0)
                    mask_canvas.paste(mask_pil, (left, top))
                    mask_pil = mask_canvas
                else:
                    # 裁剪对齐（默认）：等比放大铺满 max_w×max_h，居中裁剪超出的长边
                    scale = max(max_h / h, max_w / w)
                    new_h = int(round(h * scale))
                    new_w = int(round(w * scale))
                    img_pil = img_pil.resize((new_w, new_h), Image.LANCZOS)
                    left = (new_w - max_w) // 2
                    top = (new_h - max_h) // 2
                    img_pil = img_pil.crop((left, top, left + max_w, top + max_h))
                    mask_pil = mask_pil.resize((new_w, new_h), Image.LANCZOS)
                    mask_pil = mask_pil.crop((left, top, left + max_w, top + max_h))

                arr = np.array(img_pil).astype(np.float32) / 255.0
                tensor = torch.from_numpy(arr)[None,]
                resized.append(tensor)
                mask_arr = np.array(mask_pil).astype(np.float32) / 255.0
                resized_masks.append(torch.from_numpy(mask_arr).unsqueeze(0))

            batch = torch.cat(resized, dim=0)
            mask_batch = torch.cat(resized_masks, dim=0)
            if mask_output_enabled:
                batch = _apply_mask_tint(batch, mask_batch)
            return ([batch], [mask_batch])
        else:
            if mask_output_enabled:
                images = [_apply_mask_tint(image, mask) for image, mask in zip(images, masks)]
            return (images, masks)

# -*- coding: utf-8 -*-
"""
从原插件 zzj_video_loader.py / zzj_audio_loader.py 中抽取的媒体工具函数，
供 ZzjImageLoader（高级）独立运行时使用。

原 image_loader 依赖整个 video_loader / audio_loader 模块（会连带引入大量
视频/音频节点与路由），此处只保留其用到的最小集合：
  - VIDEO_EXTENSIONS / AUDIO_EXTENSIONS（文件扩展名集合）
  - ffmpeg_path / _get_ffprobe_path（FFmpeg / FFprobe 路径探测）
"""

import os
import subprocess

ENCODE_ARGS = ['utf-8', 'replace']

VIDEO_EXTENSIONS = {'webm', 'mp4', 'mkv', 'gif', 'mov', 'avi', 'flv', 'wmv', 'm4v', 'mpg', 'mpeg', 'ts'}

AUDIO_EXTENSIONS = {
    'mp3', 'wav', 'ogg', 'flac', 'aac', 'm4a', 'wma', 'opus',
    'amr', 'ac3', 'aiff', 'au', 'mka', 'mp2', 'ra', 'voc', 'w64'
}


def ffmpeg_suitability(path):
    try:
        version = subprocess.run([path, "-version"], check=True,
                                 capture_output=True).stdout.decode(*ENCODE_ARGS)
    except Exception:
        return 0
    score = 0
    simple_criterion = [("libvpx", 20), ("264", 10), ("265", 3),
                        ("svtav1", 5), ("libopus", 1)]
    for criterion in simple_criterion:
        if version.find(criterion[0]) >= 0:
            score += criterion[1]
    copyright_index = version.find('2000-2')
    if copyright_index >= 0:
        try:
            score += int(version[copyright_index + 5:copyright_index + 9]) // 10
        except Exception:
            pass
    return score


def _get_ffmpeg_path():
    import shutil

    if "VHS_FORCE_FFMPEG_PATH" in os.environ:
        return os.environ.get("VHS_FORCE_FFMPEG_PATH")

    ffmpeg_paths = []
    imageio_ffmpeg_path = None
    try:
        from imageio_ffmpeg import get_ffmpeg_exe
        imageio_ffmpeg_path = get_ffmpeg_exe()
        ffmpeg_paths.append(imageio_ffmpeg_path)
    except Exception:
        pass

    if "VHS_USE_IMAGEIO_FFMPEG" in os.environ and imageio_ffmpeg_path:
        return imageio_ffmpeg_path

    system_ffmpeg = shutil.which("ffmpeg")
    if system_ffmpeg is not None:
        ffmpeg_paths.append(system_ffmpeg)

    if os.path.isfile("ffmpeg"):
        ffmpeg_paths.append(os.path.abspath("ffmpeg"))
    if os.path.isfile("ffmpeg.exe"):
        ffmpeg_paths.append(os.path.abspath("ffmpeg.exe"))

    # ComfyUI 根目录下的 ffmpeg/bin
    try:
        import folder_paths
        comfyui_dir = os.path.dirname(folder_paths.__file__)
        comfyui_dir = os.path.dirname(os.path.dirname(comfyui_dir))
    except Exception:
        comfyui_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    ffmpeg_bin = os.path.join(comfyui_dir, "ffmpeg", "bin")
    if os.path.isdir(ffmpeg_bin):
        if os.path.isfile(os.path.join(ffmpeg_bin, "ffmpeg.exe")):
            ffmpeg_paths.append(os.path.join(ffmpeg_bin, "ffmpeg.exe"))
        elif os.path.isfile(os.path.join(ffmpeg_bin, "ffmpeg")):
            ffmpeg_paths.append(os.path.join(ffmpeg_bin, "ffmpeg"))

    if len(ffmpeg_paths) == 0:
        print("[zzj图像节点] No valid ffmpeg found.")
        return None
    elif len(ffmpeg_paths) == 1:
        return ffmpeg_paths[0]
    else:
        return max(ffmpeg_paths, key=ffmpeg_suitability)


ffmpeg_path = _get_ffmpeg_path()

_ffprobe_path = None


def _get_ffprobe_path():
    """由 ffmpeg 路径推断同名 ffprobe（大小写无关），兜底 PATH / 启动器 ffmpeg 目录。
    都找不到时返回 None。"""
    global _ffprobe_path
    if _ffprobe_path is not None:
        return _ffprobe_path
    _ffprobe_path = ""
    cands = []
    if ffmpeg_path:
        d = os.path.dirname(ffmpeg_path)
        cands += [os.path.join(d, "ffprobe.exe"), os.path.join(d, "ffprobe")]
    try:
        import shutil
        w = shutil.which("ffprobe")
        if w:
            cands.append(w)
    except Exception:
        pass
    try:
        import folder_paths
        launcher_dir = os.path.dirname(os.path.dirname(os.path.dirname(folder_paths.__file__)))
    except Exception:
        launcher_dir = os.path.dirname(os.path.dirname(os.path.dirname(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))))))
    cands += [
        os.path.join(launcher_dir, "ffmpeg", "bin", "ffprobe.exe"),
        os.path.join(launcher_dir, "ffmpeg", "bin", "ffprobe"),
    ]
    for c in cands:
        if c and os.path.isfile(c):
            _ffprobe_path = c
            break
    return _ffprobe_path or None

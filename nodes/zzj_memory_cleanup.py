# -*- coding: utf-8 -*-
import ctypes
from ctypes import wintypes
import os
import time
import platform
import gc
from server import PromptServer
import comfy.model_management

try:
    import psutil
except ImportError:
    psutil = None

# EmptyWorkingSet 只需要“查询信息 + 设置配额”权限，避免对每个进程请求 PROCESS_ALL_ACCESS。
_PROCESS_QUERY_INFORMATION = 0x0400
_PROCESS_SET_QUOTA = 0x0100
# 重试之间等待的毫秒数（原实现为每轮固定 sleep(1)，默认 3 轮会阻塞 3 秒以上）
_RETRY_SETTLE_DELAY = 0.05
# 达到该释放量后不再继续重试
_RETRY_ENOUGH_FREED_MB = 128


def _require_psutil():
    if psutil is None:
        raise RuntimeError("zzj内存清理需要 psutil，请执行 pip install psutil 后重启 ComfyUI")


from ._zzj_common import ANY as any
class ZzjVRAMCleanup:
    @classmethod
    def INPUT_TYPES(s):
        return {
            "required": {
                "offload_model": ("BOOLEAN", {"default": True}),
                "offload_cache": ("BOOLEAN", {"default": True}),
            },
            "optional": {
                "anything": (any, {}),
            },
            "hidden": {
                "unique_id": "UNIQUE_ID",
                "extra_pnginfo": "EXTRA_PNGINFO",
            }
        }

    RETURN_TYPES = (any,)
    RETURN_NAMES = ("output",)
    OUTPUT_NODE = True
    FUNCTION = "empty_cache"
    DESCRIPTION = "卸载模型并清空显存/缓存（OUTPUT 节点，每次排队都会执行）。"
    CATEGORY = "zzj/内存"

    @classmethod
    def IS_CHANGED(s, **kwargs):
        # 返回当前时间戳，确保每次都执行
        return float(time.time())

    def empty_cache(self, offload_model, offload_cache, anything=None, unique_id=None, extra_pnginfo=None):
        try:
            if offload_model:
                comfy.model_management.unload_all_models()

            if offload_cache:
                gc.collect()
                comfy.model_management.soft_empty_cache()
                PromptServer.instance.prompt_queue.set_flag("free_memory", True)

            print(f"显存清理完成 [卸载模型: {offload_model}, 清空缓存: {offload_cache}]")

        except Exception as e:
            print(f"显存清理失败: {str(e)}")

        return (anything,)


class ZzjRAMCleanup:
    @classmethod
    def INPUT_TYPES(s):
        return {
            "required": {
                "clean_file_cache": ("BOOLEAN", {"default": True, "label": "清理文件缓存"}),
                "clean_processes": ("BOOLEAN", {"default": True, "label": "清理进程内存"}),
                "clean_dlls": ("BOOLEAN", {"default": True, "label": "清理未使用DLL"}),
                "retry_times": ("INT", {
                    "default": 3,
                    "min": 1,
                    "max": 10,
                    "step": 1,
                    "label": "重试次数"
                }),
            },
            "optional": {
                "anything": (any, {}),
            },
            "hidden": {
                "unique_id": "UNIQUE_ID",
                "extra_pnginfo": "EXTRA_PNGINFO",
            }
        }

    RETURN_TYPES = (any,)
    RETURN_NAMES = ("output",)
    OUTPUT_NODE = True
    FUNCTION = "clean_ram"
    DESCRIPTION = "清理文件缓存、进程工作集与未使用 DLL 以释放内存（Windows 生效）。"
    CATEGORY = "zzj/内存"

    @classmethod
    def IS_CHANGED(s, **kwargs):
        # 返回当前时间戳，确保每次都执行
        return float(time.time())

    def get_ram_usage(self):
        memory = psutil.virtual_memory()
        return memory.percent, memory.available / (1024 * 1024)

    def clean_ram(self, clean_file_cache, clean_processes, clean_dlls, retry_times, anything=None, unique_id=None, extra_pnginfo=None):
        _require_psutil()
        try:
            before_usage, before_available = self.get_ram_usage()
            system = platform.system()
            self_pid = os.getpid()
            attempts = max(1, int(retry_times))

            for attempt in range(attempts):
                if clean_file_cache:
                    try:
                        if system == "Windows":
                            ctypes.windll.kernel32.SetSystemFileCacheSize(-1, -1, 0)
                        elif system == "Linux":
                            libc = ctypes.CDLL("libc.so.6")
                            libc.malloc_trim(0)
                    except Exception:
                        pass

                if clean_processes and system == "Windows":
                    for process in psutil.process_iter(['pid']):
                        pid = process.info.get('pid')
                        # 跳过系统空闲/System 进程与自身进程
                        if pid is None or pid <= 4 or pid == self_pid:
                            continue
                        handle = None
                        try:
                            handle = ctypes.windll.kernel32.OpenProcess(
                                wintypes.DWORD(_PROCESS_QUERY_INFORMATION | _PROCESS_SET_QUOTA),
                                wintypes.BOOL(False),
                                wintypes.DWORD(pid),
                            )
                            if handle:
                                ctypes.windll.psapi.EmptyWorkingSet(handle)
                        except Exception:
                            continue
                        finally:
                            if handle:
                                ctypes.windll.kernel32.CloseHandle(handle)

                if clean_dlls:
                    try:
                        if system == "Windows":
                            ctypes.windll.kernel32.SetProcessWorkingSetSize(-1, -1, -1)
                    except Exception:
                        pass

                if attempt + 1 >= attempts:
                    break
                now_available = psutil.virtual_memory().available / (1024 * 1024)
                if now_available - before_available >= _RETRY_ENOUGH_FREED_MB:
                    break
                time.sleep(_RETRY_SETTLE_DELAY)

            after_usage, after_available = self.get_ram_usage()
            freed_mb = after_available - before_available
            print(f"内存清理完成 [{before_usage:.1f}% → {after_usage:.1f}%, 释放: {freed_mb:.0f}MB]")

        except Exception as e:
            print(f"内存清理失败: {str(e)}")

        return (anything,)

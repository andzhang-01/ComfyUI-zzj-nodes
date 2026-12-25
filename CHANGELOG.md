# 更新日志 / Changelog

## 1.0.0 — 2026-12-25

首个带 ComfyUI Registry 元数据的发布版本。

### 发布与打包
- 新增 `pyproject.toml`：`name = "zzj-nodes"`、`version = "1.0.0"`、`license = { file = "LICENSE" }`、`[tool.comfy]`（PublisherId / DisplayName / Icon / requires-comfyui）。
- 新增 `LICENSE`（GNU GPL-3.0）、`NOTICE`、`.gitignore`、`.comfyignore`、`CHANGELOG.md`、`icon.png`、`assets/zzj_theme_icon.png`、`tests/` 与 `.github/workflows/`。
- `requirements.txt` 精简为 `psutil`、`opencv-python-headless`、`diskcache`；不再声明 torch / numpy / Pillow / aiohttp；`scipy`、`imageio-ffmpeg`、`llama-cpp-python` 改为可选。
- V3 节点 `ZzjImageLibrary` 经 `NODE_CLASS_MAPPINGS` 注册（ComfyUI 加载器中 `NODE_CLASS_MAPPINGS` 与 `comfy_entrypoint` 互斥，存在 mappings 时不会调用 entrypoint；执行层对 `IO.ComfyNode` 子类自动走 V3 路径），`define_schema` 补 `description`。
- 图库收藏/随机分类配置迁至 `ComfyUI/user/zzj_gallery/`（旧文件自动迁移，写入失败不再抛异常）。
- `nodes/zzj_qwen_prompt_optimizer.py` 移除 `sys.path.insert`，改用相对导入。
- 安全：`/zzj_list_dirs`、`/zzj_mkdir`、`/zzj_quick_dirs`、`/zzj_save_real`、`/zzj_qwen/.../install_llama` 增加本机同源校验（非本机返回 403）。

### 节点
- 共 55 个节点：54 个经典节点 + 1 个 V3 图库节点，分布 9 个 `zzj/*` 分类。
- 移出注册表：`ZzjWanLoraManager`、`ZzjSaveImageJPG`（源文件保留）。

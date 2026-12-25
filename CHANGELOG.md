# 更新日志 / Changelog

## 1.0.0 — 2026-12-25

首个带 ComfyUI Registry 元数据的发布版本。

### 发布与打包
- 新增 `pyproject.toml`：`name = "zzj-nodes"`、`version = "1.0.0"`、`license = { file = "LICENSE" }`、`[tool.comfy]`（PublisherId / DisplayName / Icon / requires-comfyui）。
- 新增 `LICENSE`、`NOTICE`、`.gitignore`、`.comfyignore`、`CHANGELOG.md`、`icon.png`、`assets/zzj_theme_icon.png`、`tests/` 与 `.github/workflows/`。
- `requirements.txt` 精简为 `psutil`、`opencv-python-headless`、`diskcache`；不再声明 torch / numpy / Pillow / aiohttp；`scipy`、`imageio-ffmpeg`、`llama-cpp-python` 改为可选。
- V3 节点 `ZzjImageLibrary` 改经 `comfy_entrypoint()` → `ComfyExtension.get_node_list()` 导出，不再放入 `NODE_CLASS_MAPPINGS`；`define_schema` 补 `description`。
- 图库收藏/随机分类配置迁至 `ComfyUI/user/zzj_gallery/`（旧文件自动迁移，写入失败不再抛异常）。
- `nodes/zzj_qwen_prompt_optimizer.py` 移除 `sys.path.insert`，改用相对导入。
- 安全：`/zzj_list_dirs`、`/zzj_mkdir`、`/zzj_quick_dirs`、`/zzj_save_real`、`/zzj_qwen/.../install_llama` 增加本机同源校验（非本机返回 403）。

### 节点
- 共 55 个节点：54 个经典节点 + 1 个 V3 图库节点，分布 9 个 `zzj/*` 分类。
- 移出注册表：`ZzjWanLoraManager`、`ZzjSaveImageJPG`（源文件保留）。

### 品牌统一（2026-12-26，发布前清理）
- 图库模块彻底去掉上游缩写 `ghil`，统一为 `zzj_gallery`：
  - 文件：`zzj_gallery_catalog.py`、`web/zzj_gallery.js`、`web/zzj_gallery_crop.js`、`web/zzj_gallery_favorites.js`
  - 路由：`/zzj_ghil/*` → `/zzj_gallery/*`
  - CSS / 消息 / DOM / 属性：`zzj-ghil-*` → `zzj-gallery-*`、`zzjGhil*` → `zzjGallery*`、`zzj_gallery_browser`、`zzj_gallery_selection`
  - 目录：资产目录 `models/GHIL/` → `models/zzj_gallery/`；上传子目录 `GHIL` / `time_image` → `zzj_gallery` / `zzj_prompt_image`；用户配置目录 `user/zzj_ghil/` → `user/zzj_gallery/`
- 移除图库界面中的「原始图库」外链（第三方站点）；`web/galleries/` 仅在「版权 · 致谢」弹窗保留上游仓库链接。
- 清理其他残留：`nodes/zzj_load_image.py` 删除 `__ghm-` 文件名后缀兼容分支；`web/zzj_any_exists.js` 删除 `gh_input_type` 旧属性回退；`timeImageManualHeightV4` → `zzjManualHeightV4`；`_timeManual*` → `_zzjManual*`；`window.PORTRAIT_DATA` → `window.ZZJ_PORTRAIT_DATA`；图库收藏 localStorage 键 `portrait-atlas-*` → `zzj-gallery-*`。
- 源码注释中的上游项目名/链接全部移除，来源署名统一由 `NOTICE` 承担；`web/zzj_color_widget.js` 的 GPL-3.0 版权头按要求保留。
- 新增 `tests/test_packaging.py::TestNamingHygiene` 防回归（禁止其他品牌标识出现在代码与页面中）。
- **不兼容提示**：此前版本保存的工作流中 `zzjGhil*` 属性、`zzj_ghil_selection` 事件、`gh_input_type` 与 `timeImageManualHeightV4` 不再读取，会回退默认值；原有 `models/GHIL/` 数据需改名放到 `models/zzj_gallery/`。

### 更早的内部维护记录（1.0.0 之前）
- `zzj_image_loader.py` 的媒体加载依赖改为引用本包内 `_zzj_media_utils`
- 根 `__init__.py` 补齐 `zzj_safe_handler`、`_safe_dir`、保存节点配套路由，并统一注册全部节点
- `AnyType` 统一收敛到 `nodes/_zzj_common.py`；删除各节点文件本地的 mappings 与云同步死代码 `zzj_cloud_store.js`
- 删除与 `ZzjBigDisplay` 重复的 `ZzjDisplayAny`、无用节点 `ZzjTitle`
- `ZzjMultiImageCompare` 由「多图输入 + 拼接输出」改为单输入末端显示节点（原生预览）
- `ZzjMultiImageCompare` 前端新增节点内图像显示区（运行后读取原生预览）
- `ZzjMultiImageLayout` 的「说明文字」改为单个多行框（每行对应一张图、留空自动编号）
- 删除 `ZzjCanvasCompare`；`ZzjBigDisplay` 前端精简为标题 + A/B 端口 + 点击切换
- `ZzjPromptImageResolution` 的「限制图像最大边 / 对齐倍数」与「启用图片」解耦
- Time-image 相关 6 个节点均为参考交互思路的独立重写，未拷贝原插件源码

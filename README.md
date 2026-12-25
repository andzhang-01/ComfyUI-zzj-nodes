# ComfyUI-zzj-nodes · 独立精简包

从「小珠光」「孤海工具箱（GoohaiTools）」「Comfyui-Memory_Cleanup」「lg_tools（LAOGOU）」「孤海图库（Goohai-ImageLibrary-Comfyui）」等插件提取节点，并参考 Time-image 的交互思路独立重写（未拷贝源码），统一改为 `zzj` 标识，整理为可独立安装的精简包。

- **后端节点总数：55**（54 经典 + 1 V3 图库；其中 6 个为 Time-image 交互思路独立重写）
- **分类数：9**
- 节点 ID 统一 `Zzj` 前缀；完整可搜索清单见 `zzj节点总览.html`
- **版本：1.0.0** · 更新记录见 [CHANGELOG.md](CHANGELOG.md) · 许可见 [LICENSE](LICENSE) / [NOTICE](NOTICE)

> **English summary** — `zzj-nodes` is a ComfyUI custom node pack (55 nodes) covering image loading/saving/compare, image & mask scaling/cropping tools, a LoRA manager, Qwen prompt optimizer / text-encode nodes, and logic/slider/math/annotation utilities. Categories: `zzj/*`. Install via ComfyUI Manager / `comfy node install zzj-nodes`, or clone into `ComfyUI/custom_nodes/`. Nodes are Windows-friendly but only the RAM cleanup and native clipboard features are Windows-specific; see the safety notes (section 8) for local-only HTTP routes and the optional runtime pip install used by the Qwen optimizer node.

---

## 一、安装

### 方式 0：ComfyUI Manager / Registry（推荐）

- 在 ComfyUI Manager 中搜索 `zzj nodes`，或在终端执行 `comfy node install zzj-nodes`。
- 该方式会自动安装 `requirements.txt` 中的依赖，并支持后续更新检测。
- 需要 ComfyUI 版本满足 `pyproject.toml` 中 `requires-comfyui` 的要求（含 `comfy_api.latest` 的较新版本，V3 图库节点才能注册）。

### 方式 A：直接复制（绿色安装）

1. 关闭 ComfyUI。
2. 把整个 `ComfyUI-zzj-nodes` 文件夹复制到 ComfyUI 插件目录：

   ```
   ComfyUI/
   └── custom_nodes/
       └── ComfyUI-zzj-nodes/     ← 整个文件夹放这里
   ```

3. 启动 ComfyUI，在节点菜单的 `zzj/*` 各分类下即可看到全部节点。

### 方式 B：Git 克隆（便于后续更新）

```bash
cd /path/to/ComfyUI/custom_nodes
git clone <仓库地址> ComfyUI-zzj-nodes
```

### 方式 C：安装依赖

torch / numpy / Pillow / aiohttp 由 ComfyUI 自带，无需重复安装。`requirements.txt` 只包含本包必需的 `psutil`、`opencv-python-headless`、`diskcache`：

```bash
cd /path/to/ComfyUI/custom_nodes/ComfyUI-zzj-nodes
pip install -r requirements.txt
```

> `scipy`、`imageio-ffmpeg`、`llama-cpp-python` 为可选依赖，按需自行安装。`llama-cpp-python` 需与 ComfyUI 的 CUDA 版本精确匹配，建议使用 Qwen 提示词优化节点内置的「一键安装」按钮，不要手动 pip，避免版本冲突。

### GHIL 图库数据（`ZzjImageLibrary` 需要）

`ZzjImageLibrary` 不随包携带图像数据，运行时读取 `ComfyUI/models/GHIL/`，目录结构如下：

```
ComfyUI/
└── models/
    └── GHIL/
        ├── costume/   （服装：costume-zh.json + 图像文件）
        ├── pose/      （姿势：pose-zh.json + 图像文件）
        ├── hair/      （发型：hairstyle-zh.json + 图像文件）
        ├── portrait/  （人像：portrait-zh.json + 图像文件）
        └── 自定义/    （用户上传）
```

未放置数据时该节点会提示文件缺失，其余 54 个节点不受影响。

安装完成后**重启 ComfyUI** 生效。

---

## 二、新插件 / 新增节点的安装格式

### ComfyUI 自定义节点插件的最小结构

ComfyUI 通过 `custom_nodes/` 下每个文件夹根部的 `__init__.py` 识别插件，一个能正常安装的最简插件只需：

```
custom_nodes/
└── 我的插件/
    ├── __init__.py        # 必须：注册节点的入口
    ├── requirements.txt   # 可选：依赖清单
    ├── nodes/…            # 可选：后端节点实现
    └── web/…              # 可选：前端自定义 UI（JS/CSS）
```

`__init__.py` 里必须导出两个字典，ComfyUI 启动时读取它们：

```python
from .nodes.zzj_xxx import ZzjXxx

NODE_CLASS_MAPPINGS = {          # 节点 ID → 节点类（决定节点能否被加载）
    "ZzjXxx": ZzjXxx,
}
NODE_DISPLAY_NAME_MAPPINGS = {   # 节点 ID → 菜单里显示的显示名
    "ZzjXxx": "zzj示例节点",
}
WEB_DIRECTORY = "./web"          # 可选：声明前端目录
```

> 本包统一遵循「根 `__init__.py` 集中注册、`nodes/*.py` 只写节点实现、不各自写 mappings」的约定，避免重复注册。

### 在本包内新增一个节点

按下面三步即可加一个新节点（以 `ZzjXxx` 为例）：

1. **后端**：新建 `nodes/zzj_xxx.py`，节点类需含 `INPUT_TYPES`、`RETURN_TYPES`、`FUNCTION`、`CATEGORY`（推荐再写 `DESCRIPTION`）：

   ```python
   class ZzjXxx:
       @classmethod
       def INPUT_TYPES(cls):
           return {"required": {"value": ("FLOAT", {"default": 0.5})}}
       RETURN_TYPES = ("FLOAT",)
       FUNCTION = "run"
       CATEGORY = "zzj/数值"
       DESCRIPTION = "示例：原样返回一个浮点数"
       def run(self, value):
           return (value,)
   ```

2. **注册**：在根 `__init__.py` 里 import 并登记到两个 mappings（见上）。

3. **前端（可选）**：新建 `web/zzj_xxx.js`，通过 `import { app } from "../../scripts/app.js"` 挂载自定义 UI。

   无前端时节点自动退化为 ComfyUI 默认控件，不影响后端功能。

---

## 三、节点清单（按分类）

### zzj/图片（20）

| 节点ID | 显示名 |
| --- | --- |
| `ZzjImageLoader` | zzj图像加载器（高级） |
| `ZzjImageSave` | zzj图像保存 |
| `ZzjImageSaveCustom` | zzj图像保存（高级） |
| `ZzjImageCompare` | zzj图像对比 |
| `ZzjImageCompareCustom` | zzj图像对比（高级） |
| `ZzjImageSize` | zzj获取尺寸 |
| `ZzjImageScaleByAspectRatioV2` | zzj图片缩放高速版 |
| `ZzjLoadImage` | zzj加载图像 |
| `ZzjLoadBatchImage` | zzj加载批次图像 |
| `ZzjImageSaveAdvanced` | zzj图像保存（自定义） |
| `ZzjImageScaleV2` | zzj图像缩放V2 |
| `ZzjLongShortEdge` | zzj长边短边 |
| `ZzjImageScaleRange` | zzj图像缩放（范围） |
| `ZzjImageScalePixel` | zzj图像缩放按像素 |
| `ZzjRatioResolution` | zzj比例与分辨率 |
| `ZzjPromptImageResolution` | zzj提示词+图像+分辨率 |
| `ZzjMultiImageCompare` | zzj多图对比 |
| `ZzjMultiImageLayout` | zzj多图排版 |
| `ZzjNullSafeBatch` | zzj空值安全批量图像 |
| `ZzjImageLibrary` | zzj加载图库（V3） |

### zzj/遮罩（12）

| 节点ID | 显示名 |
| --- | --- |
| `ZzjMaskAnalysis` | zzj遮罩分析 |
| `ZzjMaskDetect` | zzj遮罩检测 |
| `ZzjMaskCrop` | zzj遮罩裁剪 |
| `ZzjMaskCropV2` | zzj遮罩裁剪V2 |
| `ZzjCropRestore` | zzj裁剪恢复 |
| `ZzjMaskAlign` | zzj遮罩对齐v2 |
| `ZzjMaskCenterAlign` | zzj遮罩中心对齐 |
| `ZzjMaskRatio` | zzj遮罩比例计算 |
| `ZzjMaskBlend` | zzj遮罩混合运算 |
| `ZzjMaskGrowthBlur` | zzj遮罩模糊生长按比例 |
| `ZzjMaskCornerFixer` | zzj遮罩圆角消除 |
| `ZzjMaskTopExpansion` | zzj头顶遮罩 |

### zzj/Qwen（3）

| 节点ID | 显示名 |
| --- | --- |
| `ZzjQwenImagePromptOptimizer` | zzj Qwen提示词优化 |
| `ZzjTextEncodeQwenImage21` | zzj Qwen文本编码 |
| `ZzjRestoreQwenImage21` | zzj Qwen还原 |

### zzj/逻辑（10）

| 节点ID | 显示名 |
| --- | --- |
| `ZzjSelector` | zzj选择器（高级） |
| `ZzjBooleanSelector` | zzj布尔 |
| `ZzjBoolNot` | zzj反向布尔 |
| `ZzjBoolSwitch` | zzj布尔开关 |
| `ZzjAnySwitch` | zzj任意切换 |
| `ZzjAnyExists` | zzj万能是否存在 |
| `ZzjRouteBlocker` | zzj路由阻断 |
| `ZzjIgnoreGroups` | zzj忽略多组 |
| `ZzjLazySwitch1way` | zzj惰性开关 |
| `ZzjLazySwitch2way` | zzj惰性开关双路 |

### zzj/数值（4）

| 节点ID | 显示名 |
| --- | --- |
| `ZzjUniversalSlider` | zzj万能滑条 |
| `ZzjMathExpression` | zzj数学运算 |
| `ZzjFloatSlider` | zzj浮点滑条 |
| `ZzjFloatSlider02` | zzj浮点滑条 0-2 |

### zzj/模型（1）

| 节点ID | 显示名 |
| --- | --- |
| `ZzjLoraManager` | zzj LoRA 管理加载器 |

### zzj/内存（2）

| 节点ID | 显示名 |
| --- | --- |
| `ZzjVRAMCleanup` | zzj显存清理 |
| `ZzjRAMCleanup` | zzj内存清理 |

### zzj/其他（1）

| 节点ID | 显示名 |
| --- | --- |
| `ZzjBigDisplay` | zzj展示任意 |

### zzj/注释（2 后端 + 1 前端虚拟）

| 节点ID | 显示名 | 说明 |
| --- | --- | --- |
| `ZzjTextLabel` | zzj文字标签 | 画布文字标签，双击编辑、右键属性、拖拽右下角调字号 |
| `ZzjPinNote` | zzj小红点注释 | 小红点画布注释，点击展开、双击编辑、可吸附节点 |
| `ZzjNote` | zzj注释 | 前端虚拟节点（由 `web/zzj_note.js` 注册，无后端，不计入 55） |

---

## 四、目录结构

```
ComfyUI-zzj-nodes/
├── __init__.py                 # 节点统一注册 + 保存节点配套路由
├── zzj_image_library.py        # V3 图库节点 + /zzj_ghil/* 路由
├── zzj_ghil_catalog.py         # 图库目录/路径/索引辅助
├── zzj_windows_clipboard.py    # 原生剪贴板工具（图像保存“复制到剪贴板”）
├── pyproject.toml              # ComfyUI Registry 元数据（name / version / dependencies / PublisherId）
├── requirements.txt            # 仅必需依赖（psutil / opencv-python-headless / diskcache）
├── LICENSE                     # MIT（需先确认上游插件许可兼容性，见 NOTICE）
├── NOTICE                      # 第三方组件与来源说明
├── CHANGELOG.md                # 版本更新日志
├── icon.png                    # 400×400 插件图标（Registry [tool.comfy].Icon）
├── assets/zzj_theme_icon.png   # 图像加载器兜底占位图
├── tests/test_packaging.py     # 静态打包/注册/安全校验（CI 运行，不随 Registry 分发）
├── .github/workflows/          # ci.yml（测试） + publish.yml（打版本发布 Registry）
├── .gitignore / .comfyignore
├── zzj节点总览.html            # 可搜索的节点总览页
├── nodes/
│   ├── _zzj_common.py          # AnyType / ANY 任意类型占位符（统一收敛）
│   ├── _zzj_media_utils.py     # 媒体工具（FFmpeg 探测 + 扩展名集合）
│   └── zzj_*.py                # 各节点后端实现（共 45 个文件）
├── zzj_resources/              # Qwen 运行库（llama-cpp 运行时 + 内置系统提示词）
└── web/                        # 前端自定义 UI（32 个 JS = 31 自研 + 1 第三方 pinyin-pro.esm.js，另含 galleries/ 图库子目录）
```

---

## 五、依赖说明

| 依赖 | 是否必需 | 说明 |
| --- | --- | --- |
| torch / numpy / Pillow / aiohttp | 必需 | ComfyUI 自带，无需重复安装 |
| opencv-python-headless（cv2） | 遮罩类 / Qwen 节点必需 | 遮罩模糊生长、圆角消除、裁剪V2、Qwen 文本编码使用（列出在 `requirements.txt`） |
| scipy | 遮罩裁剪V2 可选 | 仅「填充孔洞」用到 |
| psutil | 内存清理节点必需 | 读取内存使用率、遍历进程清理工作集 |
| diskcache | Qwen 提示词优化必需 | 节点内置依赖检测与一键安装 |
| llama-cpp-python | Qwen 提示词优化必需 | 需 GGUF 模型；建议用节点内置一键安装 |
| ffmpeg / ffprobe | 可选 | 仅「图像加载器」加载视频/音频时用到 |
| imageio-ffmpeg | 可选 | 未装 ffmpeg 时自动兜底 |

---

## 六、前端交互说明

自定义前端 UI 已随 `web/` 目录提取，以下节点带完整前端交互界面：

- `ZzjImageSave` / `ZzjImageSaveCustom` → `web/zzj_image_save.js`（`ZzjImageSaveAdvanced` 使用原生控件，无专属前端）
- `ZzjImageCompare` / `ZzjImageCompareCustom` → `web/zzj_image_compare.js`
- `ZzjBigDisplay`（A/B 双路预览、点击切换）→ `web/zzj_big_display.js`
- `ZzjSelector` / `ZzjBooleanSelector` → `web/zzj_selector.js` / `zzj_boolean_selector.js`
- `ZzjLoraManager` → `web/zzj_lora_manager.js`
- `ZzjRatioResolution` → `web/zzj_ratio_resolution.js`
- `ZzjUniversalSlider`（自定义滑条）→ `web/zzj_universal_slider.js`
- `ZzjAnySwitch` / `ZzjAnyExists` → `web/zzj_any_switch.js` / `zzj_any_exists.js`
- `ZzjBoolSwitch` → `web/zzj_bool_switch.js`
- `ZzjImageScaleV2` / `ZzjImageScalePixel`（取色器）→ `web/zzj_color_widget.js`
- `ZzjIgnoreGroups` → `web/zzj_ignore_groups.js`
- `ZzjNote`（纯前端虚拟节点）→ `web/zzj_note.js`
- `ZzjImageLibrary` → `web/zzj_ghil.js`（+ `web/galleries/` 图库页面）
- `ZzjQwenImagePromptOptimizer` → `web/zzj_qwen_prompt_optimizer.js`
- `ZzjTextEncodeQwenImage21` → `web/zzj_qwen_text_encode.js`
- `ZzjPromptImageResolution` → `web/zzj_prompt_image_resolution.js`
- `ZzjMultiImageLayout` → `web/zzj_multi_image_layout.js`
- `ZzjMultiImageCompare` → 无专属前端（原生预览显示，节点内不额外注入界面）
- `ZzjTextLabel` / `ZzjPinNote` → `web/zzj_text_label.js` / `zzj_pin_note.js`

退化为 ComfyUI 默认控件的节点（后端逻辑完整，不影响使用）：

- `ZzjImageLoader` —— 前端深度依赖未提取的姿势库/媒体库生态，保持默认控件
- `ZzjImageSize` / `ZzjImageScaleByAspectRatioV2` / `ZzjBoolNot` —— 本就无专门前端

---

## 七、已知问题与注意事项

1. **同类节点存在冗余（保留以兼容旧工作流，新工作流按下列推荐选用）**：
   - 保存类：`ZzjImageSave`（标准，含画布预览/右键下载）、`ZzjImageSaveCustom`（自定义目录/文件名），`ZzjImageSaveAdvanced`（自定义路径/格式/DPI/透传）与前两者部分重叠：**新工作流推荐 `ZzjImageSaveCustom` 或 `ZzjImageSaveAdvanced`**。
   - 滑条类：`ZzjFloatSlider`（0–1）/ `ZzjFloatSlider02`（0–2）与 `ZzjUniversalSlider` 重叠，前两者范围/步长硬编码：**推荐 `ZzjUniversalSlider`**。
   - 对比类：`ZzjImageCompare` / `ZzjImageCompareCustom`（后者仅多透明背景观察模式）；缩放类：`ZzjImageScaleV2` / `ZzjImageScalePixel` 输入几乎一致（Pixel 多「扩展遮罩/布尔」输出），另有 `ZzjImageScaleByAspectRatioV2`（torch 批量高速）与 `ZzjImageScaleRange`（范围限制）。
   - 遮罩类：`ZzjMaskAnalysis`（扩缩）/ `ZzjMaskGrowthBlur`（生长+模糊）/ `ZzjMaskTopExpansion`（头顶）/ `ZzjMaskBlend`（BBOX 混合）在「改变遮罩边界」上功能交叉，按场景取用。
2. **已移出注册表的节点**：
   - `ZzjWanLoraManager`（原标记 `DEPRECATED = True`）——源文件保留在 `nodes/zzj_lora_manager.py`，新工作流请使用 `ZzjLoraManager`。
   - `ZzjSaveImageJPG`——与 `ZzjImageSave` 功能重叠且路径处理有缺陷（硬编码相对 `output` 目录、`cls` 形参误写），已从注册表移除；源文件保留在 `nodes/zzj_save_image_jpg.py`，需要时可自行改回注册行。
3. **功能不全（可接受，已在文档标注）**：`ZzjImageLoader` 无前端；`ZzjImageSave` 的「浏览媒体库」界面未随包提取；`ZzjFloatSlider` / `ZzjFloatSlider02` 无 int/float 切换。
4. **元数据**：全部 54 个经典节点均有 `DESCRIPTION`，V3 节点 `ZzjImageLibrary` 在 `define_schema` 中带 `description`；完整说明另见 `zzj节点总览.html`。

---

## 八、安全说明与网络行为

**本机同源限制（仅允许 127.0.0.1 / localhost 且 Origin 与 Host 一致的页面调用，否则返回 403）**

| 路由 | 作用 |
| --- | --- |
| `POST /zzj_list_dirs` | 枚举本机目录（保存节点的目录选择器） |
| `POST /zzj_mkdir` | 在指定已存在目录下新建子目录 |
| `POST /zzj_quick_dirs` | 返回桌面/文档/下载/磁盘等快捷目录 |
| `POST /zzj_save_real` | 把当前批次原图写入 ComfyUI temp 目录（随机文件名） |
| `POST /zzj_qwen/prompt_optimizer/install_llama` | 触发 llama-cpp-python 依赖安装（另需 body 中 `confirm: true`） |

调用时需用 `URL` 访问 ComfyUI（本机 `http://127.0.0.1:端口` 或 `http://localhost:端口`）。如果通过 `--listen 0.0.0.0`、反代或内网穿透从其它机器访问，上述接口（保存节点「浏览文件夹 / 新建文件夹 / 下载原图」与 Qwen 节点「一键安装」按钮）会返回 403，其余节点与正常生成不受影响。

**运行时联网与安装**

- 除下方 Qwen 节点外，插件不会主动联网；`ZzjImageLibrary` 仅读取本地 `models/GHIL/`，界面中的「原始图库」按钮是浏览器跳转到外部站点（`ai-costume-gallery.pages.dev`）。
- `ZzjQwenImagePromptOptimizer` 的「一键安装」在用户确认后：请求 `api.github.com` 查询 `JamePeng/llama-cpp-python` 的 releases，选匹配当前系统 / Python / CUDA 的 wheel，然后执行 `python -m pip install --force-reinstall --no-deps diskcache <wheel_url>`。**下载内容未做哈希校验**；如不希望节点触发安装，可手动安装 `llama-cpp-python` 与 `diskcache`，不要点该按钮。
- 媒体加载（视频/音频）会调用本机 `ffmpeg / ffprobe`（PATH 或 ComfyUI 自带位置，或 `imageio-ffmpeg` 提供的二进制）；媒体库上传接口只写入用户选择的媒体库目录并限制大小。
- 本插件不包含遥测、统计上报或自动更新机制。

---

## 九、更新日志

完整记录见 [CHANGELOG.md](CHANGELOG.md)。当前版本 **1.0.0**（首次以 `pyproject.toml` 元数据对外发布）。

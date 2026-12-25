# -*- coding: utf-8 -*-
"""静态打包校验：不导入 torch / ComfyUI，可在 CI 直接运行。"""
import ast
import pathlib
import re
import struct
import tomllib
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
EXPECTED_DEPS = ["psutil", "opencv-python-headless", "diskcache"]


def _mapping_keys():
    tree = ast.parse((ROOT / "__init__.py").read_text(encoding="utf-8"))
    maps = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") in (
            "NODE_CLASS_MAPPINGS",
            "NODE_DISPLAY_NAME_MAPPINGS",
        ):
            maps[node.targets[0].id] = [k.value for k in node.value.keys]
    return maps


def _requirements_lines():
    text = (ROOT / "requirements.txt").read_text(encoding="utf-8")
    return [line.split("#", 1)[0].strip() for line in text.splitlines() if line.split("#", 1)[0].strip()]


class TestPyproject(unittest.TestCase):
    def setUp(self):
        self.data = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        self.project = self.data["project"]
        self.comfy = self.data.get("tool", {}).get("comfy", {})

    def test_project_fields(self):
        self.assertEqual(self.project["name"], "zzj-nodes")
        self.assertRegex(self.project["version"], r"^\d+\.\d+\.\d+$")
        self.assertTrue(self.project["description"])
        self.assertEqual(self.project["license"], {"file": "LICENSE"})
        self.assertTrue((ROOT / "LICENSE").is_file())
        license_text = (ROOT / "LICENSE").read_text(encoding="utf-8")
        self.assertIn("GNU GENERAL PUBLIC LICENSE", license_text)
        self.assertIn("Version 3, 29 June 2007", license_text)
        self.assertNotIn("MIT License", license_text)
        self.assertIn("License :: OSI Approved :: GNU General Public License v3 (GPLv3)", self.project["classifiers"])
        self.assertTrue((ROOT / "NOTICE").is_file())
        self.assertIn("General Public License v3.0", (ROOT / "NOTICE").read_text(encoding="utf-8"))
        self.assertRegex(self.project["requires-python"], r"^>=")
        self.assertIn("Repository", self.project["urls"])
        self.assertIn("Operating System :: OS Independent", self.project["classifiers"])

    def test_tool_comfy_fields(self):
        for key in ("PublisherId", "DisplayName", "Icon", "requires-comfyui"):
            self.assertTrue(self.comfy.get(key), f"[tool.comfy].{key} 为空")

    def test_dependencies_minimal(self):
        deps = self.project["dependencies"]
        self.assertEqual(deps, EXPECTED_DEPS)
        self.assertFalse(any(d.lower().startswith(("torch", "numpy", "pillow", "aiohttp")) for d in deps))
        self.assertEqual(_requirements_lines(), EXPECTED_DEPS)

    def test_version_consistent(self):
        changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        self.assertIn(f"## {self.project['version']}", changelog)


class TestNodeRegistration(unittest.TestCase):
    def setUp(self):
        self.maps = _mapping_keys()
        self.init_src = (ROOT / "__init__.py").read_text(encoding="utf-8")
        self.lib_src = (ROOT / "zzj_image_library.py").read_text(encoding="utf-8")

    def test_classic_mappings_consistent(self):
        class_keys = self.maps["NODE_CLASS_MAPPINGS"]
        display_keys = self.maps["NODE_DISPLAY_NAME_MAPPINGS"]
        self.assertEqual(len(class_keys), 55)
        self.assertEqual(set(class_keys), set(display_keys))
        self.assertEqual(len(set(class_keys)), len(class_keys))
        self.assertIn("ZzjImageLibrary", class_keys)
        self.assertNotIn("ZzjWanLoraManager", class_keys)
        self.assertNotIn("ZzjSaveImageJPG", class_keys)

    def test_v3_node_goes_through_mappings(self):
        # ComfyUI load_custom_node(): NODE_CLASS_MAPPINGS 与 comfy_entrypoint 是 if / elif 关系，
        # 根模块存在 mappings 时不会再调用 entrypoint；因此 V3 图库节点必须放进 NODE_CLASS_MAPPINGS，
        # 由执行层按 _ComfyNodeInternal 走 define_schema 路径。
        self.assertNotIn("def comfy_entrypoint", self.init_src)
        self.assertNotIn("ZzjImageLibraryExtension", self.init_src + self.lib_src)
        self.assertIn("ZzjImageLibrary", self.maps["NODE_CLASS_MAPPINGS"])
        self.assertIn("class ZzjImageLibrary(IO.ComfyNode)", self.lib_src)
        self.assertIn("def define_schema", self.lib_src)
        self.assertIn("description=", self.lib_src)

    def test_required_files(self):
        for rel in ("pyproject.toml", "requirements.txt", "LICENSE", "NOTICE", "CHANGELOG.md",
                    "icon.png", "assets/zzj_theme_icon.png", ".gitignore", ".comfyignore"):
            self.assertTrue((ROOT / rel).is_file(), rel)

    def test_icon_is_400_square_png(self):
        data = (ROOT / "icon.png").read_bytes()
        self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")
        width, height = struct.unpack(">II", data[16:24])
        self.assertEqual((width, height), (400, 400))


class TestLocalOnlySecurity(unittest.TestCase):
    def test_root_management_routes_guarded(self):
        src = (ROOT / "__init__.py").read_text(encoding="utf-8")
        self.assertEqual(src.count("if not _zzj_require_local(request):"), 4)
        for route in ("/zzj_save_real", "/zzj_list_dirs", "/zzj_mkdir", "/zzj_quick_dirs"):
            self.assertIn(f'@routes.post("{route}")', src)

    def test_qwen_install_route_guarded(self):
        src = (ROOT / "nodes" / "zzj_qwen_prompt_optimizer.py").read_text(encoding="utf-8")
        block = src.split("async def qwen_image_install_llama(request):", 1)[1][:400]
        self.assertIn("is_local_clipboard_request(request)", block)

    def test_config_not_in_package_root(self):
        src = (ROOT / "zzj_image_library.py").read_text(encoding="utf-8")
        self.assertIn("get_user_directory", src)
        self.assertIn('"zzj_gallery"', src)
        self.assertIsNone(re.search(r"ROOT / \"(favorites|random_categories)\.json\"", src))

    def test_no_sys_path_insert_in_nodes(self):
        for path in (ROOT / "nodes").glob("*.py"):
            self.assertNotIn("sys.path.insert", path.read_text(encoding="utf-8"), path.name)

    def test_local_request_checker(self):
        import importlib.util
        import types

        spec = importlib.util.spec_from_file_location("zzj_clipboard", ROOT / "zzj_windows_clipboard.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)

        def req(remote, host, origin):
            return types.SimpleNamespace(
                remote=remote, host=host, headers={"Origin": origin} if origin else {}
            )

        check = module.is_local_clipboard_request
        self.assertTrue(check(req("127.0.0.1", "127.0.0.1:8188", "http://127.0.0.1:8188")))
        self.assertTrue(check(req("127.0.0.1", "localhost:8188", "http://localhost:8188")))
        self.assertFalse(check(req("192.168.1.9", "192.168.1.5:8188", "http://192.168.1.5:8188")))
        self.assertFalse(check(req("127.0.0.1", "127.0.0.1:8188", "http://evil.example")))
        self.assertFalse(check(req("127.0.0.1", "127.0.0.1:8188", "")))
        self.assertFalse(check(req("127.0.0.1", "evil.example:8188", "http://evil.example:8188")))


class TestNamingHygiene(unittest.TestCase):
    """代码内不得残留其他插件的品牌标识；来源署名统一放在 NOTICE / README。"""

    BANNED = (
        "ghil", "guhai", "goohai", "__ghm-", "gh_input_type", "time_image",
        "timeimagemanualheightv4", "_timemanual", "portrait-atlas",
        "window.portrait_data", "ai-costume-gallery.pages.dev", "time-image",
        "laogou", "lg_tools", "comfyui-memory_cleanup", "孤海", "小珠光",
    )
    CODE_SUFFIXES = {".py", ".js", ".mjs", ".html", ".css"}

    def test_no_foreign_brand_in_code(self):
        offenders = []
        for path in ROOT.rglob("*"):
            if not path.is_file() or path.suffix.lower() not in self.CODE_SUFFIXES:
                continue
            rel = path.relative_to(ROOT).as_posix()
            if rel.startswith((".git/", "tests/")):
                continue
            text = path.read_text(encoding="utf-8").lower()
            offenders.extend(f"{rel}: {token}" for token in self.BANNED if token in text)
        self.assertEqual(offenders, [])

    def test_gallery_files_use_zzj_names(self):
        for rel in ("zzj_gallery_catalog.py", "web/zzj_gallery.js", "web/zzj_gallery_crop.js", "web/zzj_gallery_favorites.js"):
            self.assertTrue((ROOT / rel).is_file(), rel)
        for rel in ("zzj_ghil_catalog.py", "web/zzj_ghil.js", "web/zzj_ghil_crop.js", "web/zzj_ghil_favorites.js"):
            self.assertFalse((ROOT / rel).exists(), rel)

    def test_gallery_routes_prefixed(self):
        src = (ROOT / "zzj_image_library.py").read_text(encoding="utf-8")
        self.assertIn("/zzj_gallery/", src)
        self.assertIn('"zzj_gallery"', src)
        js = (ROOT / "web" / "zzj_gallery.js").read_text(encoding="utf-8")
        self.assertIn("/zzj_gallery/", js)

    def test_gpl_credit_kept(self):
        # web/zzj_color_widget.js 源自 GPL-3.0 代码，版权署名必须保留
        src = (ROOT / "web" / "zzj_color_widget.js").read_text(encoding="utf-8")
        self.assertIn("GPL-3.0", src)
        self.assertIn("https://github.com/1038lab", src)


if __name__ == "__main__":
    unittest.main()

"""powerfulMARK 回归测试：python -m unittest discover -s tests -v"""
from __future__ import annotations

import io
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from powerfulmark import core, installer  # noqa: E402
from powerfulmark.tools import ToolRegistry  # noqa: E402


class ParseTest(unittest.TestCase):
    def test_newline_renders_as_newline(self):
        out = core.render("第一行\n第二行", lambda n, c, a: "")
        self.assertIn("第一行<br>\n第二行<br>", out)

    def test_four_ticks_hold_three_ticks(self):
        src = ("````markdown_viewer\n"
               "```cpp_highlighter\n"
               "#include<iostream>\n"
               "```\n"
               "````")
        blocks = core.parse(src)
        self.assertEqual(len(blocks), 1)
        b = blocks[0]
        self.assertIsInstance(b, core.Fence)
        self.assertEqual((b.marker, b.info, b.closed), ("````", "markdown_viewer", True))
        self.assertIn("```cpp_highlighter", b.lines)
        self.assertIn("#include<iostream>", b.lines)
        self.assertIn("```", b.lines)
        self.assertNotIn("````", b.lines)

    def test_close_must_be_exact_count(self):
        src = "```highlighter\na\n````\nb\n```\n"
        blocks = core.parse(src)
        self.assertEqual(len(blocks), 1)
        self.assertTrue(blocks[0].closed)
        self.assertIn("````", blocks[0].lines)
        self.assertEqual(blocks[0].lines[-1], "b")

    def test_unclosed_fence(self):
        b = core.parse("````viewer\nx\n")[0]
        self.assertFalse(b.closed)
        self.assertEqual(b.lines, ["x"])

    def test_split_info(self):
        self.assertEqual(core.split_info("cpp_highlighter a=1"), ("cpp_highlighter", "a=1"))
        self.assertEqual(core.split_info(""), ("", ""))


class InlineTest(unittest.TestCase):
    def test_inline_formatting(self):
        s = core.inline("**粗** *斜* `x<y` [站](https://a.com) [坏](javascript:alert(1))")
        self.assertIn("<strong>粗</strong>", s)
        self.assertIn("<em>斜</em>", s)
        self.assertIn("<code>x&lt;y</code>", s)
        self.assertIn('href="https://a.com"', s)
        self.assertNotIn('href="javascript:', s)

    def test_list_and_heading(self):
        out = core.render("# 标题\n- 甲\n- 乙\n1. 一", lambda n, c, a: "")
        self.assertIn("<h1>标题</h1>", out)
        self.assertIn("<ul><li>甲</li></ul><br>\n<ul><li>乙</li></ul>", out)
        self.assertIn("<ol><li>一</li></ol>", out)
        self.assertEqual(out.count("<br>"), 4)


class ToolsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.ext = Path(self.tmp.name) / "extensions"
        self.registry = ToolRegistry(self.ext)

    def tearDown(self):
        self.tmp.cleanup()

    def test_default_and_language_highlighter(self):
        r = self.registry.dispatch("", "a<b", "")
        self.assertEqual(r, "<pre><code>a&lt;b</code></pre>")
        r = self.registry.dispatch("cpp_highlighter", "#include", "")
        self.assertIn('class="language-cpp"', r)

    def test_missing_tool_hint(self):
        r = self.registry.dispatch("safe_viewer", "x", "")
        self.assertIn("未安装", r)
        self.assertIn("install safe_viewer", r)

    def test_extension_dispatch(self):
        d = self.ext / "safe_viewer"
        d.mkdir(parents=True)
        (d / "tool.py").write_text(
            "def render(content, args):\n    return '<div>OK:' + content + '|' + args + '</div>'\n",
            encoding="utf-8",
        )
        self.assertEqual(self.registry.installed(), ["safe_viewer"])
        self.assertEqual(self.registry.dispatch("safe_viewer", "hi", "w=3"),
                         "<div>OK:hi|w=3</div>")

    def test_extension_error_is_contained(self):
        d = self.ext / "bad_tool"
        d.mkdir(parents=True)
        (d / "tool.py").write_text("def render(c, a):\n    raise RuntimeError('boom')\n", encoding="utf-8")
        self.assertIn("pm-error", self.registry.dispatch("bad_tool", "", ""))


class InstallerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.ext = Path(self.tmp.name) / "extensions"

    def tearDown(self):
        self.tmp.cleanup()

    @staticmethod
    def make_zip(entries: dict[str, str]) -> bytes:
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            for name, body in entries.items():
                zf.writestr(name, body)
        return buf.getvalue()

    def test_install_from_zip(self):
        data = self.make_zip({
            "markdown_viewer/tool.py": "def render(c,a): return '<i>'+c+'</i>'",
            "markdown_viewer/readme.txt": "x",
            "other_tool/tool.py": "pass",
        })
        calls = []
        def fake_fetch(url, dest):
            calls.append(url)
            dest.write_bytes(data)
        dest, files = installer.install("markdown_viewer", self.ext, fetch=fake_fetch)
        self.assertTrue((dest / "tool.py").is_file())
        self.assertIn("readme.txt", files)
        self.assertEqual(len(files), 2)
        self.assertIn("codeload.github.com/a-hippo67/hippo-powerfulMARK2/zip/refs/heads/main", calls[0])
        self.assertEqual(ToolRegistry(self.ext).installed(), ["markdown_viewer"])

    def test_installfrom_zip_nested_folder(self):
        data = self.make_zip({"markdown_viewer/tool.py": "def render(c,a): return 'ok'"})
        dest, _ = installer.install(
            "https://example.com/bundle.zip", self.ext, from_url=True,
            name="markdown_viewer", fetch=lambda u, d: d.write_bytes(data),
        )
        self.assertTrue((dest / "tool.py").is_file())
        self.assertFalse((dest / "markdown_viewer").exists())
        self.assertEqual(ToolRegistry(self.ext).installed(), ["markdown_viewer"])

    def test_codeload_wrapper(self):
        data = self.make_zip({
            "hippo-powerfulMARK2-main/.gitignore": "__pycache__/",
            "hippo-powerfulMARK2-main/markdown_viewer/tool.py": "def render(c,a): return 'ok'",
            "hippo-powerfulMARK2-main/cpp_highlighter/tool.py": "def render(c,a): return 'ok'",
        })
        dest, _ = installer.install("markdown_viewer", self.ext, fetch=lambda u, d: d.write_bytes(data))
        self.assertTrue((dest / "tool.py").is_file())

    def test_install_refuses_existing(self):
        data = self.make_zip({"x/tool.py": "pass"})
        installer.install("x", self.ext, fetch=lambda u, d: d.write_bytes(data))
        with self.assertRaises(installer.InstallError):
            installer.install("x", self.ext, fetch=lambda u, d: d.write_bytes(data))
        installer.install("x", self.ext, force=True, fetch=lambda u, d: d.write_bytes(data))

    def test_tree_url_plan(self):
        url = "https://github.com/a-hippo67/hippo-powerfulMARK2/tree/main/picture_viewer_base64"
        zip_url, prefix, name = installer.plan_download(url, True)
        self.assertEqual(name, "picture_viewer_base64")
        self.assertEqual(prefix, "picture_viewer_base64/")
        self.assertTrue(zip_url.endswith("/zip/refs/heads/main"))

    def test_zip_slip_rejected(self):
        data = self.make_zip({"markdown_viewer/../../evil.py": "bad"})
        with self.assertRaises(installer.InstallError):
            installer.install("markdown_viewer", self.ext, fetch=lambda u, d: d.write_bytes(data))

    def test_uninstall(self):
        (self.ext / "x").mkdir(parents=True)
        (self.ext / "x" / "tool.py").write_text("pass", encoding="utf-8")
        installer.uninstall("x", self.ext)
        self.assertFalse((self.ext / "x").exists())
        with self.assertRaises(installer.InstallError):
            installer.uninstall("../x", self.ext)


class ExtensionDemoTest(unittest.TestCase):
    """extensions_src 是 hippo-powerfulMARK2 的示例内容。"""

    def setUp(self):
        self.registry = ToolRegistry(ROOT / "extensions_src")

    def test_all_demos_render(self):
        names = ["cpp_highlighter", "python_highlighter", "json_highlighter",
                 "html_highlighter", "markdown_viewer"]
        self.assertEqual(self.registry.installed(), sorted(names))
        samples = {
            "cpp_highlighter": "#include <iostream>\nint x = 1; // hi",
            "python_highlighter": "def f(x):\n    return 'hi'  # note",
            "json_highlighter": '{"a": true, "b": [1, 2]}',
            "html_highlighter": '<div class="x">a &amp; b</div>',
            "markdown_viewer": "# 标题\n```cpp\nint x; // c\n```",
        }
        for name in names:
            with self.subTest(name=name):
                out = self.registry.dispatch(name, samples[name], "")
                self.assertNotIn("pm-error", out)
                self.assertNotIn("未安装", out)
                self.assertIn("<span", out)

    def test_nested_markdown_viewer(self):
        src = ("````markdown_viewer\n"
               "```cpp_highlighter\n"
               "#include<iostream>\n"
               "// note\n"
               "```\n"
               "这里不闭合 markdown_viewer\n"
               "````")
        out = core.render(src, self.registry.dispatch)
        self.assertNotIn("未安装", out)
        self.assertIn("class=\"t-comment\"", out)
        self.assertIn("这里不闭合 markdown_viewer", out)


class CliTest(unittest.TestCase):
    def test_render_command(self):
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "demo.pm"
            src.write_text("甲\n乙\n````markdown_viewer\n```cpp\nint x;\n```\n````", encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, str(ROOT / "powerful_mark.py"), "render", str(src)],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            html = src.with_suffix(".html").read_text(encoding="utf-8")
            self.assertIn("甲<br>\n乙<br>", html)
            self.assertIn("未安装", html)  # markdown_viewer 本期还没做
            self.assertIn("markdown_viewer", html)


if __name__ == "__main__":
    unittest.main()

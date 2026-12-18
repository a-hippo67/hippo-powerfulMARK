"""工具调度：内置 highlighter + extensions/<name>/tool.py 扩展。

扩展约定：目录 extensions/<name>/ 下放 tool.py，暴露
    def render(content: str, args: str) -> str
返回 HTML 片段。本期只留接口，不自带任何扩展实现。
"""
from __future__ import annotations

import html
import importlib.util
import re
import sys
from pathlib import Path
from types import ModuleType

BUILTINS = ("highlighter",)
_SAFE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")


def highlighter(content: str, args: str, tool_name: str = "highlighter") -> str:
    lang = args.split()[0] if args.split() else ""
    if not lang and tool_name.endswith("_highlighter"):
        lang = tool_name[: -len("_highlighter")]
    cls = f' class="language-{html.escape(lang, quote=True)}"' if lang else ""
    return f"<pre{cls}><code>{html.escape(content)}</code></pre>"


def valid_name(name: str) -> bool:
    return bool(name) and bool(_SAFE_NAME.fullmatch(name)) and ".." not in name


class ToolRegistry:
    def __init__(self, ext_dir: str | Path):
        self.ext_dir = Path(ext_dir)
        self._cache: dict[str, ModuleType | None] = {}

    def installed(self) -> list[str]:
        if not self.ext_dir.is_dir():
            return []
        return sorted(
            p.name for p in self.ext_dir.iterdir()
            if p.is_dir() and valid_name(p.name) and (p / "tool.py").is_file()
        )

    def builtin_names(self) -> list[str]:
        return list(BUILTINS)

    def _module(self, name: str) -> ModuleType | None:
        if name in self._cache:
            return self._cache[name]
        path = self.ext_dir / name / "tool.py"
        mod: ModuleType | None = None
        if path.is_file():
            try:
                spec = importlib.util.spec_from_file_location(f"pm_ext_{name}", path)
                if spec and spec.loader:
                    mod = importlib.util.module_from_spec(spec)
                    sys.modules[spec.name] = mod
                    spec.loader.exec_module(mod)
            except Exception:
                mod = None
        self._cache[name] = mod
        return mod

    def resolve(self, name: str):
        """返回可调用渲染函数，找不到返回 None。"""
        if not name:
            return lambda content, args: highlighter(content, args)
        if name in BUILTINS:
            return lambda content, args: highlighter(content, args, name)
        mod = self._module(name)
        if mod is not None:
            fn = getattr(mod, "render", None) or getattr(mod, "main", None)
            if callable(fn):
                return fn
            return None
        # cpp_highlighter -> 内置高亮器，语言取前缀
        if name.endswith("_highlighter"):
            return lambda content, args: highlighter(content, args, name)
        # 单个单词按语言名处理（兼容传统 ```python 写法）
        if re.fullmatch(r"[A-Za-z0-9+#.-]+", name):
            return lambda content, args: highlighter(content, args, name)
        return None

    def dispatch(self, name: str, content: str, args: str) -> str:
        fn = self.resolve(name)
        if fn is None:
            safe = html.escape(name or "(空)")
            return (
                f'<div class="pm-missing">工具 <code>{safe}</code> 未安装。'
                f'运行 <code>python powerful_mark.py install {safe}</code> 安装扩展。</div>'
            )
        try:
            result = fn(content, args)
        except Exception as exc:  # 扩展崩了不能带走整个文档
            return (
                f'<div class="pm-error">工具 <code>{html.escape(name)}</code> 执行失败：'
                f"{html.escape(str(exc))}</div>"
            )
        if not isinstance(result, str):
            return f'<div class="pm-error">工具 <code>{html.escape(name)}</code> 未返回 HTML 字符串。</div>'
        return result

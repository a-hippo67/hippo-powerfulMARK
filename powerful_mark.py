#!/usr/bin/env python3
"""powerfulMARK 命令行入口：渲染 / 扩展安装卸载。

    python powerful_mark.py render file.pm [-o out.html]
    python powerful_mark.py install markdown_viewer
    python powerful_mark.py installfrom <zip-url|github-tree-url> [name]
    python powerful_mark.py uninstall markdown_viewer
    python powerful_mark.py list
    python powerful_mark.py tools
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from powerfulmark import __version__, core, installer
from powerfulmark.tools import ToolRegistry

DEFAULT_EXT = Path(__file__).resolve().parent / "extensions"


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="powerful_mark.py", description="powerfulMARK 工具")
    p.add_argument("--ext-dir", default=str(DEFAULT_EXT), help="扩展目录（默认 ./extensions）")
    p.add_argument("-V", "--version", action="version", version=f"powerfulMARK {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True)

    r = sub.add_parser("render", help="渲染 .pm 文件为 HTML")
    r.add_argument("file", type=Path)
    r.add_argument("-o", "--output", type=Path, help="输出路径，默认同目录同名 .html")

    i = sub.add_parser("install", help="从 hippo-powerfulMARK2 安装扩展")
    i.add_argument("name")
    i.add_argument("--force", action="store_true", help="已存在则覆盖")

    f = sub.add_parser("installfrom", help="从 GitHub tree 链接或 zip 直链安装")
    f.add_argument("url")
    f.add_argument("name", nargs="?", help="扩展名，默认从链接推断")
    f.add_argument("--force", action="store_true")

    u = sub.add_parser("uninstall", help="卸载扩展")
    u.add_argument("name")

    sub.add_parser("list", help="列出已安装扩展")
    sub.add_parser("tools", help="列出可用工具")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    ext_dir = Path(args.ext_dir).resolve()
    registry = ToolRegistry(ext_dir)

    try:
        if args.cmd == "render":
            text = args.file.read_text(encoding="utf-8")
            out = args.output or args.file.with_suffix(".html")
            out.write_text(core.render_page(text, registry.dispatch), encoding="utf-8")
            print(f"已渲染：{out}")
        elif args.cmd == "install":
            dest, files = installer.install(args.name, ext_dir, force=args.force)
            print(f"已安装 {dest.name}：{len(files)} 个文件 -> {dest}")
        elif args.cmd == "installfrom":
            dest, files = installer.install(
                args.url, ext_dir, from_url=True, force=args.force, name=args.name
            )
            print(f"已安装 {dest.name}：{len(files)} 个文件 -> {dest}")
        elif args.cmd == "uninstall":
            dest = installer.uninstall(args.name, ext_dir)
            print(f"已卸载：{dest}")
        elif args.cmd == "list":
            names = registry.installed()
            print("\n".join(names) if names else "（未安装扩展）")
        elif args.cmd == "tools":
            print("内置：" + "、".join(registry.builtin_names()))
            print("已安装：" + ("、".join(registry.installed()) or "（无）"))
    except (installer.InstallError, OSError, UnicodeError) as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

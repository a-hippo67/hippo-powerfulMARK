"""powerfulMARK 解析与渲染核心。

与 Markdown 的三点差异：
1. 源码里换一行就渲染为换一行（文本块用 <br> 保留每一行的边界）。
2. 围栏是 3 个及以上反引号，闭合必须恰好同样个数，不能多也不能少。
3. 围栏 info 是工具调用：第一个词是工具名，后面是参数；裸 ``` 默认 highlighter。
"""
from __future__ import annotations

import html
import re
from dataclasses import dataclass, field

_FENCE_OPEN = re.compile(r"^[ \t]*(`{3,})(.*)$")
_HEADING = re.compile(r"^[ \t]{0,3}(#{1,6})[ \t]+(.*)$")
_UL = re.compile(r"^[ \t]{0,3}[-*+][ \t]+(.*)$")
_OL = re.compile(r"^[ \t]{0,3}\d+\.[ \t]+(.*)$")
_QUOTE = re.compile(r"^[ \t]{0,3}>[ \t]?(.*)$")
_CODE_SPAN = re.compile(r"`([^`\n]+?)`")
_STRONG = re.compile(r"\*\*(.+?)\*\*")
_EM = re.compile(r"(?<!\*)\*([^*\n]+?)\*(?!\*)|(?<!_)_([^_\n]+?)_(?!_)")
_LINK = re.compile(r"\[([^\]]+)\]\(([^)\s]+)\)")
_SAFE_URL = re.compile(r"^(?:https?://|/|\.{1,2}/|#|[A-Za-z]:[\\/])", re.I)


@dataclass
class Fence:
    marker: str
    info: str
    lines: list[str] = field(default_factory=list)
    closed: bool = False


@dataclass
class TextBlock:
    lines: list[str] = field(default_factory=list)


Block = Fence | TextBlock


def parse(text: str) -> list[Block]:
    """按行解析，返回块列表。未闭合围栏也会作为 Fence 返回（closed=False）。"""
    blocks: list[Block] = []
    text_lines: list[str] = []
    fence: Fence | None = None

    def flush_text() -> None:
        if text_lines:
            blocks.append(TextBlock(list(text_lines)))
            text_lines.clear()

    for line in text.splitlines():
        m = _FENCE_OPEN.match(line)
        if m is None:
            (fence.lines if fence else text_lines).append(line)
            continue

        marker, info = m.group(1), m.group(2).strip()
        if fence is not None:
            # 闭合只认「恰好同样个数 + 纯空白」，其他一律是围栏内容
            if line.strip() == fence.marker:
                fence.closed = True
                blocks.append(fence)
                fence = None
            else:
                fence.lines.append(line)
            continue

        flush_text()
        fence = Fence(marker=marker, info=info)

    if fence is not None:
        blocks.append(fence)
    flush_text()
    return blocks


def split_info(info: str) -> tuple[str, str]:
    """'cpp_highlighter x=1' -> ('cpp_highlighter', 'x=1')"""
    parts = info.split(None, 1)
    return (parts[0], parts[1].strip() if len(parts) > 1 else "") if parts else ("", "")


def inline(text: str) -> str:
    """行内 Markdown 子集，先转义 HTML，再处理代码/链接/粗斜体。"""
    escaped = html.escape(text, quote=False)
    codes: list[str] = []

    def keep_code(m: re.Match[str]) -> str:
        codes.append(f"<code>{m.group(1)}</code>")
        return f"\x00PMCODE{len(codes) - 1}\x00"

    s = _CODE_SPAN.sub(keep_code, escaped)

    def link(m: re.Match[str]) -> str:
        label, url = m.group(1), m.group(2)
        if not _SAFE_URL.match(url):
            return m.group(0)
        return f'<a href="{html.escape(url, quote=True)}">{label}</a>'

    s = _LINK.sub(link, s)
    s = _STRONG.sub(r"<strong>\1</strong>", s)
    s = _EM.sub(lambda m: "<em>" + (m.group(1) or m.group(2)) + "</em>", s)
    for i, code in enumerate(codes):
        s = s.replace(f"\x00PMCODE{i}\x00", code)
    return s


def _render_list(line: str, ordered: bool) -> str:
    """一行一个列表项：不跨行合并，保持「一行渲染一行」。"""
    pattern = _OL if ordered else _UL
    m = pattern.match(line)
    tag = "ol" if ordered else "ul"
    return f"<{tag}><li>{inline(m.group(1))}</li></{tag}>" if m else line


def render_text(block: TextBlock) -> str:
    """每一行都对应渲染结果中的一行，行与行之间用 <br> 分隔。"""
    out: list[str] = []
    lines = block.lines
    i = 0
    while i < len(lines):
        line = lines[i]
        if _UL.match(line):
            out.append(_render_list(line, False))
            i += 1
            continue
        if _OL.match(line):
            out.append(_render_list(line, True))
            i += 1
            continue
        m = _HEADING.match(line)
        if m:
            level = len(m.group(1))
            out.append(f"<h{level}>{inline(m.group(2))}</h{level}>")
        elif line.strip() == "---":
            out.append("<hr>")
        else:
            q = _QUOTE.match(line)
            body = q.group(1) if q else line
            rendered = inline(body)
            out.append(f"<blockquote>{rendered}</blockquote>" if q else rendered)
        i += 1
    return "<br>\n".join(out) + ("<br>" if out else "")


def render(text: str, dispatch) -> str:
    """渲染为 HTML 片段。dispatch(name, content, args) -> HTML 字符串。"""
    parts: list[str] = []
    for block in parse(text):
        if isinstance(block, TextBlock):
            parts.append(render_text(block))
            continue
        name, args = split_info(block.info)
        content = "\n".join(block.lines)
        parts.append(dispatch(name, content, args))
    return "\n".join(parts)


PAGE = """<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<title>powerfulMARK</title>
<style>
body{max-width:860px;margin:32px auto;padding:0 20px;font:16px/1.65 -apple-system,"Segoe UI","Microsoft YaHei",sans-serif;color:#222;background:#fff}
pre{background:#f5f6f8;border:1px solid #e3e5e8;border-radius:8px;padding:14px 16px;overflow:auto;white-space:pre-wrap;word-break:break-word}
code{font-family:Consolas,"Cascadia Code",monospace;font-size:.92em}
pre code{background:none;padding:0}
:not(pre)>code{background:#f1f2f4;border-radius:4px;padding:2px 5px}
h1,h2,h3,h4,h5,h6{line-height:1.3;margin:.9em 0 .5em}
blockquote{border-left:3px solid #d0d4da;margin:.4em 0;padding-left:12px;color:#555}
.pm-missing,.pm-error{border:1px solid #f0c0c0;background:#fff6f6;border-radius:8px;padding:10px 14px;color:#a12d2d}
.pm-note{color:#888;font-size:.85em}
a{color:#2563eb}
</style></head><body>
{body}
</body></html>
"""


def render_page(text: str, dispatch) -> str:
    return PAGE.replace("{body}", render(text, dispatch))

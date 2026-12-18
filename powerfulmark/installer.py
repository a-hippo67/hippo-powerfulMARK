"""扩展下载与安装：下 zip -> 解压 -> 放到 extensions/<name>/。

install NAME 默认从 https://github.com/a-hippo67/hippo-powerfulMARK2/tree/main/NAME 取；
installfrom URL 接受 GitHub tree 链接或任意 zip 直链。
"""
from __future__ import annotations

import re
import shutil
import tempfile
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

from .tools import valid_name

OWNER = "a-hippo67"
REPO = "hippo-powerfulMARK2"
BRANCH = "main"
TREE_RE = re.compile(
    r"^https?://(?:www\.)?github\.com/([^/]+)/([^/]+)/tree/([^/]+)/(.*)$", re.I
)
UA = "powerfulMARK-installer/1.0"


class InstallError(Exception):
    pass


def repo_zip_url(owner: str = OWNER, repo: str = REPO, branch: str = BRANCH) -> str:
    # github.com/archive 的 CONNECT 隧道常被代理掐断；codeload 是同一仓库的官方 zip 端点
    return f"https://codeload.github.com/{owner}/{repo}/zip/refs/heads/{branch}"


def plan_download(target: str, from_url: bool) -> tuple[str, str, str]:
    """返回 (zip_url, zip 内目录前缀, 扩展名)。"""
    if from_url:
        m = TREE_RE.match(target.strip())
        if m:
            owner, repo, branch, sub = m.groups()
            sub = sub.strip("/")
            if not sub:
                raise InstallError("tree 链接没有指向具体扩展目录")
            name = sub.split("/")[-1]
            return repo_zip_url(owner, repo, branch), sub + "/", name
        if re.search(r"\.zip(?:$|\?)", target, re.I):
            tail = target.split("?")[0].rstrip("/").split("/")[-1]
            name = re.sub(r"\.zip$", "", tail, flags=re.I) or "extension"
            return target, "", name
        raise InstallError("installfrom 只接受 GitHub tree 链接或 .zip 直链")
    if not valid_name(target):
        raise InstallError(f"非法扩展名：{target}")
    return repo_zip_url(), target + "/", target


def download(url: str, dest: Path) -> None:
    candidates = [url]
    m = re.match(
        r"^https?://codeload\.github\.com/([^/]+)/([^/]+)/zip/refs/heads/([^/?]+)", url, re.I
    )
    if m:
        owner, repo, branch = m.groups()
        candidates.append(f"https://api.github.com/repos/{owner}/{repo}/zipball/{branch}")

    last: Exception | None = None
    for candidate in candidates:
        try:
            req = urllib.request.Request(candidate, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=60) as resp, open(dest, "wb") as f:
                shutil.copyfileobj(resp, f)
            if dest.stat().st_size == 0:
                raise InstallError(f"下载得到空文件：{candidate}")
            return
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                raise InstallError(
                    f"下载失败 HTTP 404：{candidate}（仓库或扩展目录不存在）"
                ) from exc
            last = exc
        except Exception as exc:
            last = exc
    raise InstallError(f"下载失败：{url} -> {last}")


def _safe_parts(name: str) -> list[str] | None:
    path = name.replace("\\", "/")
    parts = [p for p in path.split("/") if p not in ("", ".", "__MACOSX")]
    if not parts or any(p == ".." for p in parts):
        return None
    return parts


def extract(zip_path: Path, prefix: str, target: Path) -> list[str]:
    """仅解压 prefix 下的文件到 target，防目录穿越，返回相对路径列表。"""
    written: list[str] = []
    target = target.resolve()
    with zipfile.ZipFile(zip_path) as zf:
        candidates = []
        for info in zf.infolist():
            if info.is_dir():
                continue
            parts = _safe_parts(info.filename)
            if parts is None:
                continue
            rel = "/".join(parts)
            if prefix and not rel.startswith(prefix):
                continue
            sub = rel[len(prefix):] if prefix else rel
            if not sub:
                continue
            candidates.append((info, sub))
        if not candidates:
            tops = sorted({_safe_parts(i.filename)[0] for i in zf.infolist()
                           if not i.is_dir() and _safe_parts(i.filename)})
            hint = "，".join(tops[:12]) or "（空）"
            raise InstallError(f"zip 中找不到 {prefix or '根目录'}；顶层目录：{hint}")

        for info, sub in candidates:
            parts = _safe_parts(sub)
            if parts is None:
                continue
            out = target.joinpath(*parts).resolve()
            if out != target and target not in out.parents:
                raise InstallError(f"zip 条目越界：{info.filename}")
            out.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info) as src, open(out, "wb") as dst:
                shutil.copyfileobj(src, dst)
            written.append("/".join(parts))
    if not written:
        raise InstallError("zip 中没有可解压的文件")
    return written


def _resolve_prefix(archive: Path, prefix: str, name: str) -> str:
    """codeload 下载的 zip 外面会套一层 <repo>-<branch>/，把它算进前缀。"""
    with zipfile.ZipFile(archive) as zf:
        names = [i.filename.replace("\\", "/") for i in zf.infolist() if not i.is_dir()]
    if not names:
        return prefix
    tops = {n.split("/")[0] for n in names}
    wrapper = ""
    if len(tops) == 1 and all("/" in n for n in names):
        top = next(iter(tops))
        if re.search(r"-(?:main|master)$", top):
            wrapper = top + "/"

    if prefix:
        if any(n.startswith(wrapper + prefix) for n in names):
            return wrapper + prefix
        nested = [n for n in names
                  if n.startswith(wrapper) and n[len(wrapper):].startswith(prefix)]
        return wrapper + prefix if nested else prefix

    if any(n.startswith(wrapper + name + "/") for n in names):
        return wrapper + name + "/"
    return wrapper if wrapper else ""


def install(target: str, ext_dir: str | Path, from_url: bool = False,
            force: bool = False, fetch=download, name: str | None = None) -> tuple[Path, list[str]]:
    zip_url, prefix, inferred = plan_download(target, from_url)
    name = name or inferred
    if not valid_name(name):
        raise InstallError(f"非法扩展名：{name}")
    ext_dir = Path(ext_dir)
    dest = ext_dir / name
    if dest.exists() and not force:
        raise InstallError(f"扩展已存在：{dest}（加 --force 覆盖）")

    tmp = Path(tempfile.mkdtemp(prefix="powerfulmark_install_"))
    try:
        archive = tmp / "extension.zip"
        fetch(zip_url, archive)
        prefix = _resolve_prefix(archive, prefix, name)
        stage = tmp / "stage"
        stage.mkdir()
        files = extract(archive, prefix, stage)
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.exists():
            shutil.rmtree(dest)
        shutil.move(str(stage), str(dest))
        return dest, files
    except zipfile.BadZipFile as exc:
        raise InstallError(f"下载内容不是 zip：{exc}") from exc
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def uninstall(name: str, ext_dir: str | Path) -> Path:
    if not valid_name(name):
        raise InstallError(f"非法扩展名：{name}")
    ext_dir = Path(ext_dir).resolve()
    dest = (ext_dir / name).resolve()
    if dest == ext_dir or ext_dir not in dest.parents:
        raise InstallError("路径越界，拒绝删除")
    if not dest.exists():
        raise InstallError(f"扩展不存在：{name}")
    shutil.rmtree(dest)
    return dest

"""Docs snapshot: extraction from a GitHub tarball, navigation, and page lookup.

The folder tree is the navigation. A page's title comes from front matter
`title`, then its first `# ` heading, then its file name. Pages with a front
matter `order` come first, lowest first, and the rest are sorted by title.
Each snapshot is indexed for full-text search.

A `.oharaignore` at the root lists folders and files to leave out of the navigation and search, one
gitignore-style pattern per line. Their files are still served, so pages can embed them.
"""

import asyncio
import fnmatch
import functools
import io
import re
import shutil
import tarfile
from collections.abc import Iterator
from pathlib import Path

import yaml

from ohara import db

INDEX_NAMES = ("index.md", "README.md")
IGNORE_FILE = ".oharaignore"
REPOSITORIES = "repositories"  # synced code repository docs, owned by Ohara rather than the docs repository
lock = asyncio.Lock()  # one write to the snapshot at a time
FRONT_MATTER = re.compile(r"\A---\n(.*?)\n---\n?", re.S)
HEADING = re.compile(r"^#\s+(.+?)\s*#*\s*$", re.M)
CODE_BLOCK = re.compile(r"^(```|~~~).*?^\1[^\n]*$", re.M | re.S)
NOT_TEXT = re.compile(r"#|!\[|\||<|>|[-*+] |\d+\. ")  # what starts a heading, image, table, HTML, quote, or list
LINK = re.compile(r"!?\[([^\]]*)\]\([^)]*\)")
SUMMARY_LENGTH = 160  # characters


def parse(text: str) -> tuple[dict, str]:
    match = FRONT_MATTER.match(text)
    if not match:
        return {}, text
    try:
        meta = yaml.safe_load(match.group(1))
    except yaml.YAMLError:
        return {}, text
    if not isinstance(meta, dict):
        return {}, text
    return meta, text[match.end():]


def humanize(name: str) -> str:
    words = re.sub(r"[-_]+", " ", name).strip()
    return words[:1].upper() + words[1:]


def page_info(path: Path) -> tuple[dict, str, str]:
    meta, body = parse(path.read_text(errors="replace"))
    heading = HEADING.search(body)
    fallback = humanize(path.parent.name if path.name in INDEX_NAMES else path.stem)
    title = str(meta.get("title") or (heading.group(1) if heading else fallback))
    return meta, body, title


def summary(markdown: str) -> str:
    """A page's first paragraph as plain text, for search engines and link previews. Empty when it has none."""
    for block in CODE_BLOCK.sub("", markdown).split("\n\n"):
        block = block.strip()
        if not block or NOT_TEXT.match(block):
            continue
        text = " ".join(re.sub(r"[*`]", "", LINK.sub(r"\1", block)).split())
        if len(text) > SUMMARY_LENGTH:
            text = text[:SUMMARY_LENGTH].rsplit(" ", 1)[0].rstrip(".,;:") + "…"
        if text:
            return text
    return ""


def order_of(meta: dict) -> float | None:
    """A page's place in the menu, from its front matter `order`, when it is a number."""
    order = meta.get("order")
    return order if isinstance(order, int | float) and not isinstance(order, bool) else None


def sort_key(meta: dict, title: str) -> tuple[bool, float, str]:
    """Pages with an order first, lowest first, then the rest by title."""
    order = order_of(meta)
    return order is None, order or 0, title.lower()


def index_of(folder: Path) -> Path | None:
    for name in INDEX_NAMES:
        if (folder / name).is_file():
            return folder / name
    return None


def ignore_patterns(root: Path) -> list[str]:
    file = root / IGNORE_FILE
    lines = file.read_text(errors="replace").splitlines() if file.is_file() else []
    return [line.strip().strip("/") for line in lines if line.strip().strip("/") and not line.startswith("#")]


def ignored(rel: str, patterns: list[str]) -> bool:
    """Whether a path or one of its folders matches a pattern. A pattern without a slash matches a name at any depth."""
    parts = rel.split("/")
    prefixes = ["/".join(parts[:i]) for i in range(1, len(parts) + 1)]
    return any(
        any(fnmatch.fnmatch(name, pattern) for name in (prefixes if "/" in pattern else parts)) for pattern in patterns
    )


def build_nav(root: Path, folder: Path | None = None, patterns: list[str] | None = None) -> list[dict]:
    folder = folder or root
    patterns = ignore_patterns(root) if patterns is None else patterns
    nodes = []
    for entry in folder.iterdir():
        rel = entry.relative_to(root).as_posix()
        if entry.name.startswith(".") or ignored(rel, patterns):
            continue
        if entry.is_dir():
            children = build_nav(root, entry, patterns)
            index = index_of(entry)
            if not children and not index:
                continue
            meta, _, title = page_info(index) if index else ({}, "", humanize(entry.name))
            node = {"title": title, "path": rel if index else None, "folder": rel, "children": children}
            nodes.append((sort_key(meta, title), node))
        elif entry.suffix == ".md" and entry.name not in INDEX_NAMES:
            meta, _, title = page_info(entry)
            nodes.append((sort_key(meta, title), {"title": title, "path": rel[:-3], "children": []}))
    return [node for _, node in sorted(nodes, key=lambda pair: pair[0])]


def resolve_file(root: Path, rel: str) -> Path | None:
    root = root.resolve()
    path = (root / rel).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        return None
    if any(part.startswith(".") for part in path.relative_to(root).parts):
        return None
    return path


def read_page(root: Path, path: str) -> dict | None:
    path = path.strip("/")
    candidates = [f"{path}.md"] if path else []
    candidates += [f"{path}/{name}".lstrip("/") for name in INDEX_NAMES]
    for candidate in candidates:
        file = resolve_file(root, candidate)
        if file:
            meta, body, title = page_info(file)
            return {"title": title, "file": candidate, "markdown": body, "meta": meta}
    return None


def extract(tarball: bytes, root: Path) -> None:
    """Replace the snapshot at `root` with the regular files of a GitHub tarball, keeping its repositories/ folder."""
    staging = root.with_name(root.name + ".new")
    shutil.rmtree(staging, ignore_errors=True)
    staging.mkdir(parents=True)
    with tarfile.open(fileobj=io.BytesIO(tarball), mode="r:gz") as tar:
        for member in tar.getmembers():
            parts = Path(member.name).parts[1:]  # drop GitHub's "owner-repo-sha/" prefix
            if not member.isfile() or not parts or ".." in parts or parts[0] == REPOSITORIES:
                continue
            target = staging.joinpath(*parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(tar.extractfile(member).read())
    if (root / REPOSITORIES).is_dir():
        shutil.copytree(root / REPOSITORIES, staging / REPOSITORIES)
    swap(staging, root)


def swap(new: Path, target: Path) -> None:
    """Put the folder `new` in place of `target`. The old folder is hidden until it is removed, so a swap inside
    the snapshot never shows it in the menu or the search."""
    old = target.with_name(f".{target.name}.old")
    shutil.rmtree(old, ignore_errors=True)
    if target.exists():
        target.rename(old)
    new.rename(target)
    shutil.rmtree(old, ignore_errors=True)


def page_path(rel: Path) -> str:
    """The page path of a Markdown file: no extension, and a folder for its index page."""
    if rel.name in INDEX_NAMES:
        return rel.parent.as_posix().removeprefix(".")
    return rel.as_posix()[:-3]


def pages(root: Path) -> Iterator[tuple[str, str, dict]]:
    """Every page of the snapshot outside .oharaignore, as (page path, file relative to root, front matter)."""
    patterns = ignore_patterns(root)
    for file in sorted(root.rglob("*.md")) if root.exists() else []:
        rel = file.relative_to(root)
        if not any(part.startswith(".") for part in rel.parts) and not ignored(rel.as_posix(), patterns):
            yield page_path(rel), rel.as_posix(), page_info(file)[0]


def index(root: Path) -> None:
    """Replace the search index with the pages of the snapshot at `root`."""
    rows = []
    for path, file, _ in pages(root):
        _, body, title = page_info(root / file)
        rows.append((path, title, " ".join(HEADING.sub("", body, count=1).split())))
    db.replace_pages(rows)
    nav.cache_clear()


@functools.lru_cache(maxsize=1)
def nav(root: Path) -> list[dict]:
    """The navigation of the snapshot at `root`, kept until the next index."""
    return build_nav(root) if root.exists() else []


def search(query: str, limit: int, prefix: bool = False) -> list[dict]:
    """Pages containing every word of the query, best matches first. Titles weigh more than text.
    With `prefix`, the last word may be unfinished."""
    words = query.split()
    if not words:
        return []
    return [{"path": path, "title": title, "snippet": snippet} for path, title, snippet in db.search_pages(words, limit, prefix)]

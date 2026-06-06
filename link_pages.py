#!/usr/bin/env python3
"""Rewrite ShiftCare navigation links to local HTML files."""

from __future__ import annotations

import glob
import os
import re
from pathlib import Path
from urllib.parse import unquote, urlparse

ROOT = Path(__file__).resolve().parent
SKIP_DIRS = {"index_files", "wp-json"}

# Website paths that differ from saved filenames.
EXTRA_URL_ALIASES: dict[str, str] = {
    "/invoicing-software/ndis-payment-requests": "ndis-payment-requests.htm",
}


def is_page_file(path: Path) -> bool:
    rel = path.relative_to(ROOT).as_posix()
    return not any(part in SKIP_DIRS for part in rel.split("/"))


def collect_page_files() -> list[Path]:
    files: list[Path] = []
    for pattern in ("**/*.htm", "**/*.html"):
        for raw in glob.glob(str(ROOT / pattern), recursive=True):
            path = Path(raw)
            if is_page_file(path):
                files.append(path)
    return sorted(set(files))


def normalize_url_path(path: str) -> str:
    path = unquote(path.strip())
    if not path or path == "/":
        return "/"
    return "/" + path.strip("/").rstrip("/")


def read_head(path: Path, size: int = 120_000) -> str:
    with path.open(encoding="utf-8", errors="ignore") as handle:
        return handle.read(size)


def url_paths_for_file(path: Path) -> set[str]:
    rel = path.relative_to(ROOT).as_posix()
    paths: set[str] = set()

    if rel in {"index.html", "shiftcare_default.html"}:
        paths.add("/")
    else:
        if rel.endswith(".htm"):
            paths.add(normalize_url_path(rel[:-4]))
        paths.add(normalize_url_path(rel.replace(".html", "")))

    head = read_head(path)
    canonical = re.search(
        r'rel=["\']canonical["\']\s+href=["\'](?:https://shiftcare\.com)?/?([^"\']*)["\']',
        head,
        re.I,
    )
    if canonical:
        paths.add(normalize_url_path(canonical.group(1)))

    return paths


def build_url_map(files: list[Path]) -> dict[str, Path]:
    url_map: dict[str, Path] = {}
    for path in files:
        for url_path in url_paths_for_file(path):
            url_map.setdefault(url_path, path)
    for url_path, rel_file in EXTRA_URL_ALIASES.items():
        target = ROOT / rel_file
        if target.exists():
            url_map.setdefault(normalize_url_path(url_path), target)
    return url_map


def relative_href(from_file: Path, to_file: Path) -> str:
    return os.path.relpath(to_file, from_file.parent).replace("\\", "/")


def local_href(from_file: Path, raw_href: str, url_map: dict[str, Path]) -> str | None:
    if raw_href.startswith(("http://", "https://", "mailto:", "tel:", "javascript:")):
        parsed = urlparse(raw_href)
        if parsed.netloc not in {"", "shiftcare.com", "www.shiftcare.com"}:
            return None
        path = normalize_url_path(parsed.path)
        fragment = parsed.fragment
    elif raw_href.startswith("/"):
        fragment = ""
        if "#" in raw_href:
            path_part, fragment = raw_href.split("#", 1)
        else:
            path_part = raw_href
        path = normalize_url_path(path_part)
    else:
        return None

    target = url_map.get(path)
    if not target:
        return None

    local = relative_href(from_file, target)
    if fragment:
        local += f"#{fragment}"
    return local


def rewrite_anchor_hrefs(content: str, from_file: Path, url_map: dict[str, Path]) -> tuple[str, int]:
    pattern = re.compile(
        r'(<a\b[^>]*?\bhref=["\'])([^"\']+)(["\'])',
        re.I,
    )
    replacements = 0

    def _replace(match: re.Match[str]) -> str:
        nonlocal replacements
        prefix, href, suffix = match.group(1), match.group(2), match.group(3)
        local = local_href(from_file, href, url_map)
        if not local or local == href:
            return match.group(0)
        replacements += 1
        return f"{prefix}{local}{suffix}"

    return pattern.sub(_replace, content), replacements


def rewrite_file(path: Path, url_map: dict[str, Path]) -> int:
    content = path.read_text(encoding="utf-8", errors="ignore")
    updated, replacements = rewrite_anchor_hrefs(content, path, url_map)
    if replacements:
        path.write_text(updated, encoding="utf-8")
    return replacements


def main() -> None:
    files = collect_page_files()
    url_map = build_url_map(files)
    total = 0
    print(f"Found {len(files)} pages, mapped {len(url_map)} URL paths.")
    for path in files:
        count = rewrite_file(path, url_map)
        if count:
            print(f"  {path.relative_to(ROOT)}: {count} links updated")
            total += count
    print(f"Done. Updated {total} links total.")


if __name__ == "__main__":
    main()

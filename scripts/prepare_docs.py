#!/usr/bin/env python3
"""Stage repository markdown into docs_site/ and emit mkdocs.build.yml with full nav.

Original repository files are never modified or moved.
"""
from __future__ import annotations

import os
import re
import shutil
from pathlib import Path
from urllib.parse import quote

REPO_ROOT = Path(__file__).resolve().parent.parent
DOCS_DIR = REPO_ROOT / "docs_site"
BASE_CONFIG = REPO_ROOT / "mkdocs.yml"
BUILD_CONFIG = REPO_ROOT / "mkdocs.build.yml"
ASSETS_SRC = REPO_ROOT / "docs_assets"
SITE_URL = "https://balasubramanian-pg.github.io/SQL-Interview-Prep/"

CONTENT_SECTIONS = [
    "Fundamentals",
    "Must Try",
    "Pattern Recognition",
    "Interview Prep",
    "Cheat Sheet",
    "SQL Manifesto",
]

README_NAMES = {"readme.md"}


def natural_key(text: str):
    return [int(tok) if tok.isdigit() else tok.lower() for tok in re.split(r"(\d+)", text)]


def clean_title(name: str) -> str:
    stem = name[:-3] if name.lower().endswith(".md") else name
    # Drop list prefixes like "12. " or "11 - " (order still follows the filename)
    stem = re.sub(r"^\s*\d+(\.\s+|\s+-\s+)", "", stem).strip()
    return "Overview" if stem.lower() == "readme" else stem


def is_readme(filename: str) -> bool:
    return filename.lower() in README_NAMES


def url_encode_rel(rel: str) -> str:
    return "/".join(quote(seg, safe="") for seg in rel.split("/"))


def yaml_escape(text: str) -> str:
    escaped = text.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def copy_content_tree() -> None:
    if DOCS_DIR.exists():
        shutil.rmtree(DOCS_DIR)
    DOCS_DIR.mkdir(parents=True, exist_ok=True)

    # Copy root README.md as index.md
    root_readme = REPO_ROOT / "README.md"
    if root_readme.exists():
        shutil.copy2(root_readme, DOCS_DIR / "index.md")

    # Copy llms.txt to site root
    llms_txt = REPO_ROOT / "llms.txt"
    if llms_txt.exists():
        shutil.copy2(llms_txt, DOCS_DIR / "llms.txt")

    # Write robots.txt for search engines & LLM crawlers
    robots = (
        "User-agent: *\n"
        "Allow: /\n"
        f"Sitemap: {SITE_URL}sitemap.xml\n"
    )
    (DOCS_DIR / "robots.txt").write_text(robots, encoding="utf-8")

    # Copy custom CSS / assets
    if ASSETS_SRC.exists():
        shutil.copytree(ASSETS_SRC, DOCS_DIR / "assets", dirs_exist_ok=True)

    # Copy every content section as-is
    for section in CONTENT_SECTIONS:
        src = REPO_ROOT / section
        dst = DOCS_DIR / section
        if src.exists():
            shutil.copytree(src, dst)


def ensure_folder_indexes() -> None:
    """Ensure every directory under CONTENT_SECTIONS has an index.md for clean folder URLs."""
    for section in CONTENT_SECTIONS:
        sec_path = DOCS_DIR / section
        if not sec_path.exists():
            continue
        for root, dirs, files in os.walk(sec_path):
            root_path = Path(root)
            dirs.sort(key=natural_key)
            files.sort(key=natural_key)

            index_file = root_path / "index.md"
            if index_file.exists():
                continue

            # If a Readme.md / ReadMe.md / README.md exists, move it to index.md
            # (prevents duplicate HTML pages in sitemap.xml and speeds up builds)
            readme_matches = [f for f in files if is_readme(f)]
            if readme_matches:
                (root_path / readme_matches[0]).rename(index_file)
                for extra in readme_matches[1:]:
                    (root_path / extra).unlink()
                continue

            # Otherwise generate a lightweight directory index page
            title = root_path.name
            lines = [f"# {title}", ""]
            lines.append("Browse the guides in this section:")
            lines.append("")
            for d in dirs:
                lines.append(f"- [{d}](./{quote(d, safe='')}/)")
            for f in files:
                if f.lower().endswith(".md") and f != "index.md":
                    lines.append(f"- [{clean_title(f)}](./{quote(f, safe='')})")
            lines.append("")
            index_file.write_text("\n".join(lines), encoding="utf-8")


def normalize_staged_links() -> None:
    """Rewrite links ending in Readme.md (any case) to index.md inside docs_site/ only."""
    pattern = re.compile(r"(\]\([^)#]*?)(?i:readme\.md)(#[^)]*)?(\))")
    for md in DOCS_DIR.rglob("*.md"):
        text = md.read_text(encoding="utf-8")
        new_text = pattern.sub(lambda m: f"{m.group(1)}index.md{m.group(2) or ''}{m.group(3)}", text)
        if new_text != text:
            md.write_text(new_text, encoding="utf-8")


def build_nav_node(dir_path: Path):
    """Build MkDocs nav list recursively for a directory."""
    entries = []
    children_dirs = sorted(
        [p for p in dir_path.iterdir() if p.is_dir()],
        key=lambda p: natural_key(p.name),
    )
    children_files = sorted(
        [p for p in dir_path.iterdir() if p.is_file() and p.suffix.lower() == ".md"],
        key=lambda p: natural_key(p.name),
    )

    rel_index = dir_path / "index.md"
    non_index_files = [
        p for p in children_files
        if p.name != "index.md" and not is_readme(p.name)
    ]

    # Single-file folder (e.g., problem folder with only Readme.md / index.md)
    if not children_dirs and not non_index_files and rel_index.exists():
        return str(rel_index.relative_to(DOCS_DIR)).replace(os.sep, "/")

    # Include folder index first so navigation.indexes makes the header clickable
    if rel_index.exists():
        entries.append(str(rel_index.relative_to(DOCS_DIR)).replace(os.sep, "/"))

    for f in non_index_files:
        rel_f = str(f.relative_to(DOCS_DIR)).replace(os.sep, "/")
        entries.append({clean_title(f.name): rel_f})

    for d in children_dirs:
        sub = build_nav_node(d)
        if sub:
            entries.append({d.name: sub})

    return entries


def format_yaml_nav(items, indent: int = 2) -> list[str]:
    pad = " " * indent
    out: list[str] = []
    for item in items:
        if isinstance(item, str):
            out.append(f"{pad}- {yaml_escape(item)}")
        elif isinstance(item, dict):
            for k, v in item.items():
                if isinstance(v, str):
                    out.append(f"{pad}- {yaml_escape(k)}: {yaml_escape(v)}")
                elif isinstance(v, list):
                    out.append(f"{pad}- {yaml_escape(k)}:")
                    out.extend(format_yaml_nav(v, indent + 2))
    return out


def generate_build_config() -> None:
    base_text = BASE_CONFIG.read_text(encoding="utf-8").rstrip()

    nav_items = [{"Home": "index.md"}]
    for section in CONTENT_SECTIONS:
        sec_path = DOCS_DIR / section
        if sec_path.exists():
            nav_items.append({section: build_nav_node(sec_path)})

    nav_lines = ["", "nav:"] + format_yaml_nav(nav_items, indent=2) + [""]
    BUILD_CONFIG.write_text(base_text + "\n" + "\n".join(nav_lines), encoding="utf-8")


def main() -> None:
    copy_content_tree()
    ensure_folder_indexes()
    normalize_staged_links()
    generate_build_config()
    md_count = sum(1 for _ in DOCS_DIR.rglob("*.md"))
    print(f"Prepared {DOCS_DIR} with {md_count} markdown files and wrote {BUILD_CONFIG}")


if __name__ == "__main__":
    main()

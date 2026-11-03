"""Validate active documentation links while preserving historical sources."""

from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
LINK_PATTERN = re.compile(r"!?\[[^\]]+\]\((?P<target><[^>]+>|[^)\n]+)\)")
HEADING_PATTERN = re.compile(r"^#{1,6}\s+(.+?)\s*$")
REQUIRED_FILES = (
    "README.md",
    "AGENTS.md",
    "docs/README.md",
    "docs/ARCHITECTURE.md",
    "docs/DATA_ARCHITECTURE.md",
    "docs/CODING_STANDARDS.md",
    "docs/OPERATIONS.md",
    "docs/REFACTOR_PLAN.md",
)


def _visible_source_text(path: Path, root: Path, content: str) -> str:
    """Return navigational Markdown, omitting archived original bodies."""
    docs = root / "docs"
    archive_dir = docs / "archive"
    if path.is_relative_to(archive_dir) and path.name != "README.md":
        return ""
    return content


def _headings(path: Path) -> set[str]:
    """Approximate GitHub's Unicode-preserving heading anchors."""
    identifiers: set[str] = set()
    repeated: dict[str, int] = {}
    fenced = False
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.lstrip().startswith((chr(96) * 3, "~~~")):
            fenced = not fenced
            continue
        if fenced:
            continue
        match = HEADING_PATTERN.match(line)
        if match is None:
            continue
        heading = re.sub(r"<[^>]*>", "", match.group(1))
        heading = re.sub(r"[*_~]", "", heading).replace(chr(96), "").lower()
        slug = re.sub(r"[^\w -]", "", heading).strip()
        slug = slug.replace(" ", "-")
        suffix = repeated.get(slug, 0)
        repeated[slug] = suffix + 1
        identifiers.add(f"{slug}-{suffix}" if suffix else slug)
    return identifiers


def find_documentation_issues(root: Path = ROOT) -> list[str]:
    """Report missing current links, headings and archive source boundaries."""
    root = root.resolve()
    docs = root / "docs"
    issues: list[str] = []
    for name in REQUIRED_FILES:
        if not (root / name).is_file():
            issues.append(f"missing current document: {name}")

    files = sorted((*root.glob("*.md"), *docs.rglob("*.md")))
    heading_cache: dict[Path, set[str]] = {}
    for source in files:
        content = _visible_source_text(
            source, root, source.read_text(encoding="utf-8")
        )
        fenced = False
        for line_no, line in enumerate(content.splitlines(), start=1):
            if line.lstrip().startswith((chr(96) * 3, "~~~")):
                fenced = not fenced
                continue
            if fenced:
                continue
            for match in LINK_PATTERN.finditer(line):
                raw = match.group("target").strip()
                if raw.startswith("<"):
                    url = raw[1:].split(">", 1)[0]
                else:
                    url = raw.split(maxsplit=1)[0]
                if url.lower().startswith(
                    ("https:", "http:", "mailto:", "tel:", "data:")
                ):
                    continue
                destination, _, fragment = url.partition("#")
                destination = unquote(destination.split("?", 1)[0])
                target = (
                    source
                    if not destination
                    else (source.parent / destination).resolve()
                )
                location = f"{source.relative_to(root)}:{line_no}"
                if not target.is_relative_to(root):
                    issues.append(
                        f"{location}: link escapes repository: {url}"
                    )
                elif not target.exists():
                    issues.append(f"{location}: missing link target: {url}")
                elif fragment and target.suffix.lower() == ".md":
                    if target not in heading_cache:
                        heading_cache[target] = _headings(target)
                    headings = heading_cache[target]
                    if unquote(fragment) not in headings:
                        issues.append(f"{location}: missing heading: {url}")
    return issues


def main() -> int:
    """Return a nonzero exit on invalid active links or source boundaries."""
    issues = find_documentation_issues()
    for issue in issues:
        print(f"documentation error: {issue}")
    if issues:
        return 1
    print("documentation check passed: current links and archive boundaries")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

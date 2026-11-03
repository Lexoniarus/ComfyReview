"""Regression tests for the current repository documentation and its links."""

from __future__ import annotations

from pathlib import Path

from scripts.check_documentation import (
    REQUIRED_FILES,
    find_documentation_issues,
)


def _write(root: Path, filename: str, content: str) -> Path:
    """Write a fixture document under a temporary repository."""
    path = root / filename
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def _minimal_repo(root: Path) -> Path:
    """Build only the documents required by the validator."""
    for filename in REQUIRED_FILES:
        _write(root, filename, "# Example\n")
    return root / "docs"


def test_current_documentation_links() -> None:
    """Keep the current documentation tree navigable at this commit."""
    assert find_documentation_issues() == []


def test_active_broken_link_is_reported(tmp_path: Path) -> None:
    """Current documents must not link to nonexistent files."""
    _minimal_repo(tmp_path)
    _write(tmp_path, "docs/README.md", "[Missing](does-not-exist.md)\n")
    assert any(
        "missing link target" in issue
        for issue in find_documentation_issues(tmp_path)
    )


def test_unicode_heading_and_invalid_heading(tmp_path: Path) -> None:
    """Resolve Unicode GitHub-style anchor fragments on current pages."""
    _minimal_repo(tmp_path)
    _write(tmp_path, "docs/other.md", "# Fehlende Vorgängerquellen\n")
    _write(
        tmp_path,
        "docs/README.md",
        "[Correct](other.md#fehlende-vorgängerquellen)\n",
    )
    assert find_documentation_issues(tmp_path) == []
    _write(
        tmp_path,
        "docs/README.md",
        "[Wrong](other.md#fehlende-anderer-quellen)\n",
    )
    assert any(
        "missing heading" in issue
        for issue in find_documentation_issues(tmp_path)
    )


def test_active_link_must_not_escape_repository(tmp_path: Path) -> None:
    """A relative reference must stay inside the checked repository."""
    _minimal_repo(tmp_path)
    _write(tmp_path, "docs/README.md", "[Escape](../../outside.md)\n")
    assert any(
        "link escapes repository" in issue
        for issue in find_documentation_issues(tmp_path)
    )


def test_nested_documentation_links_are_checked(tmp_path: Path) -> None:
    """Nested documents have the same link contract as top-level documents."""
    _minimal_repo(tmp_path)
    _write(tmp_path, "docs/nested/guide.md", "[Missing](missing.md)\n")
    assert any(
        "missing link target" in issue
        for issue in find_documentation_issues(tmp_path)
    )


def test_same_page_heading_links_are_checked(tmp_path: Path) -> None:
    """Local fragments must resolve against the current Markdown file."""
    _minimal_repo(tmp_path)
    _write(
        tmp_path,
        "docs/README.md",
        "# Beispielüberschrift\n\n[Correct](#beispielüberschrift)\n",
    )
    assert find_documentation_issues(tmp_path) == []

    _write(
        tmp_path,
        "docs/README.md",
        "# Beispielüberschrift\n\n[Wrong](#nicht-vorhanden)\n",
    )
    assert any(
        "missing heading: #nicht-vorhanden" in issue
        for issue in find_documentation_issues(tmp_path)
    )

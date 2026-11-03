"""Regression tests for active Markdown and immutable historical references."""

from __future__ import annotations

import hashlib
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


def test_current_documentation_links_and_source_boundaries() -> None:
    """Keep the live documentation tree navigable at this commit."""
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


def test_archived_original_body_links_are_not_current(tmp_path: Path) -> None:
    """Archived reports can quote links removed from current code."""
    _minimal_repo(tmp_path)
    _write(
        tmp_path,
        "docs/archive/obsolete.md",
        "[Old source](../../previous-system/does-not-exist.md)\n",
    )
    assert find_documentation_issues(tmp_path) == []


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


# Git blob OIDs at 76d71f9 (prior to the documentation reorganization).
# These verify historical provenance, not modern implementation authority.

ARCHIVED_ORIGINAL_GIT_BLOBS = {
    "docs/archive/project-status-log-2026-10-09.md": (
        "## Überlieferte detaillierte Statusfassung\n\n",
        "bc57369a15c7ed8de69c60eb5abe81ecd5dbef24",
    ),
    "docs/archive/refactor-slice-history-2026-10-09.md": (
        "## Vollständiger alter Refactor-Slice-Verlauf\n\n",
        "c74342ae7a00551d64e657962f9b5e6ad5b21f47",
    ),
    "docs/archive/root-readme-full-2026-10-09.md": (
        "## Originale ausführliche README-Fassung\n\n",
        "48b6cc8787f77029edbdbb7a5dca34368142f9fb",
    ),
}


def _git_blob_oid(body: bytes) -> str:
    """Compute the original Git SHA-1 object ID; not a security hash."""
    return hashlib.sha1(
        f"blob {len(body)}\0".encode("ascii") + body,
        usedforsecurity=False,
    ).hexdigest()


def test_archived_historical_originals_preserve_reference_blobs() -> None:
    """A new archive preface must not rewrite the earlier recorded facts."""
    root = Path(__file__).resolve().parents[1]
    for path, (marker, expected_oid) in ARCHIVED_ORIGINAL_GIT_BLOBS.items():
        data = (root / path).read_bytes()
        _, separator, original_body = data.partition(marker.encode("utf-8"))
        assert separator, path
        assert _git_blob_oid(original_body) == expected_oid, path

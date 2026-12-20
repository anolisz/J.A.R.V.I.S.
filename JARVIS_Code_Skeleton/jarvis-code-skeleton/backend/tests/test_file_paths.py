import os

import pytest

from app.tools.file_tools import resolve_under_root


def test_child_path_allowed(tmp_path):
    root = tmp_path.resolve()
    assert resolve_under_root(root, "sub/file.txt") == (tmp_path / "sub/file.txt").resolve()


def test_root_itself_allowed(tmp_path):
    root = tmp_path.resolve()
    assert resolve_under_root(root, ".") == root


def test_parent_traversal_rejected(tmp_path):
    with pytest.raises(PermissionError):
        resolve_under_root(tmp_path.resolve(), "../outside.txt")


def test_nested_traversal_that_returns_inside_is_allowed(tmp_path):
    root = tmp_path.resolve()
    assert resolve_under_root(root, "a/../b.txt") == (root / "b.txt")


def test_absolute_path_outside_root_rejected(tmp_path):
    root = (tmp_path / "root").resolve()
    root.mkdir()
    outside = str((tmp_path / "other.txt").resolve())
    with pytest.raises(PermissionError):
        resolve_under_root(root, outside)


def test_sibling_with_common_prefix_rejected(tmp_path):
    root = (tmp_path / "docs").resolve()
    (tmp_path / "docs-secret").mkdir()
    with pytest.raises(PermissionError):
        resolve_under_root(root, "../docs-secret/x.txt")


def test_symlink_escaping_root_rejected(tmp_path):
    root = (tmp_path / "root").resolve()
    root.mkdir()
    secret = tmp_path / "secret.txt"
    secret.write_text("x")
    try:
        os.symlink(secret, root / "link")
    except (OSError, NotImplementedError):
        pytest.skip("symlinks unavailable (on Windows enable Developer Mode or run elevated)")
    with pytest.raises(PermissionError):
        resolve_under_root(root, "link")


def test_null_byte_fails_closed(tmp_path):
    # Today this raises ValueError rather than PermissionError. Either way nothing is returned.
    with pytest.raises((PermissionError, ValueError)):
        resolve_under_root(tmp_path.resolve(), "a\x00b")

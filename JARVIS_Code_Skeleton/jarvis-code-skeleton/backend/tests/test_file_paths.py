import pytest
from app.tools.file_tools import resolve_under_root

def test_child_path_allowed(tmp_path):
    assert resolve_under_root(tmp_path.resolve(), "sub/file.txt") == (tmp_path/"sub/file.txt").resolve()

def test_parent_traversal_rejected(tmp_path):
    with pytest.raises(PermissionError):
        resolve_under_root(tmp_path.resolve(), "../outside.txt")

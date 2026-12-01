"""Phase 10: similar ordering, random selection, export copy."""
import sys
from pathlib import Path

import pytest

from conftest import file_md5

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engine import duplicates, gallery  # noqa: E402


def test_similar_ranks_scaled_copy_first(lib_root):
    duplicates.scan(lib_root)
    out = gallery.similar("w0001", root=lib_root)
    assert out["items"]
    first = out["items"][0]
    assert first["id"] in ("w0002", "w0003", "w0004")
    assert first["similarity"] >= 80
    assert out["items"][0]["distance"] <= out["items"][-1]["distance"]
    with pytest.raises(LookupError):
        gallery.similar("nope", root=lib_root)


def test_random_is_bounded_and_filtered(lib_root):
    out = gallery.random_pick(1000, root=lib_root)
    assert 1 <= len(out["items"]) <= 100
    assert len({i["id"] for i in out["items"]}) == len(out["items"])
    only = gallery.random_pick(50, {"resolution": "Full-HD"}, root=lib_root)
    assert all(i["resolution"] == "Full-HD" for i in only["items"])


def test_export_copies_without_touching_original(lib_root, tmp_path):
    src = lib_root / "Wallpapers/Desktop-Landscape/Full-HD/alpha.jpg"
    before = file_md5(src)
    out = gallery.export_original("w0001", str(tmp_path), root=lib_root)
    dest = Path(out["path"])
    assert dest.exists() and dest.parent == tmp_path
    assert file_md5(dest) == before
    assert file_md5(src) == before
    again = gallery.export_original("w0001", str(tmp_path), root=lib_root)
    assert again["path"] != str(dest)          # never overwrites

"""Phase 5: exact / resized / recompressed duplicate detection and recorded decisions."""
import sys
from pathlib import Path

import pytest

from conftest import file_md5

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engine import duplicates  # noqa: E402


def test_scan_finds_exact_resized_and_recompressed(lib_root):
    before = {p: file_md5(p) for p in (lib_root / "Wallpapers").rglob("*.jpg")}

    out = duplicates.scan(lib_root)
    assert out["hashed"] == 8
    assert out["exact"] >= 1                 # alpha.jpg vs alpha-copy.jpg
    assert out["resized"] >= 1               # alpha.jpg vs alpha-small.jpg
    assert out["recompressed"] >= 1          # alpha.jpg vs alpha-recomp.jpg
    assert out["undecided"] == out["pairs"]

    exact = duplicates.pairs({"kind": "exact"}, root=lib_root)
    assert exact["total"] >= 1
    assert exact["items"][0]["similarity"] == 100.0
    assert exact["items"][0]["decision"] is None

    near = duplicates.pairs({"kind": "resized"}, root=lib_root)
    assert all(i["similarity"] >= 70 for i in near["items"])

    # nothing is deleted by scanning
    after = {p: file_md5(p) for p in (lib_root / "Wallpapers").rglob("*.jpg")}
    assert before == after


def test_decisions_are_recorded_and_persist(lib_root):
    duplicates.scan(lib_root)
    pair = duplicates.pairs({"kind": "exact"}, root=lib_root)["items"][0]
    duplicates.decide(pair["id"], "duplicate", "a", root=lib_root)
    other = duplicates.pairs({"decision": "undecided"}, root=lib_root)["items"][0]
    duplicates.decide(other["id"], "keep_both", root=lib_root)

    out = duplicates.status(lib_root)
    assert out["decided"] == 2 and out["undecided"] == out["pairs"] - 2
    dup = duplicates.pairs({"decision": "duplicate"}, root=lib_root)["items"][0]
    assert dup["keeper"] == "a" and dup["decided_at"]

    # decisions survive a re-scan
    duplicates.scan(lib_root)
    assert duplicates.status(lib_root)["decided"] == 2


def test_invalid_decisions_rejected(lib_root):
    duplicates.scan(lib_root)
    pid = duplicates.pairs({}, root=lib_root)["items"][0]["id"]
    with pytest.raises(ValueError):
        duplicates.decide(pid, "delete", root=lib_root)
    with pytest.raises(ValueError):
        duplicates.decide(pid, "duplicate", None, root=lib_root)
    with pytest.raises(LookupError):
        duplicates.decide(999999, "keep_both", root=lib_root)


def test_hash_helpers_are_deterministic():
    from PIL import Image
    a = Image.effect_noise((64, 64), 50).convert("L")
    b = a.copy()
    assert duplicates.phash(a) == duplicates.phash(b)
    assert duplicates.dhash(a) == duplicates.dhash(b)
    assert duplicates.ahash(a) == duplicates.ahash(b)
    assert duplicates.hamming(duplicates.phash(a), duplicates.phash(b)) == 0
    assert 0 <= duplicates.hamming("0" * 16, "f" * 16) <= 64

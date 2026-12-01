"""Phase 7: profiles, real-dimension suitability, multi-monitor preview."""
import sys
from pathlib import Path

import pytest

from conftest import file_md5

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engine import devices  # noqa: E402


def test_defaults_and_custom_profiles(lib_root):
    out = devices.profiles(root=lib_root)["profiles"]
    names = {p["name"] for p in out}
    assert {"4K Desktop", "Ultrawide 21:9", "Dual 1440p"} <= names

    p = devices.create("Triple 1080p", [
        {"w": 1920, "h": 1080, "x": 0, "y": 0},
        {"w": 1920, "h": 1080, "x": 1920, "y": 0},
        {"w": 1920, "h": 1080, "x": 3840, "y": 0},
    ], root=lib_root)
    assert p["id"] > 0
    prof = next(x for x in devices.profiles(root=lib_root)["profiles"] if x["id"] == p["id"])
    assert prof["width"] == 5760 and prof["height"] == 1080
    with pytest.raises(ValueError):
        devices.create("Triple 1080p", [{"w": 1920, "h": 1080}], root=lib_root)
    with pytest.raises(ValueError):
        devices.create("Bad", [{"w": 10, "h": 10}], root=lib_root)

    devices.update(p["id"], "Triple renamed", None, root=lib_root)
    assert any(x["name"] == "Triple renamed" for x in devices.profiles(root=lib_root)["profiles"])
    devices.delete(p["id"], root=lib_root)
    assert not any(x["id"] == p["id"] for x in devices.profiles(root=lib_root)["profiles"])


def test_suitability_uses_actual_dimensions(lib_root):
    prof = next(p for p in devices.profiles(root=lib_root)["profiles"]
                if p["name"] == "4K Desktop")
    out = devices.suitability(prof["id"], limit=50, root=lib_root)
    assert out["profile"]["width"] == 3840 and out["profile"]["height"] == 2160
    assert out["items"]
    for item in out["items"]:
        assert item["aspect"] == round(item["w"] / item["h"], 3)
        assert 0 <= item["score"] <= 100
    # 2560×1440 is not 4K-compatible; a 3840×2160 item would be
    assert all(i["compatible"] == 0 for i in out["items"] if i["w"] < 3840)
    with pytest.raises(LookupError):
        devices.suitability(99999, root=lib_root)


def test_multimonitor_preview_is_generated_without_touching_original(lib_root):
    prof = next(p for p in devices.profiles(root=lib_root)["profiles"]
                if p["name"] == "Dual 1440p")
    src = lib_root / "Wallpapers/Desktop-Landscape/Full-HD/alpha.jpg"
    before = file_md5(src)
    out = devices.preview(prof["id"], "w0001", root=lib_root)
    p = lib_root / out["path"]
    assert p.exists() and p.stat().st_size > 0
    assert out["width"] == 1600                       # 5120 wide layout scaled to 1600
    assert out["height"] == 450                       # 1440 / 5120 * 1600
    assert file_md5(src) == before
    with pytest.raises(LookupError):
        devices.preview(99999, "w0001", root=lib_root)

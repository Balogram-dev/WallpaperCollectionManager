from pathlib import Path

from engine import paths


def test_locate_env_root(monkeypatch, tmp_path):
    monkeypatch.setenv("WALLPAPER_ROOT", str(tmp_path))
    loc = paths.locate()
    assert loc["root"] == tmp_path.resolve()
    assert loc["db"] == tmp_path.resolve() / "data" / "app.db"


def test_locate_explicit_beats_env(monkeypatch, tmp_path):
    other = tmp_path / "other"
    other.mkdir()
    monkeypatch.setenv("WALLPAPER_ROOT", str(tmp_path))
    assert paths.locate(other)["root"] == other.resolve()

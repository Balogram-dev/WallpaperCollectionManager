"""Phase 12: overview, report rows, CSV/JSON export."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engine import reports  # noqa: E402


def test_overview_totals(lib_root):
    ov = reports.overview(root=lib_root)
    assert ov["library"]["total"] == 8
    assert ov["library"]["bytes"] > 0
    assert ov["library"]["tiers"]
    assert ov["categories"]["Nature"] == 8
    assert isinstance(ov["inbox_pending"], int)


def test_every_report_has_rows(lib_root):
    for kind in reports.REPORTS:
        rows = reports.rows_for(kind, root=lib_root)
        assert isinstance(rows, list)
    assert len(reports.rows_for("library", root=lib_root)) == 8
    with pytest.raises(ValueError):
        reports.rows_for("nope", root=lib_root)


def test_export_csv_and_json(lib_root):
    csv_out = reports.export("library", "csv", root=lib_root)
    p = Path(csv_out["path"])
    assert p.exists() and csv_out["rows"] == 8
    assert p.read_text(encoding="utf-8-sig").count("\n") >= 8

    js = reports.export("categories", "json", root=lib_root)
    data = json.loads(Path(js["path"]).read_text(encoding="utf-8"))
    assert data and data[0]["category"] == "Nature"
    assert any(e["name"].endswith(".json") for e in reports.exports_list(root=lib_root)["exports"])
    with pytest.raises(ValueError):
        reports.export("library", "xml", root=lib_root)

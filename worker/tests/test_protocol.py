"""Worker protocol test: spawn server.py as a subprocess, exercise happy path + errors."""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PY = ROOT / ".venv" / "Scripts" / "python.exe"


def run(requests: list[dict]) -> list[dict]:
    proc = subprocess.run(
        [str(PY), str(ROOT / "worker" / "server.py")],
        input="".join(json.dumps(r) + "\n" for r in requests).encode("utf-8"),
        capture_output=True, timeout=120)
    out = [json.loads(l) for l in proc.stdout.decode("utf-8").splitlines() if l.strip()]
    assert proc.returncode == 0, proc.stderr.decode("utf-8", "replace")
    return out


def test_ping_version_and_error_paths():
    res = run([
        {"id": 1, "method": "ping"},
        {"id": 2, "method": "version"},
        {"id": 3, "method": "no_such_method"},
        {"id": 4, "method": "shutdown"},
        {"id": 5, "method": "ping"},  # after shutdown the loop exits; nothing answers
    ])
    assert [r["id"] for r in res] == [1, 2, 3, 4]
    assert res[0]["ok"] and res[0]["result"]["pong"] is True
    assert res[1]["result"]["version"].startswith("0.") and "Phase" in res[1]["result"]["version"]
    assert not res[2]["ok"] and res[2]["error"]["code"] == "NOT_FOUND"
    assert res[3]["ok"]

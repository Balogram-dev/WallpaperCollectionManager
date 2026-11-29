"""Wallpaper Collection Manager — Python processing worker.

Speaks newline-delimited JSON on stdio:
  request : {"id": <int>, "method": "...", "params": {...}}
  response: {"id": <int>, "ok": true, "result": {...}}
          | {"id": <int>, "ok": false, "error": {"code": "...", "message": "..."}}

The Tauri shell owns this process: spawn, request/response with id matching,
and shutdown. All engine calls are pure functions over data/app.db and the
library files; the worker never writes inside Wallpapers/.
"""
import json
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from engine import migrate, queries                     # noqa: E402
from engine.paths import locate                         # noqa: E402
from engine.settings import get_settings, set_settings  # noqa: E402

VERSION = "0.1.0 (Phase 1-2)"
log = logging.getLogger("worker")


def _setup_logging():
    p = locate()["worker_log"]
    p.parent.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(filename=p, level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s")


def dispatch(method: str, params: dict) -> dict:
    if method == "ping":
        return {"pong": True}
    if method == "shutdown":
        return {"bye": True}
    if method == "version":
        return {"version": VERSION, "python": sys.version.split()[0]}
    if method == "settings_get":
        return get_settings()
    if method == "settings_set":
        return set_settings(params)
    if method == "migrate_library":
        return migrate.migrate_library()
    if method == "migration_report":
        return queries.migration_report()
    if method == "dashboard_stats":
        return queries.dashboard_stats()
    if method == "library_query":
        return queries.library_query(params or {})
    if method == "library_item":
        return queries.library_item(params["id"])
    raise LookupError(f"unknown method: {method}")


def main():
    _setup_logging()
    log.info("worker started (pid %s)", None)
    for raw in sys.stdin.buffer:
        line = raw.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
            rid, method, params = req.get("id"), req.get("method", ""), req.get("params") or {}
            log.info("-> %s", method)
            result = dispatch(method, params)
            out = {"id": rid, "ok": True, "result": result}
        except LookupError as e:
            out = {"id": locals().get("rid"), "ok": False,
                   "error": {"code": "NOT_FOUND", "message": str(e)}}
        except FileNotFoundError as e:
            out = {"id": locals().get("rid"), "ok": False,
                   "error": {"code": "NOT_READY", "message": str(e)}}
        except Exception as e:  # noqa: BLE001 — one bad request must not kill the worker
            log.exception("request failed")
            out = {"id": locals().get("rid"), "ok": False,
                   "error": {"code": "INTERNAL", "message": f"{type(e).__name__}: {e}"}}
        sys.stdout.buffer.write(json.dumps(out, ensure_ascii=False).encode("utf-8") + b"\n")
        sys.stdout.buffer.flush()
        if method == "shutdown":
            log.info("worker stopped by request")
            break
    log.info("worker exited")


if __name__ == "__main__":
    main()

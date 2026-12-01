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

from engine import (automation, cloud, devices, downloads, duplicates, editor, gallery,
                    metadata, migrate, queries, quality, reports, userdata)  # noqa: E402
from engine.paths import locate                         # noqa: E402
from engine.settings import get_settings, set_settings  # noqa: E402

VERSION = "1.0.0"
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
    if method == "favorites_set":
        return userdata.favorites_set(params.get("ids") or params.get("id"),
                                      bool(params.get("on", True)))
    if method == "favorites_toggle":
        return userdata.favorites_toggle(params["id"])
    if method == "collections_list":
        return userdata.collections_list()
    if method == "collections_create":
        return userdata.collections_create(params.get("name", ""))
    if method == "collections_rename":
        return userdata.collections_rename(params["id"], params.get("name", ""))
    if method == "collections_delete":
        return userdata.collections_delete(params["id"])
    if method == "collections_add":
        return userdata.collections_add(params["id"], params.get("ids") or [])
    if method == "collections_remove":
        return userdata.collections_remove(params["id"], params.get("ids") or [])
    if method == "quality_scan":
        return quality.scan_library(limit=params.get("limit"))
    if method == "quality_status":
        return quality.status()
    if method == "quality_results":
        return quality.results(params or {})
    if method == "duplicates_scan":
        return duplicates.scan()
    if method == "duplicates_status":
        return duplicates.status()
    if method == "duplicates_list":
        return duplicates.pairs(params or {})
    if method == "duplicates_decide":
        return duplicates.decide(params["id"], params.get("decision"), params.get("keeper"))
    if method == "metadata_scan":
        return metadata.scan()
    if method == "metadata_stats":
        return metadata.stats()
    if method == "categories_list":
        return metadata.categories()
    if method == "category_create":
        return metadata.category_create(params.get("name", ""), params.get("parent_id"))
    if method == "category_delete":
        return metadata.category_delete(params["id"])
    if method == "metadata_queue":
        return metadata.queue(params or {})
    if method == "metadata_update":
        return metadata.update(params["id"], params.get("fields") or {})
    if method == "metadata_history":
        return metadata.history(params["id"])
    if method == "device_profiles":
        return devices.profiles()
    if method == "device_profile_create":
        return devices.create(params.get("name", ""), params.get("monitors") or [])
    if method == "device_profile_update":
        return devices.update(params["id"], params.get("name"), params.get("monitors"))
    if method == "device_profile_delete":
        return devices.delete(params["id"])
    if method == "device_suitability":
        return devices.suitability(params["id"], int(params.get("limit", 24)))
    if method == "device_preview":
        return devices.preview(params["id"], params["wallpaper_id"])
    if method == "edit_preview":
        return editor.preview(params["id"], params.get("ops") or [])
    if method == "edit_start":
        return editor.start(params.get("ids") or [], params.get("ops") or [], params.get("preset"))
    if method == "edit_status":
        return editor.status(params["id"])
    if method == "edit_jobs":
        return editor.jobs(int(params.get("limit", 20)))
    if method == "edit_cancel":
        return editor.cancel(params["id"])
    if method == "edit_resume":
        return editor.resume(params["id"])
    if method == "edit_presets":
        return editor.presets()
    if method == "edit_preset_create":
        return editor.preset_create(params.get("name", ""), params.get("ops") or [])
    if method == "edit_preset_delete":
        return editor.preset_delete(params["id"])
    if method == "edit_portraits":
        return editor.portrait_candidates(int(params.get("limit", 100)))
    if method == "downloads_sources":
        return downloads.sources()
    if method == "downloads_search":
        return downloads.search(params.get("source", ""), params.get("query", ""),
                                int(params.get("limit", 12)))
    if method == "downloads_enqueue":
        return downloads.enqueue(params.get("source", ""), params.get("query", ""),
                                 int(params.get("limit", 6)))
    if method == "downloads_status":
        return downloads.status(params["id"])
    if method == "downloads_jobs":
        return downloads.jobs(int(params.get("limit", 20)))
    if method == "downloads_cancel":
        return downloads.cancel(params["id"])
    if method == "downloads_resume":
        return downloads.resume(params["id"])
    if method == "inbox_list":
        return downloads.inbox(params or {})
    if method == "inbox_import":
        return downloads.manual_import(params.get("path", ""))
    if method == "inbox_approve":
        return downloads.approve(params["id"])
    if method == "inbox_reject":
        return downloads.reject(params["id"])
    if method == "gallery_similar":
        return gallery.similar(params["id"], int(params.get("limit", 24)))
    if method == "gallery_random":
        return gallery.random_pick(int(params.get("count", 24)), params or {})
    if method == "gallery_export":
        return gallery.export_original(params["id"], params.get("dest_dir"))
    if method == "maintenance_run":
        return automation.run(params.get("kind", "inbox"))
    if method == "maintenance_jobs":
        return automation.jobs(int(params.get("limit", 20)))
    if method == "maintenance_errors":
        return automation.errors(params.get("job_id"))
    if method == "catalog_status":
        return automation.catalog_status()
    if method == "cloud_catalog":
        return cloud.catalog_info()
    if method == "cloud_check":
        return cloud.check()
    if method == "cloud_start":
        return cloud.start()
    if method == "cloud_status":
        return cloud.status(params.get("job_id"))
    if method == "cloud_pause":
        return cloud.pause(params.get("job_id"))
    if method == "cloud_resume":
        return cloud.resume(params.get("job_id"))
    if method == "cloud_cancel":
        return cloud.cancel(params.get("job_id"))
    if method == "reports_overview":
        return reports.overview()
    if method == "report_rows":
        return {"rows": reports.rows_for(params.get("kind", "library"))}
    if method == "report_export":
        return reports.export(params.get("kind", "library"), params.get("format", "csv"))
    if method == "exports_list":
        return reports.exports_list()
    raise LookupError(f"unknown method: {method}")


def main():
    _setup_logging()
    try:
        userdata.ensure()          # idempotent upgrade for databases created before Phase 3
        quality.ensure()           # scan tables (Phase 4)
        duplicates.ensure()        # duplicate tables (Phase 5)
        metadata.ensure()          # categories / classification (Phase 6)
        devices.ensure()           # device profiles (Phase 7)
        editor.recover()           # mark jobs killed with the worker as interrupted
        downloads.ensure()         # download queue / inbox (Phase 9)
        automation.ensure()        # maintenance jobs (Phase 11)
        automation.recover()       # mark jobs killed with the worker as interrupted
    except FileNotFoundError:
        pass                       # not migrated yet; Settings can run the migration
    if (locate()["data"] / "sync.db").exists():
        cloud.recover()            # mark downloads the dead worker left behind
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
        except ValueError as e:
            out = {"id": locals().get("rid"), "ok": False,
                   "error": {"code": "INVALID", "message": str(e)}}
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
